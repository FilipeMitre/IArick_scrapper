"""
Extrator de textos a partir de documentos PDF normativos (Leis e Decretos municipais).
"""

import io
from typing import Optional
from .base_scraper import BaseScraper


class PDFScraper(BaseScraper):
    """Extrai texto integral de normas publicadas em formato PDF."""

    def extract_text_from_bytes(self, pdf_bytes: bytes) -> str:
        """Extrai texto de bytes de um arquivo PDF com suporte dual (PyMuPDF prioritário + pypdf fallback)."""
        # 1. Tentar com PyMuPDF (fitz) para máxima fidelidade e velocidade
        try:
            import pymupdf
            doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
            pages_text = []
            for page in doc:
                txt = page.get_text()
                if txt:
                    pages_text.append(txt)
            if pages_text:
                full_text = "\n".join(pages_text)
                if len(full_text.strip()) > 30:
                    return full_text
        except Exception:
            pass

        # 2. Fallback para pypdf
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(pdf_bytes))
            pages_text = []
            for page in reader.pages:
                txt = page.extract_text()
                if txt:
                    pages_text.append(txt)
            return "\n".join(pages_text)
        except Exception:
            return ""

    def extract_text_from_url(self, url: str) -> Optional[str]:
        """Baixa e extrai texto de uma URL apontando para PDF."""
        pdf_bytes = self.fetch_bytes(url)
        if not pdf_bytes:
            return None
        return self.extract_text_from_bytes(pdf_bytes)

    def extract_text_from_file(self, filepath: str) -> str:
        """Extrai texto de um arquivo PDF local."""
        try:
            with open(filepath, "rb") as f:
                return self.extract_text_from_bytes(f.read())
        except Exception:
            return ""
