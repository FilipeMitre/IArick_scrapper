import os
import sys
sys.path.insert(0, ".")

from extrator_ctm.scrapers.csv_portal_scraper import CSVPortalScraper
from extrator_ctm.parsers.iss_filter import ISSFilter
from extrator_ctm.exporters.markdown_exporter import MarkdownExporter

test_cases = [
    ("Brasiléia", "AC", "https://www.brasileia.ac.gov.br", "Lei Municipal nº 00969/2015", "Normas identificadas: Lei Municipal nº 00975/2015, Lei Municipal nº 00969/2015"),
    ("Feijó", "AC", "https://www.feijo.ac.gov.br", "Lei Nº 1239", "Normas identificadas: Lei Nº 1239"),
    ("Manoel Urbano", "AC", "https://www.manoelurbano.ac.gov.br", "Lei Municipal nº 1.508/2003", "Normas identificadas: Lei Municipal nº 1.508/2003"),
    ("Mâncio Lima", "AC", "https://www.manciolima.ac.leg.br", "Lei Municipal nº 260/2009", "Normas identificadas: Lei Municipal nº 260/2009"),
    ("Plácido de Castro", "AC", "https://www.placidodecastro.ac.leg.br", "Lei nº 295/2005", "Normas identificadas: Lei nº 295/2005"),
    ("Marechal Thaumaturgo", "AC", "https://www.marechalthaumaturgo.ac.gov.br", "Lei Complementar nº 002/2018", "Normas identificadas: Lei Complementar nº 002/2018"),
]

scraper = CSVPortalScraper(timeout=12)

for cid, uf, link, norma_info, obs in test_cases:
    print(f"\n--- Testando {cid}/{uf} ({link}) ---")
    try:
        norma = scraper.scrape_municipality(cid, uf, link, norma_info, obs)
        if norma and norma.dispositivos:
            disp_iss, _ = ISSFilter.filter_norma_for_iss(norma)
            print(f"[SUCESSO] {cid}: {norma.titulo} | {len(norma.dispositivos)} arts total | {len(disp_iss)} arts ISS")
            if len(disp_iss) > 0:
                p = MarkdownExporter.save_markdown_file([norma], cid, uf, "output", somente_iss=True, subfolder_uf=True)
                print(f"Salvo em: {p}")
        else:
            print(f"[FALHA] {cid}: norma não encontrada ou sem dispositivos")
    except Exception as e:
        print(f"[ERRO] {cid}: {e}")

