"""
Script executável para processar os links oficiais presentes no MANIFESTO_CTM_ATUALIZADO.csv
Extrai leis tributárias (CTM / ISSQN em vigor), gera os markdowns estruturados e atualiza o manifesto.
"""

import sys
import os
import csv
import time
import argparse
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from extrator_ctm.scrapers.csv_portal_scraper import CSVPortalScraper
from extrator_ctm.parsers.iss_filter import ISSFilter
from extrator_ctm.exporters.markdown_exporter import MarkdownExporter
from extrator_ctm.engine import DatabaseManager


def run_csv_manifest_extraction(
    csv_path: str = r"c:\Users\Luiz\Downloads\Telegram Desktop\MANIFESTO_CTM_ATUALIZADO.csv",
    output_dir: str = "output",
    uf_filter: str = None,
    max_workers: int = 12,
    limit: int = None
):
    if not os.path.exists(csv_path):
        print(f"[ERRO] Arquivo CSV não encontrado em: {csv_path}")
        return

    print("=" * 80)
    print("EXTRATOR DE LEGISLAÇÃO TRIBUTÁRIA A PARTIR DOS LINKS DO MANIFESTO CSV")
    print(f"Arquivo CSV de Entrada: {csv_path}")
    print(f"Diretório de Saída Markdown: {output_dir}")
    if uf_filter:
        print(f"Filtro de UF aplicado: {uf_filter.upper()}")
    print(f"Threads simultâneas: {max_workers}")
    print("=" * 80)

    # 1. Carregar CSV
    with open(csv_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        fieldnames = list(reader.fieldnames)
        rows = list(reader)

    print(f"Total de registros no CSV: {len(rows)}")

    # 2. Filtrar municípios a processar
    to_process: List[Tuple[int, Dict[str, str]]] = []
    already_done = 0

    from extrator_ctm.config import slugify_city

    for idx, r in enumerate(rows):
        uf = r.get("UF", "").strip().upper()
        if uf_filter and uf != uf_filter.upper():
            continue

        link = (r.get("Link CTM Oficial") or "").strip()
        md_file = (r.get("Arquivo Markdown") or "").strip()

        # Se já tem markdown no CSV e o arquivo existe fisicamente, pula
        if md_file and os.path.exists(md_file) and os.path.getsize(md_file) > 100:
            already_done += 1
            continue

        # Verifica se o markdown já foi gerado na pasta output
        cidade = r.get("Município", "").strip()
        cidade_slug = slugify_city(cidade).replace("-", "_")
        expected_md = os.path.join(output_dir, uf, f"{cidade_slug}_ISS_CTM_Vigente.md")
        if os.path.exists(expected_md) and os.path.getsize(expected_md) > 100:
            r["Arquivo Markdown"] = os.path.abspath(expected_md)
            r["Status"] = "sucesso"
            already_done += 1
            continue

        if link:
            to_process.append((idx, r))

    if limit:
        to_process = to_process[:limit]

    print(f"Municípios já concluídos / com markdown válido: {already_done}")
    print(f"Municípios pendentes com links para extração oficial: {len(to_process)}")

    if not to_process:
        print("Nenhum município pendente para processar!")
        return

    # Inicializar scraper e banco
    scraper = CSVPortalScraper(timeout=10)
    db = DatabaseManager()
    lock = threading.Lock()

    success_count = 0
    fail_count = 0
    start_time = time.time()

    def process_item(item):
        idx, r = item
        cidade = r.get("Município", "").strip()
        uf = r.get("UF", "").strip()
        id_ibge = r.get("Código IBGE", "").strip()
        link = r.get("Link CTM Oficial", "").strip()
        norma_info = r.get("Norma CTM Vigente", "").strip()
        obs_info = r.get("Observação CTM", "").strip()

        try:
            norma = scraper.scrape_municipality(
                cidade=cidade,
                uf=uf,
                raw_url=link,
                norma_vigente=norma_info,
                obs=obs_info
            )
            if norma and norma.dispositivos:
                disp_iss, _ = ISSFilter.filter_norma_for_iss(norma)
                total_iss = len(disp_iss)
                md_path = MarkdownExporter.save_markdown_file(
                    normas=[norma],
                    cidade=cidade,
                    uf=uf,
                    output_dir=output_dir,
                    somente_iss=True,
                    subfolder_uf=True
                )
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                return {
                    "idx": idx,
                    "id_ibge": id_ibge,
                    "cidade": cidade,
                    "uf": uf,
                    "success": True,
                    "titulo": norma.titulo,
                    "total_normas": 1,
                    "artigos_iss": total_iss,
                    "md_path": os.path.abspath(md_path),
                    "data": now_str,
                }
        except Exception as e:
            pass

        return {
            "idx": idx,
            "id_ibge": id_ibge,
            "cidade": cidade,
            "uf": uf,
            "success": False,
            "link": link
        }

    # Salva periodicamente o CSV (com proteção para arquivo travado pelo Excel)
    output_csv_backup = os.path.join(output_dir, "MANIFESTO_CTM_ATUALIZADO.csv")
    output_csv_brasil = os.path.join(output_dir, "MANIFESTO_BRASIL_ISS_CTM.csv")
    alt_downloads_csv = os.path.join(os.path.dirname(csv_path), "MANIFESTO_CTM_ATUALIZADO_EXTRAIDO.csv")

    def save_csv_checkpoint():
        with lock:
            # 1. Sempre salva com segurança em output/
            try:
                os.makedirs(os.path.dirname(os.path.abspath(output_csv_backup)), exist_ok=True)
                with open(output_csv_backup, mode="w", encoding="utf-8-sig", newline="") as f_out:
                    writer = csv.DictWriter(f_out, fieldnames=fieldnames, delimiter=";")
                    writer.writeheader()
                    writer.writerows(rows)
            except Exception as e:
                print(f"[AVISO] Falha ao salvar backup em {output_csv_backup}: {e}")

            # 2. Salva em output/MANIFESTO_BRASIL_ISS_CTM.csv
            try:
                with open(output_csv_brasil, mode="w", encoding="utf-8-sig", newline="") as f_out:
                    writer = csv.DictWriter(f_out, fieldnames=fieldnames, delimiter=";")
                    writer.writeheader()
                    writer.writerows(rows)
            except Exception:
                pass

            # 3. Salva no CSV original da pasta Downloads
            try:
                with open(csv_path, mode="w", encoding="utf-8-sig", newline="") as f_out:
                    writer = csv.DictWriter(f_out, fieldnames=fieldnames, delimiter=";")
                    writer.writeheader()
                    writer.writerows(rows)
            except PermissionError:
                # Aberto no Excel pelo usuário, salva com nome alternativo
                try:
                    with open(alt_downloads_csv, mode="w", encoding="utf-8-sig", newline="") as f_out:
                        writer = csv.DictWriter(f_out, fieldnames=fieldnames, delimiter=";")
                        writer.writeheader()
                        writer.writerows(rows)
                except Exception:
                    pass

    print(f"\n[INICIANDO PROCESSAMENTO PARALELO COM {max_workers} WORKERS]...\n")

    processed = 0
    total_tasks = len(to_process)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process_item, item): item for item in to_process}

        for future in as_completed(futures):
            res = future.result()
            processed += 1
            idx = res["idx"]

            if res["success"]:
                success_count += 1
                with lock:
                    rows[idx]["Arquivo Markdown"] = res["md_path"]
                    rows[idx]["Total Normas"] = str(res["total_normas"])
                    rows[idx]["Artigos ISS Vigentes"] = str(res["artigos_iss"])
                    rows[idx]["Status"] = "sucesso"
                    rows[idx]["Data Extração"] = res["data"]
                    if not rows[idx].get("Norma CTM Vigente"):
                        rows[idx]["Norma CTM Vigente"] = res["titulo"][:60]

                # Atualiza no SQLite também
                try:
                    db.update_status(
                        id_ibge=int(res["id_ibge"]),
                        status="sucesso",
                        total_normas=res["total_normas"],
                        total_artigos_iss=res["artigos_iss"],
                        arquivo_md=res["md_path"],
                        erro_msg=""
                    )
                except Exception:
                    pass

                print(f"[{processed}/{total_tasks}] [OK] {res['cidade']}/{res['uf']} -> {res['titulo'][:45]} | {res['artigos_iss']} arts ISS -> {res['md_path']}")
            else:
                fail_count += 1
                print(f"[{processed}/{total_tasks}] [FALHA] {res['cidade']}/{res['uf']} -> Não foi possível extrair lei tributária do link oficial: {res['link']}")

            # Checkpoint a cada 5 municípios
            if processed % 5 == 0:
                save_csv_checkpoint()

    # Salvar final
    save_csv_checkpoint()
    
    # Também atualizar output/MANIFESTO_BRASIL_ISS_CTM.csv
    manifesto_dest = os.path.join(output_dir, "MANIFESTO_BRASIL_ISS_CTM.csv")
    try:
        db.export_csv_manifest(manifesto_dest)
    except Exception:
        pass

    elapsed = time.time() - start_time
    print("\n" + "=" * 80)
    print("EXTRAÇÃO CONCLUÍDA!")
    print(f"Tempo total: {elapsed:.2f}s ({elapsed/60:.1f} minutos)")
    print(f"Total processados nesta rodada: {processed}")
    print(f"Sucessos: {success_count}")
    print(f"Falhas / Sem norma acessível: {fail_count}")
    print(f"CSV consolidado salvo com sucesso em: {output_csv_backup}")
    print(f"Manifesto nacional atualizado em: {manifesto_dest}")
    print("=" * 80)



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extração de CTM e ISSQN usando os links oficiais do CSV")
    parser.add_argument("--csv", default=r"c:\Users\Luiz\Downloads\Telegram Desktop\MANIFESTO_CTM_ATUALIZADO.csv", help="Caminho do CSV de entrada")
    parser.add_argument("--uf", default=None, help="Filtrar por UF (ex: AC, AL, RO, SP)")
    parser.add_argument("--workers", "-w", type=int, default=12, help="Número de threads simultâneas")
    parser.add_argument("--limit", "-l", type=int, default=None, help="Limite de municípios para teste")
    parser.add_argument("--output", "-o", default="output", help="Diretório de saída")
    args = parser.parse_args()

    run_csv_manifest_extraction(
        csv_path=args.csv,
        output_dir=args.output,
        uf_filter=args.uf,
        max_workers=args.workers,
        limit=args.limit
    )
