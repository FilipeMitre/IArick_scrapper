"""
Extrator Municipal de Legislação Tributária em Vigor (CTM e ISS / ISSQN)
Interface de Linha de Comando (CLI) interativa, automatizada e com orquestração nacional.
"""

import sys
import os
import argparse
from typing import List
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from extrator_ctm.config import ISS_VARIANTS
from extrator_ctm.scrapers.mirror_scraper import MirrorScraper
from extrator_ctm.scrapers.official_scraper import OfficialPortalScraper
from extrator_ctm.searcher import WebSearcher
from extrator_ctm.parsers.law_parser import NormaMunicipal
from extrator_ctm.parsers.iss_filter import ISSFilter
from extrator_ctm.exporters.markdown_exporter import MarkdownExporter
from extrator_ctm.engine import NationalOrchestrator, DatabaseManager

console = Console()


def banner():
    console.print(
        Panel.fit(
            "[bold cyan]EXTRATOR MUNICIPAL DE LEGISLAÇÃO TRIBUTÁRIA EM VIGOR[/bold cyan]\n"
            "[yellow]Código Tributário Municipal (CTM) e Dispositivos de ISS / ISSQN[/yellow]\n"
            "[dim]Orquestração Nacional (5.571 Municípios) • Filtro Estrito de Vigência • Saída em Markdown por Estado[/dim]",
            border_style="cyan"
        )
    )


def extract_municipio(
    cidade: str,
    uf: str,
    somente_iss: bool = True,
    output_dir: str = "output"
) -> str:
    """Executa a rotina de busca, download, filtragem estrita de vigência e geração de Markdown."""
    console.print(f"\n[bold green]>>> Iniciando extração para: {cidade.title()} - {uf.upper()}[/bold green]")
    
    normas_encontradas: List[NormaMunicipal] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        # Etapa 1: Rota Direta Consolidada (CTM e Lei de ISSQN)
        task1 = progress.add_task(description="Consultando acervo compilado de leis municipais em vigor...", total=None)
        mirror = MirrorScraper()
        normas_mirror = mirror.fetch_normas_municipio(cidade, uf)
        normas_encontradas.extend(normas_mirror)
        progress.remove_task(task1)

        # Etapa 2: Busca por fontes complementares se necessário
        task2 = progress.add_task(description="Buscando fontes oficiais e portais municipais na web...", total=None)
        search_results = WebSearcher.find_municipal_sources(cidade, uf)
        progress.remove_task(task2)

        # Se não encontramos normas na rota direta, tentamos raspar a primeira fonte válida dos resultados
        if not normas_encontradas and search_results:
            task3 = progress.add_task(description="Processando portal oficial localizado na busca...", total=None)
            official_scraper = OfficialPortalScraper()
            for res in search_results[:3]:
                url = res["url"]
                if any(bad in url for bad in ["google.com", "bing.com", "facebook.com", "youtube.com"]):
                    continue
                norma_extraida = official_scraper.scrape_url(url, cidade=cidade, uf=uf)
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

    # Exibe resumo das normas localizadas
    table_normas = Table(title=f"Normas em Vigor Estruturadas ({cidade.title()}/{uf.upper()})", border_style="green")
    table_normas.add_column("Item", justify="center", style="cyan", width=6)
    table_normas.add_column("Título da Norma", style="bold white")
    table_normas.add_column("Total Artigos", justify="right", style="magenta")
    table_normas.add_column("Artigos ISS em Vigor", justify="right", style="green")

    for i, n in enumerate(normas_encontradas, 1):
        disp_iss, _ = ISSFilter.filter_norma_for_iss(n)
        table_normas.add_row(
            str(i),
            n.titulo[:60] + ("..." if len(n.titulo) > 60 else ""),
            str(len(n.dispositivos)),
            str(len(disp_iss))
        )

    console.print(table_normas)

    # Exibe tabela de variantes do ISS
    table_vars = Table(title="Ocorrência das 8 Variantes de ISS Pesquisadas", border_style="cyan")
    table_vars.add_column("Variante do Imposto", style="bold yellow")
    table_vars.add_column("Status no Texto", justify="center")

    total_stats = {v: 0 for v in ISS_VARIANTS}
    for n in normas_encontradas:
        _, stats = ISSFilter.filter_norma_for_iss(n)
        for k, v in stats.items():
            total_stats[k] += v

    for variant in ISS_VARIANTS:
        qtd = total_stats[variant]
        badge = f"[green]✔ Presente ({qtd})[/green]" if qtd > 0 else "[dim white]⚪ Não encontrada[/dim white]"
        table_vars.add_row(variant, badge)

    console.print(table_vars)

    # Exportar para Markdown organizado por UF
    caminho_arquivo = MarkdownExporter.save_markdown_file(
        normas=normas_encontradas,
        cidade=cidade,
        uf=uf,
        output_dir=output_dir,
        somente_iss=somente_iss,
        subfolder_uf=True
    )

    console.print(f"\n[bold green]✅ Sucesso! Markdown estruturado gerado em:[/bold green]")
    console.print(f"[cyan]{caminho_arquivo}[/cyan]\n")

    return caminho_arquivo


def process_batch(filepath: str, somente_iss: bool = True, output_dir: str = "output"):
    """Lê arquivo texto ou CSV contendo Cidade, UF por linha e extrai em lote."""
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


def main():
    banner()

    parser = argparse.ArgumentParser(
        description="Extrator Municipal de Legislação Tributária em Vigor (CTM e ISS/ISSQN)"
    )
    # Opções Nacionais
    parser.add_argument(
        "--brasil",
        action="store_true",
        help="Executar extração nacional completa para todos os 5.571 municípios do Brasil"
    )
    parser.add_argument(
        "--workers",
        "-w",
        type=int,
        default=10,
        help="Quantidade de threads paralelas para execução massiva (Padrão: 10)"
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Exibir painel estatístico e progresso da cobertura nacional de municípios"
    )
    parser.add_argument(
        "--manifesto",
        action="store_true",
        help="Gerar/atualizar relatório consolidado CSV com todos os municípios"
    )
    parser.add_argument(
        "--resolver-sem-norma",
        "--completar",
        action="store_true",
        help="Executar varredura multi-fonte profunda nos municípios sem norma (garantindo ZERO duplicidade)"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Forçar reprocessamento de municípios já concluídos"
    )
    parser.add_argument(
        "--csv-links",
        action="store_true",
        help="Extrair leis tributárias exclusivamente a partir dos links oficiais do CSV (sem leggicomunali)"
    )
    parser.add_argument(
        "--csv-path",
        type=str,
        default=r"c:\Users\Luiz\Downloads\Telegram Desktop\MANIFESTO_CTM_ATUALIZADO.csv",
        help="Caminho do arquivo CSV de entrada com os links oficiais"
    )
    parser.add_argument(
        "--limit",
        "-l",
        type=int,
        default=None,
        help="Limitar quantidade de municípios a processar"
    )

    # Opções Individuais / Regionais
    parser.add_argument("--cidade", "-c", type=str, help="Nome do município (ex: Joinville, Curitiba, Campinas)")
    parser.add_argument("--uf", "-u", type=str, help="Sigla da Unidade Federativa (ex: SC, PR, SP, RS, MG)")
    parser.add_argument(
        "--somente-iss",
        action="store_true",
        default=True,
        help="Filtrar estritamente os dispositivos relativos a ISS/ISSQN (Padrão: True)"
    )
    parser.add_argument(
        "--completo",
        action="store_true",
        help="Extrair todo o Código Tributário Municipal mantendo destaque para o ISS"
    )
    parser.add_argument(
        "--url",
        type=str,
        help="URL direta de uma lei, decreto ou portal oficial para raspagem pontual"
    )
    parser.add_argument(
        "--batch",
        "-b",
        type=str,
        help="Caminho para arquivo .txt ou .csv com lista de municípios (formato: Cidade, UF)"
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        default="output",
        help="Diretório onde os arquivos Markdown serão salvos (Padrão: output)"
    )

    args = parser.parse_args()

    somente_iss = not args.completo

    # 0. Extração Exclusiva a partir dos Links Oficiais do Manifesto CSV
    if args.csv_links:
        from extrair_manifesto_csv import run_csv_manifest_extraction
        run_csv_manifest_extraction(
            csv_path=args.csv_path,
            output_dir=args.output,
            uf_filter=args.uf,
            max_workers=args.workers,
            limit=args.limit
        )
        return

    # 1. Painel de Status Nacional
    if args.status:
        orchestrator = NationalOrchestrator(output_dir=args.output)
        orchestrator.show_dashboard()
        return

    # 2. Exportar Manifesto CSV
    if args.manifesto:
        db = DatabaseManager()
        db.sync_ibge_data()
        csv_path = os.path.join(args.output, "MANIFESTO_BRASIL_ISS_CTM.csv")
        db.export_csv_manifest(csv_path)
        console.print(f"[bold green]Manifesto CSV atualizado em: {csv_path}[/bold green]")
        return

    # 3. Varredura Profunda dos Municípios Sem Norma (--resolver-sem-norma)
    if args.resolver_sem_norma:
        orchestrator = NationalOrchestrator(output_dir=args.output)
        orchestrator.run_national_extraction(
            uf_filter=args.uf,
            max_workers=args.workers,
            somente_iss=somente_iss,
            force_restart=False,
            only_missing=True
        )
        return

    # 4. Execução Nacional Completa (--brasil)
    if args.brasil:
        orchestrator = NationalOrchestrator(output_dir=args.output)
        orchestrator.run_national_extraction(
            uf_filter=None,
            max_workers=args.workers,
            somente_iss=somente_iss,
            force_restart=args.force
        )
        return

    # 4. Execução de Estado Inteiro (ex: --uf SC sem --cidade)
    if args.uf and not args.cidade:
        orchestrator = NationalOrchestrator(output_dir=args.output)
        orchestrator.run_national_extraction(
            uf_filter=args.uf,
            max_workers=args.workers,
            somente_iss=somente_iss,
            force_restart=args.force
        )
        return

    # 5. Modo URL Direta
    if args.url:
        cidade = args.cidade or "Municipio_Informado"
        uf = args.uf or "BR"
        console.print(f"[cyan]Processando URL direta: {args.url}[/cyan]")
        scraper = OfficialPortalScraper()
        norma = scraper.scrape_url(args.url, cidade=cidade, uf=uf)
        if norma and norma.dispositivos:
            caminho = MarkdownExporter.save_markdown_file(
                normas=[norma],
                cidade=cidade,
                uf=uf,
                output_dir=args.output,
                somente_iss=somente_iss,
                subfolder_uf=True
            )
            console.print(f"[bold green]Arquivo salvo em: {caminho}[/bold green]")
        else:
            console.print("[red]Não foi possível extrair a norma da URL informada.[/red]")
        return

    # 6. Modo Lote personalizado
    if args.batch:
        process_batch(args.batch, somente_iss=somente_iss, output_dir=args.output)
        return

    # 7. Modo Município Específico
    if args.cidade and args.uf:
        extract_municipio(args.cidade, args.uf, somente_iss=somente_iss, output_dir=args.output)
        return

    # 8. Modo Interativo
    console.print("[bold yellow]Modo Interativo Ativado[/bold yellow]\n")
    console.print("Escolha o tipo de execução:")
    console.print("  [cyan]1[/cyan] - Extrair um município específico")
    console.print("  [cyan]2[/cyan] - Extrair um Estado (UF) inteiro")
    console.print("  [cyan]3[/cyan] - Extrair o BRASIL INTEIRO (5.571 municípios)")
    console.print("  [cyan]4[/cyan] - [bold green]Resolver os 3.961 municípios sem norma (Varredura profunda multi-fonte SEM DUPLICIDADE)[/bold green]")
    console.print("  [cyan]5[/cyan] - Ver Painel / Dashboard de status nacional")
    console.print("  [cyan]6[/cyan] - Exportar Planilha CSV (Manifesto Nacional)")
    
    try:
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
    except KeyboardInterrupt:
        console.print("\n[yellow]Operação cancelada pelo usuário.[/yellow]")


if __name__ == "__main__":
    main()
