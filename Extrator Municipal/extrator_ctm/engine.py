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

from .scrapers.mirror_scraper import MirrorScraper
from .scrapers.official_scraper import OfficialPortalScraper
from .scrapers.portal_resolver import MunicipalPortalResolver
from .searcher import WebSearcher
from .parsers.law_parser import NormaMunicipal
from .parsers.iss_filter import ISSFilter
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
