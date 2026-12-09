import csv
import os
import re

csv_path = r"c:\Users\Luiz\Downloads\Telegram Desktop\MANIFESTO_CTM_ATUALIZADO.csv"
total_com_link = 0
com_link_concluidos = 0
com_link_pendentes = 0

with open(csv_path, "r", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f, delimiter=";"):
        link = (r.get("Link CTM Oficial") or "").strip()
        md = (r.get("Arquivo Markdown") or "").strip()
        arts = int(r.get("Artigos ISS Vigentes") or 0)
        if link:
            total_com_link += 1
            if md and os.path.exists(md) and arts > 0:
                com_link_concluidos += 1
            else:
                com_link_pendentes += 1

print(f"Total com Link Oficial no CSV: {total_com_link}")
print(f"Já extraídos com sucesso oficial e artigos > 0: {com_link_concluidos}")
print(f"Pendentes para extrair a partir dos links: {com_link_pendentes}")

