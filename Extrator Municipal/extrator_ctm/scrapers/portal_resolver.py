"""
Resolvedor e raspador de portais oficiais municipais (.gov.br e .leg.br)
via catálogo de domínios públicos e mapeamento institucional de prefeituras e câmaras.
"""

import requests
import urllib3
import re
from typing import List, Dict, Optional, Tuple
from bs4 import BeautifulSoup

from .base_scraper import BaseScraper
from .pdf_scraper import PDFScraper
from ..parsers.law_parser import LawParser, NormaMunicipal
from ..config import slugify_city, normalize_text

urllib3.disable_warnings()


class MunicipalPortalResolver(BaseScraper):
    """Localiza o portal oficial (.gov.br / .leg.br) do município e busca leis tributárias."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pdf_scraper = PDFScraper()
        self._domain_cache: Dict[str, List[str]] = {}

    def fetch_wikipedia_domains_batch(self, city_names: List[str]) -> Dict[str, List[str]]:
        """Consulta a API da Wikipédia em lote (até 50 cidades por requisição) para obter os sites oficiais."""
        domains_map = {c: [] for c in city_names}
        chunk_size = 40

        for i in range(0, len(city_names), chunk_size):
            chunk = city_names[i:i + chunk_size]
            titles_param = "|".join(chunk)
            url = "https://pt.wikipedia.org/w/api.php"
            params = {
                "action": "query",
                "prop": "extlinks",
                "titles": titles_param,
                "format": "json",
                "ellimit": "500"
            }
            try:
                r = requests.get(url, params=params, headers={"User-Agent": "ExtratorMunicipalTributario/1.0"}, timeout=12)
                if r.status_code == 200:
                    data = r.json()
                    pages = data.get("query", {}).get("pages", {})
                    for pid, page in pages.items():
                        title = page.get("title", "")
                        extlinks = [l["*"] for l in page.get("extlinks", [])]
                        gov_links = []
                        for l in extlinks:
                            if any(k in l for k in [".gov.br", ".leg.br"]) and not any(skip in l for skip in ["tse.gov.br", "ibge.gov.br", "inep.gov.br", "ipea.gov.br", "anatel.gov.br", "funai.gov.br"]):
                                gov_links.append(l.rstrip("/"))
                        
                        # Mapear de volta para o nome da cidade original
                        for original_city in chunk:
                            if normalize_text(original_city) in normalize_text(title) or normalize_text(title) in normalize_text(original_city):
                                domains_map[original_city].extend(gov_links)
            except Exception:
                pass

        return domains_map

    def generate_candidate_domains(self, cidade: str, uf: str) -> List[str]:
        """Gera domínios governamentais padrão prováveis para o município."""
        slug = slugify_city(cidade).replace("-", "")
        slug_hyphen = slugify_city(cidade)
        uf_lower = uf.lower().strip()

        candidates = [
            f"https://www.{slug_hyphen}.{uf_lower}.gov.br",
            f"https://{slug_hyphen}.{uf_lower}.gov.br",
            f"https://www.{slug}.{uf_lower}.gov.br",
            f"https://{slug}.{uf_lower}.gov.br",
            f"https://camara{slug}.{uf_lower}.leg.br",
            f"https://www.camara{slug}.{uf_lower}.leg.br",
            f"https://sapl.{slug_hyphen}.{uf_lower}.leg.br",
            f"https://sapl.camara{slug}.{uf_lower}.leg.br",
        ]
        return candidates

    def find_legislation_on_portal(self, base_url: str, cidade: str, uf: str) -> Optional[NormaMunicipal]:
        """Percorre as rotas de legislação e transparência do portal municipal."""
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        }

        # 1. Tentar rotas diretas de legislação
        rotas_tributarias = [
            f"{base_url}/codigo-tributario",
            f"{base_url}/legislacao",
            f"{base_url}/leis",
            f"{base_url}/tributario",
            f"{base_url}/norma/pesquisar?ementa=tributario",
            f"{base_url}/norma/pesquisar?ementa=servicos",
            f"{base_url}/?s=codigo+tributario",
            f"{base_url}/?s=issqn",
        ]

        for rota in rotas_tributarias:
            try:
                r = requests.get(rota, headers=headers, verify=False, timeout=6)
                if r.status_code == 200:
                    text_resp = r.text
                    # Se for PDF
                    if r.content.startswith(b"%PDF-"):
                        txt_pdf = self.pdf_scraper.extract_text_from_bytes(r.content)
                        if "art" in txt_pdf.lower() and len(txt_pdf) > 200:
                            return LawParser.parse_law_text(txt_pdf, municipio=cidade, uf=uf, url_origem=rota)

                    # Se for HTML com artigos de lei
                    if "art." in text_resp.lower() and ("tribut" in text_resp.lower() or "iss" in text_resp.lower()):
                        clean_text = LawParser.clean_html(text_resp)
                        if len(clean_text) > 300:
                            return LawParser.parse_law_text(clean_text, municipio=cidade, uf=uf, url_origem=rota)

                    # Se for página de busca com links para leis
                    soup = BeautifulSoup(text_resp, "html.parser")
                    for a in soup.find_all("a"):
                        txt_link = a.get_text().strip().lower()
                        href = a.get("href", "")
                        if not href:
                            continue
                        if not href.startswith("http"):
                            href = base_url.rstrip("/") + "/" + href.lstrip("/")

                        if ("codigo tributario" in txt_link or "issqn" in txt_link or "lei complementar" in txt_link) and len(txt_link) > 5:
                            # Baixar o link do documento
                            sub_r = requests.get(href, headers=headers, verify=False, timeout=8)
                            if sub_r.status_code == 200:
                                if sub_r.content.startswith(b"%PDF-"):
                                    txt_pdf = self.pdf_scraper.extract_text_from_bytes(sub_r.content)
                                    if "art" in txt_pdf.lower():
                                        return LawParser.parse_law_text(txt_pdf, municipio=cidade, uf=uf, url_origem=href)
                                else:
                                    clean_sub = LawParser.clean_html(sub_r.text)
                                    if "art." in clean_sub.lower() and len(clean_sub) > 300:
                                        return LawParser.parse_law_text(clean_sub, municipio=cidade, uf=uf, url_origem=href)
            except Exception:
                continue

        return None
