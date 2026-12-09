import csv

with open('output/MANIFESTO_CTM_ATUALIZADO.csv', 'r', encoding='utf-8-sig') as f:
    for r in csv.DictReader(f, delimiter=';'):
        if r.get('UF') == 'AC':
            arq = r['Arquivo Markdown'][-35:] if r['Arquivo Markdown'] else '---'
            print(f"{r['Município']:22} | Status: {r['Status']:8} | Arts: {r['Artigos ISS Vigentes']:3} | Arquivo: {arq}")

