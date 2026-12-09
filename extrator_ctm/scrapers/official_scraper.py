"""
Scraper genérico para portais oficiais de prefeituras, câmaras municipais e repositórios jurídicos.
Suporta tanto páginas HTML quanto arquivos PDF.
"""

from typing import Optional
from bs4 import BeautifulSoup
from .base_scraper import BaseScraper
from .pdf_scraper import PDFScraper
from ..parsers.law_parser import LawParser, NormaMunicipal


class OfficialPortalScraper(BaseScraper):
    """Extrai normas de qualquer URL informada (portal da prefeitura, câmara ou legisweb)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pdf_scraper = PDFScraper()

    def scrape_url(
        self,
        url: str,
        cidade: str = "",
        uf: str = "",
        esfera: str = "municipal"
    ) -> Optional[NormaMunicipal]:
        """Processa a URL fornecida e retorna a norma estruturada em vigor."""
        # Verifica se é PDF
        if url.lower().endswith(".pdf") or "download" in url.lower():
            text = self.pdf_scraper.extract_text_from_url(url)
            if text and len(text) > 100:
                norma = LawParser.parse_law_text(
                    text, municipio=cidade, uf=uf, url_origem=url, esfera=esfera
                )
                norma.situacao = "EM VIGOR (Documento PDF Oficial)"
                return norma

        # Caso contrário, tenta como HTML
        html = self.fetch_url(url)
        if not html:
            return None

        # Se o conteúdo retornado na verdade começar com assinatura de PDF (%PDF-)
        if html.startswith("%PDF-") or html.lstrip().startswith("%PDF-"):
            pdf_bytes = self.fetch_bytes(url)
            if pdf_bytes:
                text = self.pdf_scraper.extract_text_from_bytes(pdf_bytes)
                if text:
                    norma = LawParser.parse_law_text(
                        text, municipio=cidade, uf=uf, url_origem=url, esfera=esfera
                    )
                    norma.situacao = "EM VIGOR (Documento PDF Oficial)"
                    return norma

        # Processamento HTML padrão
        text_clean = LawParser.clean_html(html)
        if len(text_clean) < 100:
            return None

        norma = LawParser.parse_law_text(
            text_clean, municipio=cidade, uf=uf, url_origem=url, esfera=esfera
        )
        return norma
