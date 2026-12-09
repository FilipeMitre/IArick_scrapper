"""
Motor de orquestração nacional para extração de legislação tributária (CTM e ISS/ISSQN)
em todos os 5.571 municípios do Brasil com execução paralela, persistência em SQLite e retomada (checkpoint).
"""

import os
import json
import sqlite3
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional

from rich.console import Console
from rich.table import Table
from rich.progress import Progress, BarColumn, TextColumn, TimeRemainingColumn, TaskProgressColumn, SpinnerColumn
from rich.panel import Panel

from .config import ESTADOS_BRASIL, FEDERAL_LAWS_CATALOG
from .scrapers.mirror_scraper import MirrorScraper
from .scrapers.official_scraper import OfficialPortalScraper
from .scrapers.portal_resolver import MunicipalPortalResolver
from .scrapers.state_scraper import StateScraper
from .scrapers.federal_scraper import FederalScraper
from .searcher import WebSearcher
from .parsers.law_parser import NormaMunicipal
from .parsers.iss_filter import ISSFilter
from .parsers.tax_filter import TaxFilter
from .exporters.markdown_exporter import MarkdownExporter

console = Console()


class DatabaseManager:
    """Gerenciador SQLite para rastrear o status de cada um dos 5.571 municípios."""

    def __init__(self, db_path: str = "extrator_ctm/data/extracao_brasil.sqlite"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=30)

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS municipios (
                    id_ibge INTEGER PRIMARY KEY,
                    nome TEXT NOT NULL,
                    uf TEXT NOT NULL,
                    regiao TEXT,
                    status TEXT DEFAULT 'pendente', -- 'pendente', 'sucesso', 'sem_norma', 'erro'
                    total_normas INTEGER DEFAULT 0,
                    total_artigos_iss INTEGER DEFAULT 0,
                    arquivo_md TEXT,
                    data_processamento TEXT,
                    erro_msg TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS estados (
                    uf TEXT PRIMARY KEY,
                    nome TEXT NOT NULL,
                    regiao TEXT,
                    capital TEXT,
                    status TEXT DEFAULT 'pendente',
                    total_normas INTEGER DEFAULT 0,
                    total_artigos_tributarios INTEGER DEFAULT 0,
                    arquivo_md TEXT,
                    data_processamento TEXT,
                    erro_msg TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS normas_federais (
                    codigo TEXT PRIMARY KEY,
                    titulo TEXT NOT NULL,
                    categoria TEXT,
                    tributo_principal TEXT,
                    url_principal TEXT,
                    status TEXT DEFAULT 'pendente',
                    total_normas INTEGER DEFAULT 0,
                    total_artigos_tributarios INTEGER DEFAULT 0,
                    arquivo_md TEXT,
                    data_processamento TEXT,
                    erro_msg TEXT
                )
            """)
            conn.commit()

    def sync_ibge_data(self, ibge_json_path: str = "extrator_ctm/data/municipios_ibge.json"):
        """Popula a tabela com os 5.571 municípios caso vazia."""
        if not os.path.exists(ibge_json_path):
            raise FileNotFoundError(f"Arquivo {ibge_json_path} não encontrado.")

        with open(ibge_json_path, "r", encoding="utf-8") as f:
            municipios = json.load(f)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM municipios")
            count = cursor.fetchone()[0]
            if count == 0:
                cursor.executemany("""
                    INSERT OR IGNORE INTO municipios (id_ibge, nome, uf, regiao, status)
                    VALUES (:id_ibge, :nome, :uf, :regiao, 'pendente')
                """, municipios)
                conn.commit()

    def get_pendentes(self, uf: Optional[str] = None, only_missing: bool = False) -> List[Dict[str, Any]]:
        """
        Retorna os municípios que precisam ser processados.
        Se only_missing for True, busca estritamente os marcados como 'sem_norma'.
        Garante ZERO duplicidade: municípios já em 'sucesso' NUNCA são retornados.
        """
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if only_missing:
                if uf:
                    cursor.execute("""
                        SELECT id_ibge, nome, uf, regiao FROM municipios
                        WHERE status = 'sem_norma' AND UPPER(uf) = ?
                        ORDER BY nome
                    """, (uf.upper().strip(),))
                else:
                    cursor.execute("""
                        SELECT id_ibge, nome, uf, regiao FROM municipios
                        WHERE status = 'sem_norma'
                        ORDER BY uf, nome
                    """)
            else:
                if uf:
                    cursor.execute("""
                        SELECT id_ibge, nome, uf, regiao FROM municipios
                        WHERE status != 'sucesso' AND UPPER(uf) = ?
                        ORDER BY nome
                    """, (uf.upper().strip(),))
                else:
                    cursor.execute("""
                        SELECT id_ibge, nome, uf, regiao FROM municipios
                        WHERE status != 'sucesso'
                        ORDER BY uf, nome
                    """)
            rows = cursor.fetchall()
            return [dict(r) for r in rows]

    def update_status(
        self,
        id_ibge: int,
        status: str,
        total_normas: int = 0,
        total_artigos_iss: int = 0,
        arquivo_md: str = "",
        erro_msg: str = ""
    ):
        """Atualiza de forma atômica o status de extração do município por ID único."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE municipios
                SET status = ?,
                    total_normas = ?,
                    total_artigos_iss = ?,
                    arquivo_md = ?,
                    data_processamento = ?,
                    erro_msg = ?
                WHERE id_ibge = ?
            """, (status, total_normas, total_artigos_iss, arquivo_md, now, erro_msg, id_ibge))
            conn.commit()

    def get_stats(self) -> Dict[str, Any]:
        """Calcula o progresso geral e por estado."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM municipios")
            total = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM municipios WHERE status = 'sucesso'")
            sucesso = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM municipios WHERE status = 'sem_norma'")
            sem_norma = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM municipios WHERE status = 'erro'")
            erro = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM municipios WHERE status = 'pendente'")
            pendente = cursor.fetchone()[0]

            return {
                "total": total,
                "sucesso": sucesso,
                "sem_norma": sem_norma,
                "erro": erro,
                "pendente": pendente,
            }

    def export_csv_manifest(self, filepath: str = "output/MANIFESTO_BRASIL_ISS_CTM.csv"):
        """Exporta um relatório CSV consolidado de todos os municípios garantindo unicidade."""
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id_ibge, nome, uf, regiao, status, total_normas, total_artigos_iss, arquivo_md, data_processamento
                FROM municipios
                ORDER BY uf, nome
            """)
            rows = cursor.fetchall()

        with open(filepath, "w", encoding="utf-8-sig") as f:
            f.write("Código IBGE;Município;UF;Região;Status;Total Normas;Artigos ISS Vigentes;Arquivo Markdown;Data Extração\n")
            for r in rows:
                arq = r['arquivo_md'] or ''
                f.write(f"{r['id_ibge']};{r['nome']};{r['uf']};{r['regiao']};{r['status']};{r['total_normas']};{r['total_artigos_iss']};{arq};{r['data_processamento'] or ''}\n")

    # ------------------------------------------------------------------
    # Suporte à Esfera Estadual (27 UFs)
    # ------------------------------------------------------------------
    def sync_estados_data(self):
        """Popula a tabela `estados` com as 27 UFs do Brasil."""
        rows = [
            {
                "uf": uf,
                "nome": info["nome"],
                "regiao": info["regiao"],
                "capital": info["capital"],
            }
            for uf, info in ESTADOS_BRASIL.items()
        ]
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT OR IGNORE INTO estados (uf, nome, regiao, capital, status)
                VALUES (:uf, :nome, :regiao, :capital, 'pendente')
            """, rows)
            conn.commit()

    def get_pendentes_estados(self, uf: Optional[str] = None, only_missing: bool = False) -> List[Dict[str, Any]]:
        """Retorna os estados pendentes de extração."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if only_missing:
                sql = "SELECT uf, nome, regiao, capital FROM estados WHERE status = 'sem_norma'"
            else:
                sql = "SELECT uf, nome, regiao, capital FROM estados WHERE status != 'sucesso'"
            params: tuple = ()
            if uf:
                sql += " AND UPPER(uf) = ?"
                params = (uf.upper().strip(),)
            sql += " ORDER BY uf"
            cursor.execute(sql, params)
            return [dict(r) for r in cursor.fetchall()]

    def update_estado_status(
        self,
        uf: str,
        status: str,
        total_normas: int = 0,
        total_artigos_tributarios: int = 0,
        arquivo_md: str = "",
        erro_msg: str = ""
    ):
        """Atualiza o status de extração estadual por UF."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE estados
                SET status = ?,
                    total_normas = ?,
                    total_artigos_tributarios = ?,
                    arquivo_md = ?,
                    data_processamento = ?,
                    erro_msg = ?
                WHERE UPPER(uf) = ?
            """, (status, total_normas, total_artigos_tributarios, arquivo_md, now, erro_msg, uf.upper().strip()))
            conn.commit()

    def get_stats_estados(self) -> Dict[str, int]:
        """Calcula o progresso da extração estadual."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM estados")
            total = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM estados WHERE status = 'sucesso'")
            sucesso = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM estados WHERE status = 'sem_norma'")
            sem_norma = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM estados WHERE status = 'erro'")
            erro = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM estados WHERE status = 'pendente'")
            pendente = cursor.fetchone()[0]
            return {
                "total": total,
                "sucesso": sucesso,
                "sem_norma": sem_norma,
                "erro": erro,
                "pendente": pendente,
            }

    def export_csv_manifest_estados(self, filepath: str = "output/ESTADUAL/MANIFESTO_ESTADUAL_TRIBUTARIO.csv"):
        """Exporta manifesto CSV consolidado da esfera estadual."""
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT uf, nome, regiao, capital, status, total_normas, total_artigos_tributarios, arquivo_md, data_processamento
                FROM estados
                ORDER BY uf
            """)
            rows = cursor.fetchall()

        with open(filepath, "w", encoding="utf-8-sig") as f:
            f.write("UF;Estado;Região;Capital;Status;Total Normas;Artigos Tributários Vigentes;Arquivo Markdown;Data Extração\n")
            for r in rows:
                arq = r['arquivo_md'] or ''
                f.write(f"{r['uf']};{r['nome']};{r['regiao']};{r['capital']};{r['status']};{r['total_normas']};{r['total_artigos_tributarios']};{arq};{r['data_processamento'] or ''}\n")

    # ------------------------------------------------------------------
    # Suporte à Esfera Federal (Catálogo de Normas Tributárias Federais)
    # ------------------------------------------------------------------
    def sync_federal_data(self):
        """Popula a tabela `normas_federais` com o catálogo oficial federal."""
        rows = [
            {
                "codigo": item["codigo"],
                "titulo": item["titulo"],
                "categoria": item["categoria"],
                "tributo_principal": item["tributo_principal"],
                "url_principal": item["urls"][0] if item.get("urls") else "",
            }
            for item in FEDERAL_LAWS_CATALOG
        ]
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT OR IGNORE INTO normas_federais (codigo, titulo, categoria, tributo_principal, url_principal, status)
                VALUES (:codigo, :titulo, :categoria, :tributo_principal, :url_principal, 'pendente')
            """, rows)
            conn.commit()

    def get_pendentes_federais(self, only_missing: bool = False) -> List[Dict[str, Any]]:
        """Retorna normas federais pendentes de extração."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if only_missing:
                cursor.execute("""
                    SELECT codigo, titulo, categoria, tributo_principal, url_principal
                    FROM normas_federais WHERE status = 'sem_norma'
                    ORDER BY codigo
                """)
            else:
                cursor.execute("""
                    SELECT codigo, titulo, categoria, tributo_principal, url_principal
                    FROM normas_federais WHERE status != 'sucesso'
                    ORDER BY codigo
                """)
            return [dict(r) for r in cursor.fetchall()]

    def update_federal_status(
        self,
        codigo: str,
        status: str,
        total_normas: int = 0,
        total_artigos_tributarios: int = 0,
        arquivo_md: str = "",
        erro_msg: str = ""
    ):
        """Atualiza o status de extração de uma norma federal."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE normas_federais
                SET status = ?,
                    total_normas = ?,
                    total_artigos_tributarios = ?,
                    arquivo_md = ?,
                    data_processamento = ?,
                    erro_msg = ?
                WHERE codigo = ?
            """, (status, total_normas, total_artigos_tributarios, arquivo_md, now, erro_msg, codigo))
            conn.commit()

    def get_stats_federais(self) -> Dict[str, int]:
        """Calcula o progresso da extração federal."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM normas_federais")
            total = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM normas_federais WHERE status = 'sucesso'")
            sucesso = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM normas_federais WHERE status = 'sem_norma'")
            sem_norma = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM normas_federais WHERE status = 'erro'")
            erro = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM normas_federais WHERE status = 'pendente'")
            pendente = cursor.fetchone()[0]
            return {
                "total": total,
                "sucesso": sucesso,
                "sem_norma": sem_norma,
                "erro": erro,
                "pendente": pendente,
            }

    def export_csv_manifest_federais(self, filepath: str = "output/FEDERAL/MANIFESTO_FEDERAL_TRIBUTARIO.csv"):
        """Exporta manifesto CSV consolidado da esfera federal."""
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT codigo, titulo, categoria, tributo_principal, url_principal, status, total_normas, total_artigos_tributarios, arquivo_md, data_processamento
                FROM normas_federais
                ORDER BY codigo
            """)
            rows = cursor.fetchall()

        with open(filepath, "w", encoding="utf-8-sig") as f:
            f.write("Código;Título;Categoria;Tributo Principal;URL Oficial;Status;Total Normas;Artigos Tributários Vigentes;Arquivo Markdown;Data Extração\n")
            for r in rows:
                arq = r['arquivo_md'] or ''
                f.write(f"{r['codigo']};{r['titulo']};{r['categoria']};{r['tributo_principal']};{r['url_principal']};{r['status']};{r['total_normas']};{r['total_artigos_tributarios']};{arq};{r['data_processamento'] or ''}\n")


def process_single_municipality(
    m: Dict[str, Any],
    output_dir: str = "output",
    somente_iss: bool = True
) -> Dict[str, Any]:
    """Processa um município de forma multi-fonte, thread-safe e com garantia de não-duplicidade."""
    cidade = m["nome"]
    uf = m["uf"]
    id_ibge = m["id_ibge"]

    try:
        normas_encontradas: List[NormaMunicipal] = []

        # 1. Rota Direta Consolidada com Expansão de Grafia/Slugs
        mirror = MirrorScraper()
        normas_mirror = mirror.fetch_normas_municipio(cidade, uf)
        normas_encontradas.extend(normas_mirror)

        # 2. Se não encontrar, probe nos Portais Oficiais (.gov.br / .leg.br / SAPL)
        if not normas_encontradas:
            resolver = MunicipalPortalResolver()
            candidate_domains = resolver.generate_candidate_domains(cidade, uf)
            for dom in candidate_domains[:4]:
                norma_gov = resolver.find_legislation_on_portal(dom, cidade, uf)
                if norma_gov and norma_gov.dispositivos:
                    normas_encontradas.append(norma_gov)
                    break

        # 3. Se ainda não encontrar, pesquisa em fontes governamentais externas
        if not normas_encontradas:
            search_results = WebSearcher.find_municipal_sources(cidade, uf)
            if search_results:
                official = OfficialPortalScraper()
                for res in search_results[:2]:
                    u = res["url"]
                    if any(bad in u for bad in ["google.com", "bing.com", "facebook.com", "youtube.com"]):
                        continue
                    n = official.scrape_url(u, cidade=cidade, uf=uf)
                    if n and n.dispositivos:
                        normas_encontradas.append(n)
                        break

        if not normas_encontradas:
            return {
                "id_ibge": id_ibge,
                "nome": cidade,
                "uf": uf,
                "status": "sem_norma",
                "total_normas": 0,
                "total_artigos_iss": 0,
                "arquivo_md": "",
                "erro": ""
            }

        # Deduplicação interna de normas (caso mais de uma fonte tenha retornado a mesma lei)
        normas_unicas: List[NormaMunicipal] = []
        titulos_vistos = set()
        for norm in normas_encontradas:
            tit_norm = norm.titulo.strip().lower()
            if tit_norm not in titulos_vistos:
                titulos_vistos.add(tit_norm)
                normas_unicas.append(norm)

        # Calcula artigos de ISS em vigor
        total_artigos_iss = 0
        for n in normas_unicas:
            disp_iss, _ = ISSFilter.filter_norma_for_iss(n)
            total_artigos_iss += len(disp_iss)

        # Salva o arquivo Markdown na subpasta do estado (output/<UF>/...)
        arquivo_md = MarkdownExporter.save_markdown_file(
            normas=normas_unicas,
            cidade=cidade,
            uf=uf,
            output_dir=output_dir,
            somente_iss=somente_iss,
            subfolder_uf=True
        )

        return {
            "id_ibge": id_ibge,
            "nome": cidade,
            "uf": uf,
            "status": "sucesso",
            "total_normas": len(normas_unicas),
            "total_artigos_iss": total_artigos_iss,
            "arquivo_md": arquivo_md,
            "erro": ""
        }

    except Exception as e:
        return {
            "id_ibge": id_ibge,
            "nome": cidade,
            "uf": uf,
            "status": "erro",
            "total_normas": 0,
            "total_artigos_iss": 0,
            "arquivo_md": "",
            "erro": str(e)
        }


class NationalOrchestrator:
    """Orquestrador nacional com pool de threads paralelas e barra de progresso em tempo real."""

    def __init__(self, output_dir: str = "output", db_path: str = "extrator_ctm/data/extracao_brasil.sqlite"):
        self.output_dir = output_dir
        self.db = DatabaseManager(db_path=db_path)
        self.db.sync_ibge_data()

    def run_national_extraction(
        self,
        uf_filter: Optional[str] = None,
        max_workers: int = 10,
        somente_iss: bool = True,
        force_restart: bool = False,
        only_missing: bool = False
    ):
        """Dispara a extração massiva com concorrência e checkpointing."""
        if force_restart:
            with self.db._get_connection() as conn:
                cursor = conn.cursor()
                if uf_filter:
                    cursor.execute("UPDATE municipios SET status = 'pendente' WHERE UPPER(uf) = ?", (uf_filter.upper(),))
                else:
                    cursor.execute("UPDATE municipios SET status = 'pendente'")
                conn.commit()

        pendentes = self.db.get_pendentes(uf=uf_filter, only_missing=only_missing)
        total_pendentes = len(pendentes)

        stats = self.db.get_stats()

        console.print(
            Panel.fit(
                f"[bold cyan]EXECUÇÃO NACIONAL: EXTRATOR MUNICIPAL DE CTM E ISS[/bold cyan]\n"
                f"• [white]Total de Municípios no Brasil:[/white] [bold green]5.571[/bold green]\n"
                f"• [white]Modo de Operação:[/white] [bold yellow]{'Varredura de Municípios Não Encontrados (3.961)' if only_missing else 'Geral (Todos)'}[/bold yellow]\n"
                f"• [white]Filtro de UF:[/white] [yellow]{uf_filter.upper() if uf_filter else 'Brasil Inteiro (Todas as 27 UFs)'}[/yellow]\n"
                f"• [white]Municípios a Processar Nesta Sessão:[/white] [bold cyan]{total_pendentes}[/bold cyan]\n"
                f"• [white]Já Concluídos Anteriormente:[/white] [green]{stats['sucesso']}[/green] [dim](Preservados sem duplicidade)[/dim]\n"
                f"• [white]Threads Paralelas:[/white] [magenta]{max_workers}[/magenta]\n"
                f"• [white]Destino dos Markdowns:[/white] [yellow]{os.path.abspath(self.output_dir)}/<UF>/[/yellow]",
                border_style="cyan"
            )
        )

        if total_pendentes == 0:
            console.print("[bold green]✨ Todos os municípios selecionados já foram processados com sucesso![/bold green]")
            self.db.export_csv_manifest()
            return

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(bar_width=40),
            TaskProgressColumn(),
            TextColumn("• Concluídos: [bold green]{task.fields[sucessos]}[/bold green]"),
            TextColumn("• Sem Norma: [yellow]{task.fields[sem_norma]}[/yellow]"),
            TimeRemainingColumn(),
            console=console
        ) as progress:
            task_id = progress.add_task(
                "Processando municípios...",
                total=total_pendentes,
                sucessos=stats["sucesso"],
                sem_norma=stats["sem_norma"]
            )

            sucessos_sessao = 0
            sem_norma_sessao = 0

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(process_single_municipality, m, self.output_dir, somente_iss): m
                    for m in pendentes
                }

                for future in as_completed(futures):
                    res = future.result()
                    # Atualiza banco de dados atômico
                    self.db.update_status(
                        id_ibge=res["id_ibge"],
                        status=res["status"],
                        total_normas=res["total_normas"],
                        total_artigos_iss=res["total_artigos_iss"],
                        arquivo_md=res["arquivo_md"],
                        erro_msg=res["erro"]
                    )

                    if res["status"] == "sucesso":
                        sucessos_sessao += 1
                    elif res["status"] == "sem_norma":
                        sem_norma_sessao += 1

                    progress.update(
                        task_id,
                        advance=1,
                        sucessos=stats["sucesso"] + sucessos_sessao,
                        sem_norma=stats["sem_norma"] + sem_norma_sessao
                    )

        # Gera manifesto consolidado CSV ao final
        manifest_path = os.path.join(self.output_dir, "MANIFESTO_BRASIL_ISS_CTM.csv")
        self.db.export_csv_manifest(manifest_path)

        console.print(f"\n[bold green]🏁 Sessão finalizada com sucesso![/bold green]")
        console.print(f"📄 Manifesto geral gerado em: [cyan]{manifest_path}[/cyan]\n")

    def show_dashboard(self):
        """Exibe resumo estatístico no console."""
        stats = self.db.get_stats()
        table = Table(title="Painel Geral de Extração Tributária Municipal (Brasil)", border_style="cyan")
        table.add_column("Métrica", style="bold white")
        table.add_column("Quantidade", justify="right", style="bold cyan")
        table.add_column("Percentual", justify="right", style="yellow")

        total = stats["total"] or 5571
        table.add_row("Total de Municípios (IBGE)", str(total), "100.0%")
        table.add_row("Sucesso (Legislação ISS/CTM Extraída)", str(stats["sucesso"]), f"{(stats['sucesso']/total)*100:.1f}%")
        table.add_row("Sem Norma Compilada Localizada", str(stats["sem_norma"]), f"{(stats['sem_norma']/total)*100:.1f}%")
        table.add_row("Erros / Falhas de Conexão", str(stats["erro"]), f"{(stats['erro']/total)*100:.1f}%")
        table.add_row("Pendentes / A Processar", str(stats["pendente"]), f"{(stats['pendente']/total)*100:.1f}%")

        console.print(table)


def process_single_state(
    estado: Dict[str, Any],
    output_dir: str = "output",
    somente_tributos: bool = True,
    tributo: Optional[str] = None,
) -> Dict[str, Any]:
    """Processa a legislação tributária de um Estado (UF) de forma thread-safe."""
    uf = estado["uf"]
    nome = estado["nome"]

    try:
        scraper = StateScraper()
        normas_encontradas, _ = scraper.fetch_normas_estado(uf, tributo=tributo)

        if not normas_encontradas:
            return {
                "uf": uf,
                "nome": nome,
                "status": "sem_norma",
                "total_normas": 0,
                "total_artigos_tributarios": 0,
                "arquivo_md": "",
                "erro": "",
            }

        total_artigos = 0
        for n in normas_encontradas:
            disp_trib, _ = TaxFilter.filter_norma(n, esfera="estadual", termo_especifico=tributo)
            total_artigos += len(disp_trib)

        arquivo_md = MarkdownExporter.save_markdown_file(
            normas=normas_encontradas,
            cidade=nome,
            uf=uf,
            output_dir=output_dir,
            somente_iss=somente_tributos,
            subfolder_uf=True,
            esfera="estadual",
            termo_filtro=tributo,
        )

        return {
            "uf": uf,
            "nome": nome,
            "status": "sucesso",
            "total_normas": len(normas_encontradas),
            "total_artigos_tributarios": total_artigos,
            "arquivo_md": arquivo_md,
            "erro": "",
        }
    except Exception as e:
        return {
            "uf": uf,
            "nome": nome,
            "status": "erro",
            "total_normas": 0,
            "total_artigos_tributarios": 0,
            "arquivo_md": "",
            "erro": str(e),
        }


def process_single_federal_norm(
    norm_meta: Dict[str, Any],
    output_dir: str = "output",
    somente_tributos: bool = True,
    termo_filtro: Optional[str] = None,
) -> Dict[str, Any]:
    """Processa uma norma do catálogo tributário federal de forma thread-safe."""
    codigo = norm_meta["codigo"]
    titulo = norm_meta["titulo"]

    try:
        scraper = FederalScraper()
        normas_encontradas, _ = scraper.fetch_normas_federais(codigo=codigo)

        if not normas_encontradas:
            return {
                "codigo": codigo,
                "titulo": titulo,
                "status": "sem_norma",
                "total_normas": 0,
                "total_artigos_tributarios": 0,
                "arquivo_md": "",
                "erro": "",
            }

        total_artigos = 0
        for n in normas_encontradas:
            disp_trib, _ = TaxFilter.filter_norma(n, esfera="federal", termo_especifico=termo_filtro)
            total_artigos += len(disp_trib)

        arquivo_md = MarkdownExporter.save_markdown_file(
            normas=normas_encontradas,
            cidade=titulo,
            uf="BR",
            output_dir=output_dir,
            somente_iss=somente_tributos,
            subfolder_uf=False,
            esfera="federal",
            termo_filtro=termo_filtro,
            nome_arquivo=f"{codigo}_Vigente.md",
        )

        return {
            "codigo": codigo,
            "titulo": titulo,
            "status": "sucesso",
            "total_normas": len(normas_encontradas),
            "total_artigos_tributarios": total_artigos,
            "arquivo_md": arquivo_md,
            "erro": "",
        }
    except Exception as e:
        return {
            "codigo": codigo,
            "titulo": titulo,
            "status": "erro",
            "total_normas": 0,
            "total_artigos_tributarios": 0,
            "arquivo_md": "",
            "erro": str(e),
        }


class StateOrchestrator:
    """Orquestrador da esfera Estadual com execução paralela e persistência em SQLite."""

    def __init__(self, output_dir: str = "output", db_path: str = "extrator_ctm/data/extracao_brasil.sqlite"):
        self.output_dir = output_dir
        self.db = DatabaseManager(db_path=db_path)
        self.db.sync_estados_data()

    def run_state_extraction(
        self,
        uf_filter: Optional[str] = None,
        max_workers: int = 8,
        somente_tributos: bool = True,
        force_restart: bool = False,
        only_missing: bool = False,
        tributo: Optional[str] = None,
    ):
        """Dispara a extração estadual com concorrência e checkpointing."""
        if force_restart:
            with self.db._get_connection() as conn:
                cursor = conn.cursor()
                if uf_filter:
                    cursor.execute("UPDATE estados SET status = 'pendente' WHERE UPPER(uf) = ?", (uf_filter.upper(),))
                else:
                    cursor.execute("UPDATE estados SET status = 'pendente'")
                conn.commit()

        pendentes = self.db.get_pendentes_estados(uf=uf_filter, only_missing=only_missing)
        total_pendentes = len(pendentes)
        stats = self.db.get_stats_estados()

        console.print(
            Panel.fit(
                f"[bold cyan]EXECUÇÃO ESTADUAL: EXTRATOR DE LEGISLAÇÃO TRIBUTÁRIA (CTE / ICMS / IPVA / ITCMD)[/bold cyan]\n"
                f"• [white]Total de Unidades Federativas:[/white] [bold green]27 (26 Estados + DF)[/bold green]\n"
                f"• [white]Filtro de UF:[/white] [yellow]{uf_filter.upper() if uf_filter else 'Todas as 27 UFs'}[/yellow]\n"
                f"• [white]Tributo/Escopo:[/white] [yellow]{tributo or 'Legislação Tributária Estadual Geral'}[/yellow]\n"
                f"• [white]Estados a Processar Nesta Sessão:[/white] [bold cyan]{total_pendentes}[/bold cyan]\n"
                f"• [white]Já Concluídos Anteriormente:[/white] [green]{stats['sucesso']}[/green]\n"
                f"• [white]Threads Paralelas:[/white] [magenta]{max_workers}[/magenta]\n"
                f"• [white]Destino dos Markdowns:[/white] [yellow]{os.path.abspath(self.output_dir)}/ESTADUAL/<UF>/[/yellow]",
                border_style="cyan"
            )
        )

        manifest_path = os.path.join(self.output_dir, "ESTADUAL", "MANIFESTO_ESTADUAL_TRIBUTARIO.csv")
        if total_pendentes == 0:
            console.print("[bold green]✨ Todos os estados selecionados já foram processados com sucesso![/bold green]")
            self.db.export_csv_manifest_estados(manifest_path)
            return

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(bar_width=40),
            TaskProgressColumn(),
            TextColumn("• Concluídos: [bold green]{task.fields[sucessos]}[/bold green]"),
            TextColumn("• Sem Norma: [yellow]{task.fields[sem_norma]}[/yellow]"),
            TimeRemainingColumn(),
            console=console,
        ) as progress:
            task_id = progress.add_task(
                "Processando estados...",
                total=total_pendentes,
                sucessos=stats["sucesso"],
                sem_norma=stats["sem_norma"],
            )

            sucessos_sessao = 0
            sem_norma_sessao = 0

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(process_single_state, est, self.output_dir, somente_tributos, tributo): est
                    for est in pendentes
                }
                for future in as_completed(futures):
                    res = future.result()
                    self.db.update_estado_status(
                        uf=res["uf"],
                        status=res["status"],
                        total_normas=res["total_normas"],
                        total_artigos_tributarios=res["total_artigos_tributarios"],
                        arquivo_md=res["arquivo_md"],
                        erro_msg=res["erro"],
                    )
                    if res["status"] == "sucesso":
                        sucessos_sessao += 1
                    elif res["status"] == "sem_norma":
                        sem_norma_sessao += 1

                    progress.update(
                        task_id,
                        advance=1,
                        sucessos=stats["sucesso"] + sucessos_sessao,
                        sem_norma=stats["sem_norma"] + sem_norma_sessao,
                    )

        self.db.export_csv_manifest_estados(manifest_path)
        console.print("\n[bold green]🏁 Sessão estadual finalizada com sucesso![/bold green]")
        console.print(f"📄 Manifesto estadual gerado em: [cyan]{manifest_path}[/cyan]\n")

    def show_dashboard(self):
        """Exibe resumo estatístico estadual no console."""
        stats = self.db.get_stats_estados()
        table = Table(title="Painel Geral de Extração Tributária Estadual (27 UFs)", border_style="cyan")
        table.add_column("Métrica", style="bold white")
        table.add_column("Quantidade", justify="right", style="bold cyan")
        table.add_column("Percentual", justify="right", style="yellow")

        total = stats["total"] or 27
        table.add_row("Total de UFs (Estados + DF)", str(total), "100.0%")
        table.add_row("Sucesso (Legislação Estadual Extraída)", str(stats["sucesso"]), f"{(stats['sucesso']/total)*100:.1f}%")
        table.add_row("Sem Norma Localizada Automaticamente", str(stats["sem_norma"]), f"{(stats['sem_norma']/total)*100:.1f}%")
        table.add_row("Erros / Falhas de Conexão", str(stats["erro"]), f"{(stats['erro']/total)*100:.1f}%")
        table.add_row("Pendentes / A Processar", str(stats["pendente"]), f"{(stats['pendente']/total)*100:.1f}%")
        console.print(table)


class FederalOrchestrator:
    """Orquestrador da esfera Federal com execução paralela e persistência em SQLite."""

    def __init__(self, output_dir: str = "output", db_path: str = "extrator_ctm/data/extracao_brasil.sqlite"):
        self.output_dir = output_dir
        self.db = DatabaseManager(db_path=db_path)
        self.db.sync_federal_data()

    def run_federal_extraction(
        self,
        max_workers: int = 6,
        somente_tributos: bool = True,
        force_restart: bool = False,
        only_missing: bool = False,
        termo_filtro: Optional[str] = None,
    ):
        """Dispara a extração de todo o catálogo de legislação tributária federal."""
        if force_restart:
            with self.db._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("UPDATE normas_federais SET status = 'pendente'")
                conn.commit()

        pendentes = self.db.get_pendentes_federais(only_missing=only_missing)
        total_pendentes = len(pendentes)
        stats = self.db.get_stats_federais()

        console.print(
            Panel.fit(
                f"[bold cyan]EXECUÇÃO FEDERAL: EXTRATOR DE LEGISLAÇÃO TRIBUTÁRIA NACIONAL[/bold cyan]\n"
                f"• [white]Total de Normas no Catálogo Federal:[/white] [bold green]{stats['total']}[/bold green]\n"
                f"• [white]Normas a Processar Nesta Sessão:[/white] [bold cyan]{total_pendentes}[/bold cyan]\n"
                f"• [white]Já Concluídas Anteriormente:[/white] [green]{stats['sucesso']}[/green]\n"
                f"• [white]Threads Paralelas:[/white] [magenta]{max_workers}[/magenta]\n"
                f"• [white]Destino dos Markdowns:[/white] [yellow]{os.path.abspath(self.output_dir)}/FEDERAL/[/yellow]",
                border_style="cyan"
            )
        )

        manifest_path = os.path.join(self.output_dir, "FEDERAL", "MANIFESTO_FEDERAL_TRIBUTARIO.csv")
        if total_pendentes == 0:
            console.print("[bold green]✨ Todas as normas federais do catálogo já foram processadas com sucesso![/bold green]")
            self.db.export_csv_manifest_federais(manifest_path)
            return

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(bar_width=40),
            TaskProgressColumn(),
            TextColumn("• Concluídas: [bold green]{task.fields[sucessos]}[/bold green]"),
            TextColumn("• Sem Norma: [yellow]{task.fields[sem_norma]}[/yellow]"),
            TimeRemainingColumn(),
            console=console,
        ) as progress:
            task_id = progress.add_task(
                "Processando normas federais...",
                total=total_pendentes,
                sucessos=stats["sucesso"],
                sem_norma=stats["sem_norma"],
            )

            sucessos_sessao = 0
            sem_norma_sessao = 0

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(process_single_federal_norm, norm, self.output_dir, somente_tributos, termo_filtro): norm
                    for norm in pendentes
                }
                for future in as_completed(futures):
                    res = future.result()
                    self.db.update_federal_status(
                        codigo=res["codigo"],
                        status=res["status"],
                        total_normas=res["total_normas"],
                        total_artigos_tributarios=res["total_artigos_tributarios"],
                        arquivo_md=res["arquivo_md"],
                        erro_msg=res["erro"],
                    )
                    if res["status"] == "sucesso":
                        sucessos_sessao += 1
                    elif res["status"] == "sem_norma":
                        sem_norma_sessao += 1

                    progress.update(
                        task_id,
                        advance=1,
                        sucessos=stats["sucesso"] + sucessos_sessao,
                        sem_norma=stats["sem_norma"] + sem_norma_sessao,
                    )

        self.db.export_csv_manifest_federais(manifest_path)
        console.print("\n[bold green]🏁 Sessão federal finalizada com sucesso![/bold green]")
        console.print(f"📄 Manifesto federal gerado em: [cyan]{manifest_path}[/cyan]\n")

    def show_dashboard(self):
        """Exibe resumo estatístico federal no console."""
        stats = self.db.get_stats_federais()
        table = Table(title="Painel Geral de Extração Tributária Federal (União)", border_style="cyan")
        table.add_column("Métrica", style="bold white")
        table.add_column("Quantidade", justify="right", style="bold cyan")
        table.add_column("Percentual", justify="right", style="yellow")

        total = stats["total"] or len(FEDERAL_LAWS_CATALOG)
        table.add_row("Total de Normas no Catálogo Federal", str(total), "100.0%")
        table.add_row("Sucesso (Norma Federal Extraída)", str(stats["sucesso"]), f"{(stats['sucesso']/total)*100:.1f}%")
        table.add_row("Sem Norma Localizada", str(stats["sem_norma"]), f"{(stats['sem_norma']/total)*100:.1f}%")
        table.add_row("Erros / Falhas de Conexão", str(stats["erro"]), f"{(stats['erro']/total)*100:.1f}%")
        table.add_row("Pendentes / A Processar", str(stats["pendente"]), f"{(stats['pendente']/total)*100:.1f}%")
        console.print(table)
