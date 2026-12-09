import os
import shutil
import csv

# Se restaurarmos os arquivos do _arquivados_leggicomunali para output:
archive_dir = r"output\_arquivados_leggicomunali"
output_dir = "output"

# Vamos ver quantos arquivos existem no arquivo
archived_files = []
if os.path.exists(archive_dir):
    for root, dirs, files in os.walk(archive_dir):
        for f in files:
            if f.endswith(".md"):
                archived_files.append(os.path.join(root, f))

print(f"Arquivos no _arquivados_leggicomunali: {len(archived_files)}")

# Vamos checar o manifesto original da pasta Downloads
csv_path = r"c:\Users\Luiz\Downloads\Telegram Desktop\MANIFESTO_CTM_ATUALIZADO.csv"
com_link_sem_md = 0
com_link_com_md = 0
sem_link = 0

with open(csv_path, "r", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f, delimiter=";"):
        link = (r.get("Link CTM Oficial") or "").strip()
        md = (r.get("Arquivo Markdown") or "").strip()
        cidade = r.get("Município", "").strip()
        uf = r.get("UF", "").strip().upper()
        
        # Verifica se existe no output ou no _arquivados_leggicomunali
        cidade_slug1 = cidade.lower().strip().replace(" ", "_")
        
        has_file = False
        candidates = [
            os.path.join(output_dir, uf, f"{cidade_slug1}_ISS_CTM_Vigente.md"),
            os.path.join(archive_dir, uf, f"{cidade_slug1}_ISS_CTM_Vigente.md"),
            os.path.join(output_dir, f"{uf.lower()}_{cidade_slug1}_ISS_CTM_Vigente.md"),
            os.path.join(archive_dir, f"{uf.lower()}_{cidade_slug1}_ISS_CTM_Vigente.md"),
        ]
        for c in candidates:
            if os.path.exists(c):
                has_file = True
                break
        
        if link:
            if has_file:
                com_link_com_md += 1
            else:
                com_link_sem_md += 1
        else:
            sem_link += 1

print(f"Municípios com link que JÁ possuem markdown: {com_link_com_md}")
print(f"Municípios com link que FALTAM extrair (sem markdown): {com_link_sem_md}")
print(f"Municípios sem link no CSV: {sem_link}")

