import csv

csv_path = "output/MANIFESTO_CTM_ATUALIZADO.csv"
ufs = {}
with open(csv_path, "r", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f, delimiter=";"):
        link = (r.get("Link CTM Oficial") or "").strip()
        md = (r.get("Arquivo Markdown") or "").strip()
        uf = r.get("UF", "??")
        if link and not md:
            ufs[uf] = ufs.get(uf, 0) + 1

print("Pendentes com Link Oficial agrupados por UF:")
for uf, count in sorted(ufs.items(), key=lambda x: x[1], reverse=True):
    print(f"  {uf}: {count}")

