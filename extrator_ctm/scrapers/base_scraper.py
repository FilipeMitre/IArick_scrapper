"""
Classe base para requisições web com tratamento de encoding, headers e timeouts.
"""

import requests
import urllib3
import re
from typing import Optional, Dict
from ..config import DEFAULT_HEADERS

urllib3.disable_warnings()


class BaseScraper:
    """Sessão HTTP com suporte a auto-detecção de charset e reusabilidade de conexões."""

    def __init__(self, headers: Optional[Dict[str, str]] = None, timeout: int = 15):
        self.session = requests.Session()
        self.session.headers.update(headers or DEFAULT_HEADERS)
        self.session.verify = False
        self.timeout = timeout

    @staticmethod
    def normalize_url(url: str) -> str:
        url = url.strip()
        drive_match = re.search(r'drive\.google\.com/(?:file/d/|open\?id=)([a-zA-Z0-9_\-]+)', url)
        if drive_match:
            file_id = drive_match.group(1)
            return f"https://drive.google.com/uc?id={file_id}&export=download"
        return url

    def fetch_url(self, url: str) -> Optional[str]:
        """Baixa o conteúdo textual da URL informada com detecção segura de charset."""
        try:
            url = self.normalize_url(url)
            resp = self.session.get(url, timeout=self.timeout)
            if resp.status_code == 200:
                raw_head = resp.content[:2048].decode("ascii", errors="ignore").lower()
                if "windows-1252" in raw_head or "charset=iso-8859-1" in raw_head:
                    resp.encoding = "cp1252"
                elif "utf-8" in raw_head:
                    resp.encoding = "utf-8"
                elif resp.encoding and resp.encoding.lower() == 'iso-8859-1':
                    resp.encoding = resp.apparent_encoding or 'utf-8'
                return resp.text
            return None
        except Exception:
            return None

    def fetch_bytes(self, url: str) -> Optional[bytes]:
        """Baixa conteúdo binário (ex: PDFs)."""
        try:
            url = self.normalize_url(url)
            resp = self.session.get(url, timeout=self.timeout)
            if resp.status_code == 200:
                return resp.content
            return None
        except Exception:
            return None

