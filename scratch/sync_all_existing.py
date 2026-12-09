import os
import sys
import re
import csv
from datetime import datetime

sys.path.insert(0, ".")
from extrator_ctm.config import slugify_city

output_dir = "output"
csv_path = "output/MANIFESTO_CTM_ATUALIZADO.csv"

def is_valid_extracted_md(filepath: str) -> bool:
    if not filepath or not os.path.exists(filepath) or os.path.getsize(filepath) < 100:
        return False
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        if "leggicomunali.it" in content:
            return False
        t_match = re.search(r'## 🏛️ Norma 1:\s*(.*?)\n', content)
        if t_match:
            t = t_match.group(1).strip()
            if re.match(r'^(?:top of page|\d{1,4}\b|LEI ORGÂNICA)', t, re.I):
                return False
        if "RATIFICAÇÃO" in content and "DISPENSA DE LICITAÇÃO" in content and "CÓDIGO TRIBUTÁRIO" not in content.upper():
            return False
        arts = re.findall(r'\*\*Art(?:igo|\.)\s*([^\*:]+)', content)
        if len(arts) == 0:
            return False
        return True
    except Exception:
        return False

def get_md_info(filepath: str):
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    t_match = re.search(r'## 🏛️ Norma \d+:\s*(.*?)\n', content)
    title = t_match.group(1).strip() if t_match else ""
    arts = re.findall(r'\*\*Art(?:igo|\.)\s*([^\*:]+)', content)
    d_match = re.search(r'- \*\*Data da Consulta:\*\*\s*(.*?)\n', content)
    data_str = d_match.group(1).strip() if d_match else ""
    return title, len(arts), data_str

def get_existing_markdown_path(output_dir: str, uf: str, cidade: str):
    cidade_slug1 = cidade.lower().strip().replace(" ", "_")
    cidade_slug2 = slugify_city(cidade).replace("-", "_")
    candidates = [
        os.path.join(output_dir, uf, f"{cidade_slug1}_ISS_CTM_Vigente.md"),
        os.path.join(output_dir, uf, f"{cidade_slug2}_ISS_CTM_Vigente.md"),
        os.path.join(output_dir, f"{uf.lower()}_{cidade_slug1}_ISS_CTM_Vigente.md"),
        os.path.join(output_dir, f"{uf.lower()}_{cidade_slug2}_ISS_CTM_Vigente.md"),
    ]
    for p in candidates:
        if is_valid_extracted_md(p):
            return os.path.abspath(p)
    return None

with open(csv_path, "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f, delimiter=";")
    fieldnames = list(reader.fieldnames)
    rows = list(reader)

synced = 0
purged_leggicomunali = 0

for r in rows:
    uf = r.get("UF", "").strip().upper()
    cidade = r.get("Município", "").strip()
    md_file = (r.get("Arquivo Markdown") or "").strip()

    # Se o arquivo gravado apontar para um arquivo com leggicomunali, limpa
    if md_file and os.path.exists(md_file):
        try:
            with open(md_file, "r", encoding="utf-8", errors="ignore") as fp:
                if "leggicomunali.it" in fp.read():
                    r["Arquivo Markdown"] = ""
                    r["Artigos ISS Vigentes"] = "0"
                    r["Status"] = "pendente"
                    purged_leggicomunali += 1
                    md_file = ""
        except Exception:
            pass

    valid_path = None
    if is_valid_extracted_md(md_file):
        valid_path = md_file
    else:
        valid_path = get_existing_markdown_path(output_dir, uf, cidade)

    if valid_path:
        title, arts_count, data_str = get_md_info(valid_path)
        r["Arquivo Markdown"] = valid_path
        r["Artigos ISS Vigentes"] = str(arts_count)
        r["Total Normas"] = "1"
        r["Status"] = "sucesso"
        if data_str:
            r["Data Extração"] = data_str
        if title and not r.get("Norma CTM Vigente"):
            r["Norma CTM Vigente"] = title[:60]
        synced += 1

print(f"Total de registros: {len(rows)}")
print(f"Limpos por conter leggicomunali.it: {purged_leggicomunali}")
print(f"Validados e sincronizados com markdown oficial: {synced}")

with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
    writer.writeheader()
    writer.writerows(rows)

print("Manifesto output/MANIFESTO_CTM_ATUALIZADO.csv atualizado!")
