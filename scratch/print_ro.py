import csv

with open('output/MANIFESTO_CTM_ATUALIZADO.csv', 'r', encoding='utf-8-sig') as f:
    for r in csv.DictReader(f, delimiter=';'):
        if r.get('UF') == 'RO' and (r.get('Link CTM Oficial') or '').strip():
            print(f"{r['Município']:25} | {r['Link CTM Oficial']}")

