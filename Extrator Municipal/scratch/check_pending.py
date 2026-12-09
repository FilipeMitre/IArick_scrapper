import csv

csv_path = r"output/MANIFESTO_CTM_ATUALIZADO.csv"
with open(csv_path, "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f, delimiter=";")
    rows = list(reader)

total = len(rows)
com_link = [r for r in rows if (r.get("Link CTM Oficial") or "").strip()]
com_md = [r for r in rows if (r.get("Arquivo Markdown") or "").strip()]
com_artigos = [r for r in rows if int(r.get("Artigos ISS Vigentes") or 0) > 0]

print(f"Total de municípios no manifesto: {total}")
print(f"Municípios com 'Link CTM Oficial': {len(com_link)}")
print(f"Municípios com 'Arquivo Markdown': {len(com_md)}")
print(f"Municípios com 'Artigos ISS Vigentes' > 0: {len(com_artigos)}")

# Agrupado por UF dos que tem link mas sem markdown
ufs_pendentes = {}
for r in com_link:
    if not (r.get("Arquivo Markdown") or "").strip() or int(r.get("Artigos ISS Vigentes") or 0) == 0:
        uf = r.get("UF", "??")
        ufs_pendentes[uf] = ufs_pendentes.get(uf, 0) + 1

print("\nPendentes com link agrupados por UF:")
for uf, count in sorted(ufs_pendentes.items()):
    print(f"  {uf}: {count}")

