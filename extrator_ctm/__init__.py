"""
Extrator Tributário Multi-Esfera (Municipal, Estadual e Federal) de Legislação em Vigor
"""

from .config import (
    ISS_VARIANTS,
    ISS_PATTERN,
    ESTADUAL_TAX_VARIANTS,
    ESTADUAL_TAX_PATTERN,
    FEDERAL_TAX_VARIANTS,
    FEDERAL_TAX_PATTERN,
    ESTADOS_BRASIL,
    FEDERAL_LAWS_CATALOG,
)
from .parsers.law_parser import LawParser, NormaMunicipal, DispositivoLegal
from .parsers.iss_filter import ISSFilter
from .parsers.tax_filter import TaxFilter
from .scrapers.mirror_scraper import MirrorScraper
from .scrapers.official_scraper import OfficialPortalScraper
from .scrapers.pdf_scraper import PDFScraper
from .scrapers.state_scraper import StateScraper
from .scrapers.federal_scraper import FederalScraper
from .searcher import WebSearcher
from .exporters.markdown_exporter import MarkdownExporter

__all__ = [
    "ISS_VARIANTS",
    "ISS_PATTERN",
    "ESTADUAL_TAX_VARIANTS",
    "ESTADUAL_TAX_PATTERN",
    "FEDERAL_TAX_VARIANTS",
    "FEDERAL_TAX_PATTERN",
    "ESTADOS_BRASIL",
    "FEDERAL_LAWS_CATALOG",
    "LawParser",
    "NormaMunicipal",
    "DispositivoLegal",
    "ISSFilter",
    "TaxFilter",
    "MirrorScraper",
    "OfficialPortalScraper",
    "PDFScraper",
    "StateScraper",
    "FederalScraper",
    "WebSearcher",
    "MarkdownExporter",
]
