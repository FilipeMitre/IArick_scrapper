"""
Extrator Municipal de Legislação Tributária (CTM e ISS/ISSQN em Vigor)
"""

from .config import ISS_VARIANTS, ISS_PATTERN
from .parsers.law_parser import LawParser, NormaMunicipal, DispositivoLegal
from .parsers.iss_filter import ISSFilter
from .scrapers.mirror_scraper import MirrorScraper
from .scrapers.official_scraper import OfficialPortalScraper
from .scrapers.pdf_scraper import PDFScraper
from .searcher import WebSearcher
from .exporters.markdown_exporter import MarkdownExporter

__all__ = [
    "ISS_VARIANTS",
    "ISS_PATTERN",
    "LawParser",
    "NormaMunicipal",
    "DispositivoLegal",
    "ISSFilter",
    "MirrorScraper",
    "OfficialPortalScraper",
    "PDFScraper",
    "WebSearcher",
    "MarkdownExporter",
]
