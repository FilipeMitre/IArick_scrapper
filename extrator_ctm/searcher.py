"""
Módulo de busca automatizada na web para localização de fontes oficiais,
leis municipais em vigor, códigos tributários e decretos regulamentadores.
"""

import urllib.parse
import urllib.request
from typing import List, Dict, Any, Optional
from bs4 import BeautifulSoup
from .config import DEFAULT_HEADERS


class WebSearcher:
    """Realiza buscas em motores de pesquisa para localizar portais de legislação municipal."""

    LITE_URL = "https://lite.duckduckgo.com/lite/"

    @classmethod
    def search(cls, query: str, max_results: int = 8) -> List[Dict[str, str]]:
        """Executa busca e retorna lista de resultados com título, url e snippet."""
        data = urllib.parse.urlencode({"q": query}).encode("utf-8")
        req = urllib.request.Request(
            cls.LITE_URL,
            data=data,
            headers={
                "User-Agent": DEFAULT_HEADERS["User-Agent"],
                "Accept-Language": "pt-BR,pt;q=0.9",
            }
        )
        results = []
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
                soup = BeautifulSoup(html, "html.parser")
                links = soup.find_all("a", class_="result-link")
                snippets = soup.find_all("td", class_="result-snippet")

                for idx, a in enumerate(links[:max_results]):
                    title = a.get_text().strip()
                    href = a.get("href", "").strip()
                    snippet = ""
                    if idx < len(snippets):
                        snippet = snippets[idx].get_text().strip()

                    # Limpar links de redirecionamento interno do duckduckgo se houver
                    if "duckduckgo.com/l/?uddg=" in href:
                        raw_url = href.split("uddg=")[1].split("&")[0]
                        href = urllib.parse.unquote(raw_url)

                    results.append({
                        "title": title,
                        "url": href,
                        "snippet": snippet
                    })
        except Exception:
            pass

        return results

    @classmethod
    def find_municipal_sources(cls, cidade: str, uf: str) -> List[Dict[str, str]]:
        """Busca fontes oficiais e repositórios para o município."""
        queries = [
            f"{cidade} {uf} codigo tributario municipal iss em vigor",
            f"{cidade} {uf} lei complementar issqn em vigor",
        ]
        return cls._run_queries(queries, max_results=6)

    @classmethod
    def find_state_sources(
        cls,
        uf: str,
        estado_nome: str,
        tributo: Optional[str] = None
    ) -> List[Dict[str, str]]:
        """Busca fontes oficiais e repositórios para legislação tributária estadual."""
        if tributo:
            queries = [
                f"{estado_nome} {uf} lei {tributo} texto compilado em vigor",
                f"sefaz {uf} {tributo} legislacao em vigor",
                f"leisestaduais {uf} {tributo}",
            ]
        else:
            queries = [
                f"codigo tributario estadual {estado_nome} {uf} em vigor",
                f"{estado_nome} {uf} lei icms ipva itcmd texto compilado em vigor",
                f"sefaz {uf} legislacao tributaria em vigor",
            ]
        return cls._run_queries(queries, max_results=6)

    @classmethod
    def find_federal_sources(cls, termo: str) -> List[Dict[str, str]]:
        """Busca normas tributárias federais em vigor em portais oficiais (Planalto, RFB, Congresso)."""
        queries = [
            f"site:planalto.gov.br {termo} texto compilado",
            f"{termo} legislacao tributaria federal planalto em vigor",
        ]
        return cls._run_queries(queries, max_results=6)

    @classmethod
    def _run_queries(cls, queries: List[str], max_results: int = 6) -> List[Dict[str, str]]:
        """Executa múltiplas queries deduplicando URLs."""
        all_results: List[Dict[str, str]] = []
        seen_urls = set()

        for q in queries:
            res = cls.search(q, max_results=max_results)
            for r in res:
                u = r["url"]
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    all_results.append(r)

        return all_results
