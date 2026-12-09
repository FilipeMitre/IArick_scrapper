import csv

with open('output/MANIFESTO_CTM_ATUALIZADO.csv', 'r', encoding='utf-8-sig') as f:
    for r in csv.DictReader(f, delimiter=';'):
        c = r.get('Município', '')
        if c in ['Cruzeiro do Sul', 'Rio Branco', 'Brasiléia', 'Feijó', 'Jordão', 'Manoel Urbano', 'Marechal Thaumaturgo', 'Mâncio Lima', 'Plácido de Castro', 'Nova Mamoré']:
            print(f"{c:22} ({r.get('UF')}): link='{r.get('Link CTM Oficial')}' | norma='{r.get('Norma CTM Vigente')}'")

