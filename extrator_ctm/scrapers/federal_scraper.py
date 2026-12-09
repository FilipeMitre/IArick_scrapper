"""
Scraper especializado na esfera FEDERAL: Código Tributário Nacional (CTN),
Constituição Federal (Sistema Tributário Nacional), Leis Complementares (LC 116, LC 87, LC 123, LC 214),
PIS/COFINS, RIR, RIPI, CSLL, IOF e demais normas tributárias federais em vigor.
"""

import re
from typing import Dict, List, Optional, Tuple, Any

from ..config import FEDERAL_LAWS_CATALOG, normalize_text
from ..parsers.law_parser import LawParser, NormaMunicipal
from ..searcher import WebSearcher
from .base_scraper import BaseScraper
from .official_scraper import OfficialPortalScraper


class FederalScraper(BaseScraper):
    """Obtém normas tributárias federais compiladas em vigor (Planalto e portais oficiais)."""

    BLOCKED_HOSTS = ("google.com", "bing.com", "facebook.com", "youtube.com", "instagram.com", "twitter.com")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.official_scraper = OfficialPortalScraper(timeout=self.timeout)

    @classmethod
    def match_catalog_entries(cls, query: Optional[str] = None) -> List[Dict[str, Any]]:
        """Encontra entradas no catálogo federal por código exato, título ou palavra-chave."""
        if not query:
            return list(FEDERAL_LAWS_CATALOG)

        q_norm = normalize_text(query)
        exact = [
            entry for entry in FEDERAL_LAWS_CATALOG
            if normalize_text(entry["codigo"]) == q_norm
        ]
        if exact:
            return exact

        matches: List[Dict[str, Any]] = []
        for entry in FEDERAL_LAWS_CATALOG:
            haystack = " ".join([
                entry["codigo"],
                entry["titulo"],
                entry["tributo_principal"],
                entry["categoria"],
                " ".join(entry.get("keywords", [])),
            ])
            if q_norm in normalize_text(haystack):
                matches.append(entry)
        return matches

    @staticmethod
    def _extract_cf88_tax_section(norma: NormaMunicipal) -> NormaMunicipal:
        """Restringe a Constituição Federal aos dispositivos do Sistema Tributário Nacional (Arts. 145 a 162)."""
        filtered_disp = []
        for disp in norma.dispositivos:
            m_num = re.search(r'Art(?:igo|\.)?\s*(\d+)', disp.numero, re.IGNORECASE)
            if m_num:
                art_num = int(m_num.group(1))
                if 145 <= art_num <= 162:
                    filtered_disp.append(disp)
        if filtered_disp:
            norma.dispositivos = filtered_disp
            norma.titulo = "Constituição Federal de 1988 - Sistema Tributário Nacional (Arts. 145 a 162)"
        return norma

    def fetch_catalog_entry(self, entry: Dict[str, Any]) -> Optional[NormaMunicipal]:
        """Baixa e estrutura uma norma do catálogo oficial federal."""
        for url in entry["urls"]:
            html = self.fetch_url(url)
            if not html:
                continue
            texto_limpo = LawParser.clean_html(html)
            if len(texto_limpo) < 150:
                continue
            norma = LawParser.parse_law_text(
                texto_limpo,
                municipio=entry["codigo"],
                uf="BR",
                url_origem=url,
                esfera="federal",
            )
            if norma and norma.dispositivos:
                if entry["codigo"] == "CF88_TRIBUTARIO":
                    norma = self._extract_cf88_tax_section(norma)
                if not norma.titulo or len(norma.titulo) < 5 or norma.titulo.lower().startswith("presid"):
                    norma.titulo = entry["titulo"]
                return norma
        return None

    def fetch_normas_federais(
        self,
        termo: Optional[str] = None,
        codigo: Optional[str] = None,
    ) -> Tuple[List[NormaMunicipal], List[Dict[str, str]]]:
        """
        Extrai uma ou mais normas tributárias federais.
        - Se `codigo` ou `termo` corresponder ao catálogo, baixa diretamente do Planalto.
        - Se não houver correspondência no catálogo (ou falhar), realiza busca web oficial.
        """
        lookup = codigo or termo
        entries = self.match_catalog_entries(lookup) if lookup else list(FEDERAL_LAWS_CATALOG[:1])
        normas: List[NormaMunicipal] = []
        search_results: List[Dict[str, str]] = []

        for entry in entries[:3]:
            norma = self.fetch_catalog_entry(entry)
            if norma and norma.dispositivos:
                normas.append(norma)

        if not normas and lookup:
            search_results = WebSearcher.find_federal_sources(lookup)
            ordered = sorted(
                search_results,
                key=lambda r: (
                    0 if "planalto.gov.br" in r["url"]
                    else (1 if any(d in r["url"] for d in [".gov.br", ".leg.br"]) else 2)
                ),
            )
            for res in ordered[:4]:
                url = res["url"]
                if any(bad in url for bad in self.BLOCKED_HOSTS):
                    continue
                norma = self.official_scraper.scrape_url(
                    url, cidade=lookup, uf="BR", esfera="federal"
                )
                if norma and norma.dispositivos:
                    normas.append(norma)
                    break

        return normas, search_results
