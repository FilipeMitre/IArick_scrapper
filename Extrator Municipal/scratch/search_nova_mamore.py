import sys
sys.path.insert(0, ".")
from extrator_ctm.searcher import WebSearcher

res1 = WebSearcher.search('site:novamamore.ro.gov.br tributario', max_results=5)
print("--- Busca 1 (Portal Municipal): ---")
for r in res1:
    print(r.get('title'), "->", r.get('url'))

res2 = WebSearcher.search('site:ro.gov.br "Nova Mamoré" "539" tributario', max_results=5)
print("\n--- Busca 2 (ro.gov.br): ---")
for r in res2:
    print(r.get('title'), "->", r.get('url'))

res3 = WebSearcher.search('"Nova Mamoré" "Código Tributário" site:leg.br', max_results=5)
print("\n--- Busca 3 (Câmara / leg.br): ---")
for r in res3:
    print(r.get('title'), "->", r.get('url'))
