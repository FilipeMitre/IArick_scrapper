"""
Scraper especializado na esfera ESTADUAL: Código Tributário Estadual (CTE),
Leis de ICMS, IPVA, ITCMD e regulamentos estaduais em vigor (SEFAZ, Assembleias e repositórios).
"""

from typing import List, Optional
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

from ..config import ESTADOS_BRASIL, normalize_text, slugify_city
from ..parsers.law_parser import LawParser, NormaMunicipal
from ..searcher import WebSearcher
from .base_scraper import BaseScraper
from .official_scraper import OfficialPortalScraper
from .pdf_scraper import PDFScraper


class StateScraper(BaseScraper):
    """Obtém normas tributárias estaduais consolidadas em vigor para qualquer UF."""

    LEIS_ESTADUAIS_BASE = "https://leisestaduais.com.br"
    BLOCKED_HOSTS = ("google.com", "bing.com", "facebook.com", "youtube.com", "instagram.com", "twitter.com")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pdf_scraper = PDFScraper(timeout=self.timeout)
        self.official_scraper = OfficialPortalScraper(timeout=self.timeout)

    def _scrape_mirror_estadual(
        self,
        uf: str,
        estado_nome: str,
        tributo: Optional[str] = None
    ) -> List[NormaMunicipal]:
        """Consulta rotas estruturadas no repositório estadual (leisestaduais.com.br)."""
        uf_lower = uf.lower().strip()
        uf_upper = uf.upper().strip()
        estado_slug = slugify_city(estado_nome)
        normas: List[NormaMunicipal] = []

        termos_busca = [tributo] if tributo else ["codigo tributario", "icms", "ipva", "itcmd"]
        candidate_urls: List[str] = []

        for t in termos_busca:
            t_slug = slugify_city(t)
            candidate_urls.extend([
                f"{self.LEIS_ESTADUAIS_BASE}/{uf_lower}/{t_slug}-{estado_slug}",
                f"{self.LEIS_ESTADUAIS_BASE}/{uf_lower}/pesquisa?q={t.replace(' ', '+')}",
            ])

        seen_titles = set()
        for url in candidate_urls[:6]:
            html = self.fetch_url(url)
            if not html:
                continue

            if "Art. 1" in html or "Artigo 1" in html:
                texto = LawParser.clean_html(html)
                norma = LawParser.parse_law_text(
                    texto, municipio=estado_nome, uf=uf_upper, url_origem=url, esfera="estadual"
                )
                if norma.dispositivos and norma.titulo.lower() not in seen_titles:
                    seen_titles.add(norma.titulo.lower())
                    normas.append(norma)
                    if len(normas) >= 3:
                        break
            else:
                # Página de busca: inspeciona primeiros links de leis
                soup = BeautifulSoup(html, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = a["href"].strip()
                    txt = normalize_text(a.get_text())
                    if any(k in txt for k in ["codigo tributario", "icms", "ipva", "itcmd", "tribut"]):
                        full_url = urljoin(self.LEIS_ESTADUAIS_BASE, href)
                        sub = self.official_scraper.scrape_url(
                            full_url, cidade=estado_nome, uf=uf_upper, esfera="estadual"
                        )
                        if sub and sub.dispositivos and sub.titulo.lower() not in seen_titles:
                            seen_titles.add(sub.titulo.lower())
                            normas.append(sub)
                            if len(normas) >= 3:
                                break
            if len(normas) >= 3:
                break

        return normas

    def _probe_official_state_portals(
        self,
        uf: str,
        estado_nome: str,
        tributo: Optional[str] = None
    ) -> List[NormaMunicipal]:
        """Sonda portais oficiais da SEFAZ e Assembleia Legislativa do Estado."""
        uf_upper = uf.upper().strip()
        info = ESTADOS_BRASIL.get(uf_upper, {})
        portais = info.get("portais", [])
        normas: List[NormaMunicipal] = []
        seen_titles = set()

        rotas_tributarias = [
            "/legislacao",
            "/codigo-tributario",
            "/tributario",
            "/icms",
            "/normas",
        ]
        if tributo:
            rotas_tributarias.insert(0, f"/{slugify_city(tributo)}")

        keywords = ["codigo tributario", "icms", "ipva", "itcmd", "tribut"]
        if tributo:
            keywords.insert(0, normalize_text(tributo))

        for portal in portais:
            # 1. Tenta API SAPL (comum em Assembleias Legislativas .leg.br)
            if ".leg.br" in portal or "al." in portal:
                sapl_query = normalize_text(tributo) if tributo else "tributario"
                api_url = f"{portal.rstrip('/')}/norma/pesquisar?format=json&ementa={sapl_query}"
                try:
                    resp = self.session.get(api_url, timeout=8)
                    if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("application/json"):
                        data = resp.json()
                        for res in data.get("results", [])[:3]:
                            doc_link = res.get("texto_integral", "")
                            if doc_link:
                                full_doc = urljoin(portal, doc_link)
                                norma = self.official_scraper.scrape_url(
                                    full_doc, cidade=estado_nome, uf=uf_upper, esfera="estadual"
                                )
                                if norma and norma.dispositivos and norma.titulo.lower() not in seen_titles:
                                    seen_titles.add(norma.titulo.lower())
                                    normas.append(norma)
                except Exception:
                    pass

            if normas:
                break

            # 2. Tenta rotas HTML/PDF diretas no portal oficial
            for rota in rotas_tributarias:
                target_url = portal.rstrip("/") + rota
                html = self.fetch_url(target_url)
                if not html:
                    continue

                if ("art." in html.lower() or "artigo " in html.lower()) and any(k in html.lower() for k in ["icms", "tribut", "ipva", "itcmd"]):
                    clean = LawParser.clean_html(html)
                    norma = LawParser.parse_law_text(
                        clean, municipio=estado_nome, uf=uf_upper, url_origem=target_url, esfera="estadual"
                    )
                    if norma.dispositivos and norma.titulo.lower() not in seen_titles:
                        seen_titles.add(norma.titulo.lower())
                        normas.append(norma)
                        break

                soup = BeautifulSoup(html, "html.parser")
                for a in soup.find_all("a", href=True):
                    link_txt = normalize_text(a.get_text())
                    href = a["href"].strip()
                    if any(k in link_txt for k in keywords) and len(link_txt) > 4:
                        full_href = urljoin(target_url, href)
                        parsed_host = urlparse(full_href).netloc.lower()
                        if any(bad in parsed_host for bad in self.BLOCKED_HOSTS):
                            continue
                        sub = self.official_scraper.scrape_url(
                            full_href, cidade=estado_nome, uf=uf_upper, esfera="estadual"
                        )
                        if sub and sub.dispositivos and sub.titulo.lower() not in seen_titles:
                            seen_titles.add(sub.titulo.lower())
                            normas.append(sub)
                            if len(normas) >= 2:
                                break
                if normas:
                    break

            if normas:
                break

        return normas

    def fetch_normas_estado(
        self,
        uf: str,
        tributo: Optional[str] = None
    ) -> tuple[List[NormaMunicipal], List[dict]]:
        """
        Executa a busca multi-fonte (repositório estadual -> portais SEFAZ/AL -> busca web)
        e retorna (normas_encontradas, search_results_sugeridos).
        """
        uf_upper = uf.upper().strip()
        info = ESTADOS_BRASIL.get(uf_upper, {})
        estado_nome = info.get("nome", uf_upper)

        normas: List[NormaMunicipal] = []
        seen_titles = set()

        # 1. Busca em portais oficiais estaduais (SEFAZ / Assembleia)
        for n in self._probe_official_state_portals(uf_upper, estado_nome, tributo=tributo):
            tit = n.titulo.lower().strip()
            if tit not in seen_titles:
                seen_titles.add(tit)
                normas.append(n)

        # 2. Repositório consolidado estadual
        if not normas:
            for n in self._scrape_mirror_estadual(uf_upper, estado_nome, tributo=tributo):
                tit = n.titulo.lower().strip()
                if tit not in seen_titles:
                    seen_titles.add(tit)
                    normas.append(n)

        # 3. Busca web direcionada (priorizando .gov.br / .leg.br / leisestaduais)
        search_results = WebSearcher.find_state_sources(uf_upper, estado_nome, tributo=tributo)
        if not normas and search_results:
            ordered = sorted(
                search_results,
                key=lambda r: (
                    0 if any(d in r["url"] for d in [".gov.br", ".leg.br", "leisestaduais.com.br"]) else 1
                ),
            )
            for res in ordered[:4]:
                url = res["url"]
                if any(bad in url for bad in self.BLOCKED_HOSTS):
                    continue
                norma = self.official_scraper.scrape_url(
                    url, cidade=estado_nome, uf=uf_upper, esfera="estadual"
                )
                if norma and norma.dispositivos and norma.titulo.lower() not in seen_titles:
                    seen_titles.add(norma.titulo.lower())
                    normas.append(norma)
                    if len(normas) >= 2:
                        break

        return normas, search_results
