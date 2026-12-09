import csv
from urllib.parse import urlparse
from collections import Counter

csv_path = r"output/MANIFESTO_CTM_ATUALIZADO.csv"
links = []
domains = Counter()

with open(csv_path, "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f, delimiter=";")
    for r in reader:
        link = (r.get("Link CTM Oficial") or "").strip()
        if link:
            links.append(link)
            domain = urlparse(link).netloc.lower()
            domains[domain] += 1

print(f"Total de links: {len(links)}")
print(f"Total de domínios distintos: {len(domains)}")
print("\nTop 20 domínios:")
for d, c in domains.most_common(20):
    print(f"  {d:40}: {c}")

