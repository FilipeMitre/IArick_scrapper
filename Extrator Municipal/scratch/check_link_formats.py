import csv
import re

csv_path = r"output/MANIFESTO_CTM_ATUALIZADO.csv"
malformed = 0
valid_http = 0
with open(csv_path, "r", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f, delimiter=";"):
        link = (r.get("Link CTM Oficial") or "").strip()
        if link:
            if link.startswith("http://") or link.startswith("https://"):
                valid_http += 1
            else:
                malformed += 1
                if malformed <= 10:
                    print(f"Malformed link: {r.get('Município')}-{r.get('UF')}: '{link}'")

print(f"Valid http(s): {valid_http}, Malformed: {malformed}")

