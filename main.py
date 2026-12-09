"""
Extrator Multi-Esfera de Legislação Tributária em Vigor:
- Esfera Municipal: Código Tributário Municipal (CTM) e ISS / ISSQN
- Esfera Estadual: Código Tributário Estadual (CTE), ICMS, IPVA, ITCMD
- Esfera Federal: CTN, Constituição (Sistema Tributário), LC 116/2003, LC 123/2006, Reforma Tributária, IR, IPI, PIS/COFINS
Interface de Linha de Comando (CLI) interativa, automatizada e com orquestração paralela.
"""

import os
import argparse
from typing import List, Optional
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from extrator_ctm.config import (
    ESTADOS_BRASIL,
    FEDERAL_LAWS_CATALOG,
)
from extrator_ctm.scrapers.mirror_scraper import MirrorScraper
from extrator_ctm.scrapers.official_scraper import OfficialPortalScraper
from extrator_ctm.scrapers.state_scraper import StateScraper
from extrator_ctm.scrapers.federal_scraper import FederalScraper
from extrator_ctm.searcher import WebSearcher
from extrator_ctm.parsers.law_parser import NormaMunicipal
from extrator_ctm.parsers.tax_filter import TaxFilter
from extrator_ctm.exporters.markdown_exporter import MarkdownExporter
from extrator_ctm.engine import (
    NationalOrchestrator,
    StateOrchestrator,
    FederalOrchestrator,
    DatabaseManager,
)

console = Console()


def banner():
    console.print(
        Panel.fit(
            "[bold cyan]EXTRATOR DE LEGISLAÇÃO TRIBUTÁRIA EM VIGOR[/bold cyan]\n"
            "[yellow]Esferas Municipal (CTM/ISS) • Estadual (CTE/ICMS/IPVA/ITCMD) • Federal (CTN/PIS/COFINS/IR/IBS/CBS)[/yellow]\n"
            "[dim]Orquestração Paralela • Filtro Estrito de Vigência • Saída Estruturada em Markdown[/dim]",
            border_style="cyan",
        )
    )


def _display_extraction_summary(
    normas: List[NormaMunicipal],
    escopo_titulo: str,
    esfera: str = "municipal",
    termo_filtro: Optional[str] = None,
):
    """Exibe no console o resumo das normas estruturadas e ocorrências das variantes tributárias."""
    esfera_norm = (esfera or "municipal").lower().strip()
    variants = TaxFilter.get_variants_for_sphere(esfera_norm)

    col_filtrados = "Artigos ISS em Vigor" if esfera_norm == "municipal" else "Artigos Tributários em Vigor"
    table_normas = Table(title=f"Normas em Vigor Estruturadas ({escopo_titulo})", border_style="green")
    table_normas.add_column("Item", justify="center", style="cyan", width=6)
    table_normas.add_column("Título da Norma", style="bold white")
    table_normas.add_column("Total Artigos", justify="right", style="magenta")
    table_normas.add_column(col_filtrados, justify="right", style="green")

    total_stats = {v: 0 for v in variants}
    for i, n in enumerate(normas, 1):
        disp_filt, stats = TaxFilter.filter_norma(n, esfera=esfera_norm, termo_especifico=termo_filtro)
        for k, v in stats.items():
            total_stats[k] = total_stats.get(k, 0) + v

        table_normas.add_row(
            str(i),
            n.titulo[:60] + ("..." if len(n.titulo) > 60 else ""),
            str(len(n.dispositivos)),
            str(len(disp_filt)),
        )

    console.print(table_normas)

    titulo_vars = (
        "Ocorrência das 8 Variantes de ISS Pesquisadas"
        if esfera_norm == "municipal"
        else f"Ocorrência das Variantes Tributárias ({esfera_norm.capitalize()})"
    )
    table_vars = Table(title=titulo_vars, border_style="cyan")
    table_vars.add_column("Variante do Tributo", style="bold yellow")
    table_vars.add_column("Status no Texto", justify="center")

    for variant in variants:
        qtd = total_stats.get(variant, 0)
        badge = f"[green]✔ Presente ({qtd})[/green]" if qtd > 0 else "[dim white]⚪ Não encontrada[/dim white]"
        table_vars.add_row(variant, badge)

    console.print(table_vars)


def extract_municipio(
    cidade: str,
    uf: str,
    somente_iss: bool = True,
    output_dir: str = "output",
) -> str:
    """Executa a rotina de busca, download, filtragem estrita de vigência e geração de Markdown municipal."""
    console.print(f"\n[bold green]>>> Iniciando extração MUNICIPAL para: {cidade.title()} - {uf.upper()}[/bold green]")

    normas_encontradas: List[NormaMunicipal] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        task1 = progress.add_task(description="Consultando acervo compilado de leis municipais em vigor...", total=None)
        mirror = MirrorScraper()
        normas_mirror = mirror.fetch_normas_municipio(cidade, uf)
        normas_encontradas.extend(normas_mirror)
        progress.remove_task(task1)

        task2 = progress.add_task(description="Buscando fontes oficiais e portais municipais na web...", total=None)
        search_results = WebSearcher.find_municipal_sources(cidade, uf)
        progress.remove_task(task2)

        if not normas_encontradas and search_results:
            task3 = progress.add_task(description="Processando portal oficial localizado na busca...", total=None)
            official_scraper = OfficialPortalScraper()
            for res in search_results[:3]:
                url = res["url"]
                if any(bad in url for bad in ["google.com", "bing.com", "facebook.com", "youtube.com"]):
                    continue
                norma_extraida = official_scraper.scrape_url(url, cidade=cidade, uf=uf, esfera="municipal")
                if norma_extraida and norma_extraida.dispositivos:
                    normas_encontradas.append(norma_extraida)
                    break
            progress.remove_task(task3)

    if not normas_encontradas:
        console.print(f"[bold red]❌ Não foi possível extrair a legislação automaticamente para {cidade} - {uf}.[/bold red]")
        if search_results:
            console.print("[yellow]Fontes sugeridas localizadas para consulta manual:[/yellow]")
            for r in search_results[:4]:
                console.print(f"  • {r['title']}: [link={r['url']}]{r['url']}[/link]")
        return ""

    _display_extraction_summary(normas_encontradas, f"{cidade.title()}/{uf.upper()}", esfera="municipal")

    caminho_arquivo = MarkdownExporter.save_markdown_file(
        normas=normas_encontradas,
        cidade=cidade,
        uf=uf,
        output_dir=output_dir,
        somente_iss=somente_iss,
        subfolder_uf=True,
        esfera="municipal",
    )

    console.print("\n[bold green]✅ Sucesso! Markdown estruturado gerado em:[/bold green]")
    console.print(f"[cyan]{caminho_arquivo}[/cyan]\n")
    return caminho_arquivo


def extract_estadual(
    uf: str,
    tributo: Optional[str] = None,
    somente_tributos: bool = True,
    output_dir: str = "output",
) -> str:
    """Executa a rotina de busca, extração, filtragem de vigência e Markdown para um Estado (UF)."""
    uf_upper = uf.upper().strip()
    estado_info = ESTADOS_BRASIL.get(uf_upper)
    if not estado_info:
        console.print(f"[bold red]❌ UF inválida: '{uf}'. Informe uma sigla válida (ex: SC, SP, MG, PR).[/bold red]")
        return ""

    estado_nome = estado_info["nome"]
    escopo_txt = f"{estado_nome} ({uf_upper})" + (f" - {tributo}" if tributo else "")
    console.print(f"\n[bold green]>>> Iniciando extração ESTADUAL para: {escopo_txt}[/bold green]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        task = progress.add_task(
            description=f"Consultando portais SEFAZ, Assembleia Legislativa e repositórios de {uf_upper}...",
            total=None,
        )
        scraper = StateScraper()
        normas_encontradas, search_results = scraper.fetch_normas_estado(uf_upper, tributo=tributo)
        progress.remove_task(task)

    if not normas_encontradas:
        console.print(f"[bold red]❌ Não foi possível extrair a legislação estadual automaticamente para {estado_nome} ({uf_upper}).[/bold red]")
        if search_results:
            console.print("[yellow]Fontes sugeridas localizadas para consulta manual:[/yellow]")
            for r in search_results[:5]:
                console.print(f"  • {r['title']}: [link={r['url']}]{r['url']}[/link]")
        return ""

    _display_extraction_summary(
        normas_encontradas,
        f"{estado_nome}/{uf_upper}",
        esfera="estadual",
        termo_filtro=tributo,
    )

    caminho_arquivo = MarkdownExporter.save_markdown_file(
        normas=normas_encontradas,
        cidade=estado_nome,
        uf=uf_upper,
        output_dir=output_dir,
        somente_iss=somente_tributos,
        subfolder_uf=True,
        esfera="estadual",
        termo_filtro=tributo,
    )

    console.print("\n[bold green]✅ Sucesso! Markdown estadual estruturado gerado em:[/bold green]")
    console.print(f"[cyan]{caminho_arquivo}[/cyan]\n")
    return caminho_arquivo


def extract_federal(
    termo: Optional[str] = None,
    codigo: Optional[str] = None,
    somente_tributos: bool = True,
    output_dir: str = "output",
) -> str:
    """Executa a rotina de busca, extração, filtragem de vigência e Markdown para normas da União."""
    alvo = codigo or termo or "CTN"
    console.print(f"\n[bold green]>>> Iniciando extração FEDERAL para: {alvo}[/bold green]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        task = progress.add_task(
            description=f"Consultando portal oficial federal (Planalto / legislação compilada) para '{alvo}'...",
            total=None,
        )
        scraper = FederalScraper()
        normas_encontradas, search_results = scraper.fetch_normas_federais(termo=termo, codigo=codigo)
        progress.remove_task(task)

    if not normas_encontradas:
        console.print(f"[bold red]❌ Não foi possível extrair a norma federal '{alvo}' automaticamente.[/bold red]")
        if search_results:
            console.print("[yellow]Fontes sugeridas localizadas para consulta manual:[/yellow]")
            for r in search_results[:5]:
                console.print(f"  • {r['title']}: [link={r['url']}]{r['url']}[/link]")
        return ""

    _display_extraction_summary(
        normas_encontradas,
        f"Federal - {alvo}",
        esfera="federal",
        termo_filtro=termo if not codigo else None,
    )

    nome_arq = f"{codigo}_Vigente.md" if codigo else None
    caminho_arquivo = MarkdownExporter.save_markdown_file(
        normas=normas_encontradas,
        cidade=alvo,
        uf="BR",
        output_dir=output_dir,
        somente_iss=somente_tributos,
        subfolder_uf=False,
        esfera="federal",
        termo_filtro=termo if not codigo else None,
        nome_arquivo=nome_arq,
    )

    console.print("\n[bold green]✅ Sucesso! Markdown federal estruturado gerado em:[/bold green]")
    console.print(f"[cyan]{caminho_arquivo}[/cyan]\n")
    return caminho_arquivo


def process_batch(filepath: str, somente_iss: bool = True, output_dir: str = "output"):
    """Lê arquivo texto ou CSV contendo Cidade, UF por linha e extrai em lote (Esfera Municipal)."""
    if not os.path.exists(filepath):
        console.print(f"[red]Arquivo em lote '{filepath}' não encontrado.[/red]")
        return

    with open(filepath, "r", encoding="utf-8") as f:
        linhas = [l.strip() for l in f.readlines() if l.strip() and not l.startswith("#")]

    console.print(f"[bold cyan]Iniciando processamento em lote de {len(linhas)} município(s)...[/bold cyan]")
    for linha in linhas:
        partes = [p.strip() for p in linha.replace(";", ",").split(",")]
        if len(partes) >= 2:
            cidade = partes[0]
            uf = partes[1]
            try:
                extract_municipio(cidade, uf, somente_iss=somente_iss, output_dir=output_dir)
            except Exception as e:
                console.print(f"[red]Erro ao processar {cidade}/{uf}: {e}[/red]")


def process_batch_estadual(filepath: str, somente_tributos: bool = True, output_dir: str = "output"):
    """Lê arquivo texto ou CSV contendo UF (e opcionalmente Tributo) por linha e extrai em lote."""
    if not os.path.exists(filepath):
        console.print(f"[red]Arquivo em lote '{filepath}' não encontrado.[/red]")
        return

    with open(filepath, "r", encoding="utf-8") as f:
        linhas = [l.strip() for l in f.readlines() if l.strip() and not l.startswith("#")]

    console.print(f"[bold cyan]Iniciando processamento estadual em lote de {len(linhas)} registro(s)...[/bold cyan]")
    for linha in linhas:
        partes = [p.strip() for p in linha.replace(";", ",").split(",") if p.strip()]
        if not partes:
            continue
        uf = partes[0].upper()
        tributo = partes[1] if len(partes) >= 2 else None
        try:
            extract_estadual(uf, tributo=tributo, somente_tributos=somente_tributos, output_dir=output_dir)
        except Exception as e:
            console.print(f"[red]Erro ao processar estado {uf}: {e}[/red]")


def process_batch_federal(filepath: str, somente_tributos: bool = True, output_dir: str = "output"):
    """Lê arquivo texto contendo códigos/termos de normas federais por linha e extrai em lote."""
    if not os.path.exists(filepath):
        console.print(f"[red]Arquivo em lote '{filepath}' não encontrado.[/red]")
        return

    with open(filepath, "r", encoding="utf-8") as f:
        linhas = [l.strip() for l in f.readlines() if l.strip() and not l.startswith("#")]

    console.print(f"[bold cyan]Iniciando processamento federal em lote de {len(linhas)} norma(s)...[/bold cyan]")
    for linha in linhas:
        matches = FederalScraper.match_catalog_entries(linha)
        codigo = matches[0]["codigo"] if len(matches) == 1 else None
        try:
            extract_federal(termo=linha, codigo=codigo, somente_tributos=somente_tributos, output_dir=output_dir)
        except Exception as e:
            console.print(f"[red]Erro ao processar norma federal '{linha}': {e}[/red]")


def _interactive_municipal(args, somente_iss: bool):
    """Fluxo interativo da Esfera Municipal."""
    console.print("\n[bold yellow]Esfera Selecionada: MUNICIPAL (CTM e ISS/ISSQN)[/bold yellow]\n")
    console.print("Escolha o tipo de execução:")
    console.print("  [cyan]1[/cyan] - Extrair um município específico")
    console.print("  [cyan]2[/cyan] - Extrair um Estado (UF) inteiro (todos os municípios da UF)")
    console.print("  [cyan]3[/cyan] - Extrair o BRASIL INTEIRO (5.571 municípios)")
    console.print("  [cyan]4[/cyan] - [bold green]Resolver municípios sem norma (Varredura profunda multi-fonte SEM DUPLICIDADE)[/bold green]")
    console.print("  [cyan]5[/cyan] - Ver Painel / Dashboard de status municipal")
    console.print("  [cyan]6[/cyan] - Exportar Planilha CSV (Manifesto Municipal)")

    opcao = input("\nDigite a opção desejada (1-6): ").strip()
    if opcao == "1":
        cidade_input = input("Nome do Município (ex: Curitiba, Joinville, Campinas): ").strip()
        uf_input = input("Sigla do Estado / UF (ex: PR, SC, SP): ").strip()
        resp_escopo = input("Deseja filtrar apenas artigos de ISS/ISSQN? (S/n): ").strip().lower()
        extract_municipio(cidade_input, uf_input, somente_iss=(resp_escopo != "n"), output_dir=args.output)
    elif opcao == "2":
        uf_input = input("Sigla do Estado / UF a extrair (ex: SC, PR, SP, RS, MG): ").strip().upper()
        orchestrator = NationalOrchestrator(output_dir=args.output)
        orchestrator.run_national_extraction(uf_filter=uf_input, max_workers=args.workers, somente_iss=somente_iss)
    elif opcao == "3":
        confirm = input("Deseja iniciar a extração para todos os 5.571 municípios do Brasil? (S/n): ").strip().lower()
        if confirm != "n":
            orchestrator = NationalOrchestrator(output_dir=args.output)
            orchestrator.run_national_extraction(uf_filter=None, max_workers=args.workers, somente_iss=somente_iss)
    elif opcao == "4":
        console.print("[cyan]Iniciando varredura profunda dos municípios sem norma com garantia de ZERO duplicidade...[/cyan]")
        orchestrator = NationalOrchestrator(output_dir=args.output)
        orchestrator.run_national_extraction(uf_filter=None, max_workers=args.workers, somente_iss=somente_iss, only_missing=True)
    elif opcao == "5":
        orchestrator = NationalOrchestrator(output_dir=args.output)
        orchestrator.show_dashboard()
    elif opcao == "6":
        db = DatabaseManager()
        db.sync_ibge_data()
        csv_path = os.path.join(args.output, "MANIFESTO_BRASIL_ISS_CTM.csv")
        db.export_csv_manifest(csv_path)
        console.print(f"[bold green]Manifesto CSV atualizado em: {csv_path}[/bold green]")
    else:
        console.print("[yellow]Opção inválida.[/yellow]")


def _interactive_estadual(args, somente_tributos: bool):
    """Fluxo interativo da Esfera Estadual."""
    console.print("\n[bold yellow]Esfera Selecionada: ESTADUAL (CTE, ICMS, IPVA, ITCMD)[/bold yellow]\n")
    console.print("Escolha o tipo de execução:")
    console.print("  [cyan]1[/cyan] - Extrair legislação tributária de um Estado (UF) específico")
    console.print("  [cyan]2[/cyan] - Extrair TODOS os 27 Estados (26 Estados + DF)")
    console.print("  [cyan]3[/cyan] - Extrair por URL direta estadual")
    console.print("  [cyan]4[/cyan] - Extrair em lote a partir de arquivo (.txt / .csv de UFs)")
    console.print("  [cyan]5[/cyan] - Ver Painel / Dashboard de status estadual")
    console.print("  [cyan]6[/cyan] - Exportar Planilha CSV (Manifesto Estadual)")

    opcao = input("\nDigite a opção desejada (1-6): ").strip()
    if opcao == "1":
        uf_input = input("Sigla do Estado / UF (ex: SC, SP, MG, PR, RJ): ").strip().upper()
        tributo_input = input("Tributo específico (opcional: ICMS, IPVA, ITCMD ou Enter para geral): ").strip() or None
        resp_escopo = input("Deseja filtrar apenas dispositivos tributários relevantes? (S/n): ").strip().lower()
        extract_estadual(
            uf_input,
            tributo=tributo_input,
            somente_tributos=(resp_escopo != "n"),
            output_dir=args.output,
        )
    elif opcao == "2":
        tributo_input = input("Tributo específico (opcional: ICMS, IPVA, ITCMD ou Enter para geral): ").strip() or None
        confirm = input("Deseja iniciar a extração estadual para todas as 27 UFs? (S/n): ").strip().lower()
        if confirm != "n":
            orchestrator = StateOrchestrator(output_dir=args.output)
            orchestrator.run_state_extraction(
                uf_filter=None,
                max_workers=args.workers,
                somente_tributos=somente_tributos,
                tributo=tributo_input,
            )
    elif opcao == "3":
        url_input = input("URL direta da norma estadual (HTML ou PDF): ").strip()
        uf_input = input("Sigla do Estado / UF (ex: SC, SP, MG): ").strip().upper() or "BR"
        estado_nome = ESTADOS_BRASIL.get(uf_input, {}).get("nome", uf_input)
        scraper = OfficialPortalScraper()
        norma = scraper.scrape_url(url_input, cidade=estado_nome, uf=uf_input, esfera="estadual")
        if norma and norma.dispositivos:
            caminho = MarkdownExporter.save_markdown_file(
                normas=[norma],
                cidade=estado_nome,
                uf=uf_input,
                output_dir=args.output,
                somente_iss=somente_tributos,
                subfolder_uf=True,
                esfera="estadual",
            )
            console.print(f"[bold green]Arquivo estadual salvo em: {caminho}[/bold green]")
        else:
            console.print("[red]Não foi possível extrair a norma estadual da URL informada.[/red]")
    elif opcao == "4":
        batch_path = input("Caminho do arquivo .txt/.csv com lista de UFs: ").strip()
        process_batch_estadual(batch_path, somente_tributos=somente_tributos, output_dir=args.output)
    elif opcao == "5":
        orchestrator = StateOrchestrator(output_dir=args.output)
        orchestrator.show_dashboard()
    elif opcao == "6":
        db = DatabaseManager()
        db.sync_estados_data()
        csv_path = os.path.join(args.output, "ESTADUAL", "MANIFESTO_ESTADUAL_TRIBUTARIO.csv")
        db.export_csv_manifest_estados(csv_path)
        console.print(f"[bold green]Manifesto Estadual CSV atualizado em: {csv_path}[/bold green]")
    else:
        console.print("[yellow]Opção inválida.[/yellow]")


def _interactive_federal(args, somente_tributos: bool):
    """Fluxo interativo da Esfera Federal."""
    console.print("\n[bold yellow]Esfera Selecionada: FEDERAL (Legislação Tributária da União)[/bold yellow]\n")
    console.print("Escolha o tipo de execução:")
    console.print("  [cyan]1[/cyan] - Extrair uma norma ou tributo federal específico (Catálogo ou Busca)")
    console.print(f"  [cyan]2[/cyan] - Extrair TODAS as {len(FEDERAL_LAWS_CATALOG)} normas do catálogo tributário federal")
    console.print("  [cyan]3[/cyan] - Extrair por URL direta federal (Planalto, RFB, Câmara, Senado)")
    console.print("  [cyan]4[/cyan] - Ver Painel / Dashboard de status federal")
    console.print("  [cyan]5[/cyan] - Exportar Planilha CSV (Manifesto Federal)")

    opcao = input("\nDigite a opção desejada (1-5): ").strip()
    if opcao == "1":
        table = Table(title="Catálogo de Normas Tributárias Federais Disponíveis", border_style="cyan")
        table.add_column("Nº", justify="right", style="cyan", width=4)
        table.add_column("Código", style="bold yellow")
        table.add_column("Norma", style="white")
        table.add_column("Tributo Principal", style="green")
        for idx, item in enumerate(FEDERAL_LAWS_CATALOG, 1):
            table.add_row(str(idx), item["codigo"], item["titulo"], item["tributo_principal"])
        console.print(table)

        escolha = input(
            "\nDigite o número (1-" + str(len(FEDERAL_LAWS_CATALOG)) + "), código (ex: CTN, LC_116_2003) ou termo/lei para busca: "
        ).strip()
        resp_escopo = input("Deseja filtrar apenas dispositivos tributários relevantes? (S/n): ").strip().lower()
        filtrar = resp_escopo != "n"

        if escolha.isdigit() and 1 <= int(escolha) <= len(FEDERAL_LAWS_CATALOG):
            entry = FEDERAL_LAWS_CATALOG[int(escolha) - 1]
            extract_federal(codigo=entry["codigo"], somente_tributos=filtrar, output_dir=args.output)
        else:
            matches = FederalScraper.match_catalog_entries(escolha)
            codigo = matches[0]["codigo"] if len(matches) == 1 else None
            extract_federal(termo=escolha, codigo=codigo, somente_tributos=filtrar, output_dir=args.output)
    elif opcao == "2":
        confirm = input(f"Deseja iniciar a extração de todas as {len(FEDERAL_LAWS_CATALOG)} normas federais do catálogo? (S/n): ").strip().lower()
        if confirm != "n":
            orchestrator = FederalOrchestrator(output_dir=args.output)
            orchestrator.run_federal_extraction(
                max_workers=args.workers,
                somente_tributos=somente_tributos,
            )
    elif opcao == "3":
        url_input = input("URL direta da norma federal (ex: link Planalto): ").strip()
        nome_input = input("Nome/título identificador da norma (opcional): ").strip() or "Norma_Federal"
        scraper = OfficialPortalScraper()
        norma = scraper.scrape_url(url_input, cidade=nome_input, uf="BR", esfera="federal")
        if norma and norma.dispositivos:
            caminho = MarkdownExporter.save_markdown_file(
                normas=[norma],
                cidade=nome_input,
                uf="BR",
                output_dir=args.output,
                somente_iss=somente_tributos,
                subfolder_uf=False,
                esfera="federal",
            )
            console.print(f"[bold green]Arquivo federal salvo em: {caminho}[/bold green]")
        else:
            console.print("[red]Não foi possível extrair a norma federal da URL informada.[/red]")
    elif opcao == "4":
        orchestrator = FederalOrchestrator(output_dir=args.output)
        orchestrator.show_dashboard()
    elif opcao == "5":
        db = DatabaseManager()
        db.sync_federal_data()
        csv_path = os.path.join(args.output, "FEDERAL", "MANIFESTO_FEDERAL_TRIBUTARIO.csv")
        db.export_csv_manifest_federais(csv_path)
        console.print(f"[bold green]Manifesto Federal CSV atualizado em: {csv_path}[/bold green]")
    else:
        console.print("[yellow]Opção inválida.[/yellow]")


def main():
    banner()

    parser = argparse.ArgumentParser(
        description="Extrator Multi-Esfera de Legislação Tributária em Vigor (Municipal, Estadual e Federal)"
    )
    parser.add_argument(
        "--esfera",
        "-e",
        choices=["municipal", "estadual", "federal"],
        default=None,
        help="Esfera legislativa da extração: municipal, estadual ou federal",
    )
    parser.add_argument(
        "--termo",
        "-t",
        type=str,
        default=None,
        help="Tributo ou norma específica para busca/filtro (ex: ICMS, IPVA, CTN, LC 116, PIS)",
    )
    # Opções Nacionais / Em Massa
    parser.add_argument(
        "--brasil",
        "--todos",
        dest="brasil",
        action="store_true",
        help="Executar extração completa da esfera selecionada (5.571 municípios, 27 estados ou catálogo federal)",
    )
    parser.add_argument(
        "--workers",
        "-w",
        type=int,
        default=10,
        help="Quantidade de threads paralelas para execução massiva (Padrão: 10)",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Exibir painel estatístico e progresso da cobertura da esfera selecionada",
    )
    parser.add_argument(
        "--manifesto",
        action="store_true",
        help="Gerar/atualizar relatório consolidado CSV da esfera selecionada",
    )
    parser.add_argument(
        "--resolver-sem-norma",
        "--completar",
        action="store_true",
        help="Executar varredura multi-fonte profunda nos itens sem norma (garantindo ZERO duplicidade)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Forçar reprocessamento de itens já concluídos",
    )
    parser.add_argument(
        "--csv-links",
        action="store_true",
        help="Extrair leis tributárias municipais exclusivamente a partir dos links oficiais do CSV",
    )
    parser.add_argument(
        "--csv-path",
        type=str,
        default=r"c:\Users\Luiz\Downloads\Telegram Desktop\MANIFESTO_CTM_ATUALIZADO.csv",
        help="Caminho do arquivo CSV de entrada com os links oficiais",
    )
    parser.add_argument(
        "--limit",
        "-l",
        type=int,
        default=None,
        help="Limitar quantidade de itens a processar",
    )

    # Opções Individuais / Regionais
    parser.add_argument("--cidade", "-c", type=str, help="Nome do município (Esfera Municipal)")
    parser.add_argument("--uf", "-u", type=str, help="Sigla da Unidade Federativa (ex: SC, PR, SP, RS, MG)")
    parser.add_argument(
        "--somente-iss",
        action="store_true",
        default=True,
        help="Filtrar dispositivos específicos do tributo da esfera (Padrão: True)",
    )
    parser.add_argument(
        "--completo",
        action="store_true",
        help="Extrair a norma completa em vigor sem filtrar por tributo específico",
    )
    parser.add_argument(
        "--url",
        type=str,
        help="URL direta de uma lei, decreto ou portal oficial para raspagem pontual",
    )
    parser.add_argument(
        "--batch",
        "-b",
        type=str,
        help="Caminho para arquivo .txt ou .csv com lista para extração em lote",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        default="output",
        help="Diretório onde os arquivos Markdown serão salvos (Padrão: output)",
    )

    args = parser.parse_args()
    somente_tributos = not args.completo

    # Determina se há flags de ação diretas (para manter compatibilidade com CLI municipal existente)
    has_cli_action = any([
        args.csv_links,
        args.status,
        args.manifesto,
        args.resolver_sem_norma,
        args.brasil,
        args.uf,
        args.url,
        args.batch,
        args.cidade,
        args.termo,
    ])
    esfera = args.esfera or ("municipal" if has_cli_action else None)

    # 0. Extração Exclusiva a partir dos Links Oficiais do Manifesto CSV (Municipal)
    if args.csv_links:
        from extrair_manifesto_csv import run_csv_manifest_extraction
        run_csv_manifest_extraction(
            csv_path=args.csv_path,
            output_dir=args.output,
            uf_filter=args.uf,
            max_workers=args.workers,
            limit=args.limit,
        )
        return

    # Execução via CLI para Esfera ESTADUAL
    if esfera == "estadual":
        if args.status:
            StateOrchestrator(output_dir=args.output).show_dashboard()
            return
        if args.manifesto:
            db = DatabaseManager()
            db.sync_estados_data()
            csv_path = os.path.join(args.output, "ESTADUAL", "MANIFESTO_ESTADUAL_TRIBUTARIO.csv")
            db.export_csv_manifest_estados(csv_path)
            console.print(f"[bold green]Manifesto Estadual CSV atualizado em: {csv_path}[/bold green]")
            return
        if args.resolver_sem_norma:
            StateOrchestrator(output_dir=args.output).run_state_extraction(
                uf_filter=args.uf,
                max_workers=args.workers,
                somente_tributos=somente_tributos,
                force_restart=False,
                only_missing=True,
                tributo=args.termo,
            )
            return
        if args.brasil:
            StateOrchestrator(output_dir=args.output).run_state_extraction(
                uf_filter=None,
                max_workers=args.workers,
                somente_tributos=somente_tributos,
                force_restart=args.force,
                tributo=args.termo,
            )
            return
        if args.url:
            uf = (args.uf or "BR").upper()
            estado_nome = ESTADOS_BRASIL.get(uf, {}).get("nome", uf)
            console.print(f"[cyan]Processando URL estadual direta: {args.url}[/cyan]")
            norma = OfficialPortalScraper().scrape_url(args.url, cidade=estado_nome, uf=uf, esfera="estadual")
            if norma and norma.dispositivos:
                caminho = MarkdownExporter.save_markdown_file(
                    normas=[norma],
                    cidade=estado_nome,
                    uf=uf,
                    output_dir=args.output,
                    somente_iss=somente_tributos,
                    subfolder_uf=True,
                    esfera="estadual",
                    termo_filtro=args.termo,
                )
                console.print(f"[bold green]Arquivo salvo em: {caminho}[/bold green]")
            else:
                console.print("[red]Não foi possível extrair a norma estadual da URL informada.[/red]")
            return
        if args.batch:
            process_batch_estadual(args.batch, somente_tributos=somente_tributos, output_dir=args.output)
            return
        if args.uf:
            extract_estadual(args.uf, tributo=args.termo, somente_tributos=somente_tributos, output_dir=args.output)
            return

    # Execução via CLI para Esfera FEDERAL
    if esfera == "federal":
        if args.status:
            FederalOrchestrator(output_dir=args.output).show_dashboard()
            return
        if args.manifesto:
            db = DatabaseManager()
            db.sync_federal_data()
            csv_path = os.path.join(args.output, "FEDERAL", "MANIFESTO_FEDERAL_TRIBUTARIO.csv")
            db.export_csv_manifest_federais(csv_path)
            console.print(f"[bold green]Manifesto Federal CSV atualizado em: {csv_path}[/bold green]")
            return
        if args.resolver_sem_norma:
            FederalOrchestrator(output_dir=args.output).run_federal_extraction(
                max_workers=args.workers,
                somente_tributos=somente_tributos,
                force_restart=False,
                only_missing=True,
                termo_filtro=args.termo,
            )
            return
        if args.brasil:
            FederalOrchestrator(output_dir=args.output).run_federal_extraction(
                max_workers=args.workers,
                somente_tributos=somente_tributos,
                force_restart=args.force,
                termo_filtro=args.termo,
            )
            return
        if args.url:
            nome = args.termo or "Norma_Federal"
            console.print(f"[cyan]Processando URL federal direta: {args.url}[/cyan]")
            norma = OfficialPortalScraper().scrape_url(args.url, cidade=nome, uf="BR", esfera="federal")
            if norma and norma.dispositivos:
                caminho = MarkdownExporter.save_markdown_file(
                    normas=[norma],
                    cidade=nome,
                    uf="BR",
                    output_dir=args.output,
                    somente_iss=somente_tributos,
                    subfolder_uf=False,
                    esfera="federal",
                    termo_filtro=args.termo,
                )
                console.print(f"[bold green]Arquivo salvo em: {caminho}[/bold green]")
            else:
                console.print("[red]Não foi possível extrair a norma federal da URL informada.[/red]")
            return
        if args.batch:
            process_batch_federal(args.batch, somente_tributos=somente_tributos, output_dir=args.output)
            return
        if args.termo:
            matches = FederalScraper.match_catalog_entries(args.termo)
            codigo = matches[0]["codigo"] if len(matches) == 1 else None
            extract_federal(termo=args.termo, codigo=codigo, somente_tributos=somente_tributos, output_dir=args.output)
            return

    # Execução via CLI para Esfera MUNICIPAL (compatível com todas as opções originais)
    if esfera == "municipal":
        if args.status:
            NationalOrchestrator(output_dir=args.output).show_dashboard()
            return
        if args.manifesto:
            db = DatabaseManager()
            db.sync_ibge_data()
            csv_path = os.path.join(args.output, "MANIFESTO_BRASIL_ISS_CTM.csv")
            db.export_csv_manifest(csv_path)
            console.print(f"[bold green]Manifesto CSV atualizado em: {csv_path}[/bold green]")
            return
        if args.resolver_sem_norma:
            NationalOrchestrator(output_dir=args.output).run_national_extraction(
                uf_filter=args.uf,
                max_workers=args.workers,
                somente_iss=somente_tributos,
                force_restart=False,
                only_missing=True,
            )
            return
        if args.brasil:
            NationalOrchestrator(output_dir=args.output).run_national_extraction(
                uf_filter=None,
                max_workers=args.workers,
                somente_iss=somente_tributos,
                force_restart=args.force,
            )
            return
        if args.uf and not args.cidade:
            NationalOrchestrator(output_dir=args.output).run_national_extraction(
                uf_filter=args.uf,
                max_workers=args.workers,
                somente_iss=somente_tributos,
                force_restart=args.force,
            )
            return
        if args.url:
            cidade = args.cidade or "Municipio_Informado"
            uf = args.uf or "BR"
            console.print(f"[cyan]Processando URL direta: {args.url}[/cyan]")
            norma = OfficialPortalScraper().scrape_url(args.url, cidade=cidade, uf=uf, esfera="municipal")
            if norma and norma.dispositivos:
                caminho = MarkdownExporter.save_markdown_file(
                    normas=[norma],
                    cidade=cidade,
                    uf=uf,
                    output_dir=args.output,
                    somente_iss=somente_tributos,
                    subfolder_uf=True,
                    esfera="municipal",
                )
                console.print(f"[bold green]Arquivo salvo em: {caminho}[/bold green]")
            else:
                console.print("[red]Não foi possível extrair a norma da URL informada.[/red]")
            return
        if args.batch:
            process_batch(args.batch, somente_iss=somente_tributos, output_dir=args.output)
            return
        if args.cidade and args.uf:
            extract_municipio(args.cidade, args.uf, somente_iss=somente_tributos, output_dir=args.output)
            return

    # 8. Modo Interativo — Seleção inicial da Esfera da Extração
    console.print("[bold yellow]Modo Interativo Ativado[/bold yellow]\n")
    try:
        if not esfera:
            console.print("Selecione a [bold cyan]esfera[/bold cyan] que deseja capturar:")
            console.print("  [cyan]1[/cyan] - [bold white]Municipal[/bold white] (CTM e ISS / ISSQN)")
            console.print("  [cyan]2[/cyan] - [bold white]Estadual[/bold white] (Código Tributário Estadual, ICMS, IPVA, ITCMD)")
            console.print("  [cyan]3[/cyan] - [bold white]Federal[/bold white] (CTN, LC 116/2003, LC 123/2006, IR, IPI, PIS/COFINS, IBS/CBS)")

            esfera_opt = input("\nDigite a esfera desejada (1-3): ").strip()
            esfera_map = {"1": "municipal", "2": "estadual", "3": "federal"}
            esfera = esfera_map.get(esfera_opt)
            if not esfera:
                console.print("[yellow]Esfera inválida. Escolha 1, 2 ou 3.[/yellow]")
                return

        if esfera == "municipal":
            _interactive_municipal(args, somente_tributos)
        elif esfera == "estadual":
            _interactive_estadual(args, somente_tributos)
        elif esfera == "federal":
            _interactive_federal(args, somente_tributos)
    except KeyboardInterrupt:
        console.print("\n[yellow]Operação cancelada pelo usuário.[/yellow]")


if __name__ == "__main__":
    main()
