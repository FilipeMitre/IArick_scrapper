import csv

with open('output/MANIFESTO_CTM_ATUALIZADO.csv', mode='r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        if row.get('UF') == 'AC':
            print(f"{row.get('Município')}: status={row.get('Status')} iss={row.get('Artigos ISSQN CTM')} arq={row.get('Arquivo Markdown CTM')}")

