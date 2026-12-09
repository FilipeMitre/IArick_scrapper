"""
Scraper especializado na rota consolidada de Códigos Tributários e Leis de ISSQN
compiladas e em vigor (repositório municipal).
"""

from typing import List, Optional
from ..config import slugify_city, normalize_text
from ..parsers.law_parser import LawParser, NormaMunicipal
from .base_scraper import BaseScraper
import re


class MirrorScraper(BaseScraper):
    """Obtém normas municipais consolidadas em vigor."""

    BASE_URL = "https://leggicomunali.it"

    def get_slug_candidates(self, cidade: str, uf: str) -> List[str]:
        """Gera múltiplas variações de slug para abranger grafias divergentes nos portais."""
        norm = normalize_text(cidade)
        uf_str = uf.lower().strip()
        candidates = []

        # 1. Padrão estrito
        s1 = re.sub(r'[^a-z0-9]+', '-', norm).strip('-')
        candidates.append(f"{s1}-{uf_str}")

        # 2. Variações de apóstrofo e contrações (ex: d'oeste -> do-oeste / da-oeste / doeste)
        if "d'" in norm or "d " in norm:
            for prep in ["do", "da", "de"]:
                s2 = norm.replace("d'", f"{prep}-").replace("d ", f"{prep}-")
                s2 = re.sub(r'[^a-z0-9]+', '-', s2).strip('-')
                candidates.append(f"{s2}-{uf_str}")
            s3 = norm.replace("d'", "d").replace("d ", "d")
            s3 = re.sub(r'[^a-z0-9]+', '-', s3).strip('-')
            candidates.append(f"{s3}-{uf_str}")

        # 3. Omissão de preposições
        words = [w for w in re.split(r'[^a-z0-9]+', norm) if w]
        words_no_stop = [w for w in words if w not in ['de', 'da', 'do', 'das', 'dos', 'd']]
        if len(words_no_stop) != len(words):
            candidates.append(f"{'-'.join(words_no_stop)}-{uf_str}")

        # Deduplicação preservando a ordem
        seen = set()
        res = []
        for c in candidates:
            if c not in seen:
                seen.add(c)
                res.append(c)
        return res

    def fetch_normas_municipio(self, cidade: str, uf: str) -> List[NormaMunicipal]:
        """
        Tenta extrair tanto o Código Tributário Municipal (CTM) consolidado
        quanto a Lei específica de ISSQN do município, testando variações de rotas.
        """
        slug_list = self.get_slug_candidates(cidade, uf)
        normas: List[NormaMunicipal] = []

        # 1. Rota do Código Tributário Municipal
        for slug in slug_list:
            for prefix in ["codigo-tributario", "sistema-tributario", "tributos-municipais"]:
                url_ctm = f"{self.BASE_URL}/{prefix}-{slug}"
                html_ctm = self.fetch_url(url_ctm)

                if html_ctm and "Art. 1" in html_ctm:
                    texto_limpo = LawParser.clean_html(html_ctm)
                    norma_ctm = LawParser.parse_law_text(
                        texto_limpo,
                        municipio=cidade,
                        uf=uf,
                        url_origem=url_ctm
                    )
                    if not norma_ctm.titulo or len(norma_ctm.titulo) < 5:
                        norma_ctm.titulo = f"Código Tributário Municipal - {cidade}/{uf.upper()}"
                    normas.append(norma_ctm)
                    break
            if normas:
                break

        # 2. Rota de Lei Específica de ISSQN / ISS
        for slug in slug_list:
            url_iss = f"{self.BASE_URL}/issqn-iss-{slug}"
            html_iss = self.fetch_url(url_iss)

            if html_iss and "Art. 1" in html_iss:
                texto_limpo_iss = LawParser.clean_html(html_iss)
                norma_iss = LawParser.parse_law_text(
                    texto_limpo_iss,
                    municipio=cidade,
                    uf=uf,
                    url_origem=url_iss
                )
                if not norma_iss.titulo or len(norma_iss.titulo) < 5:
                    norma_iss.titulo = f"Legislação Específica de ISSQN - {cidade}/{uf.upper()}"

                # Evita duplicidade se for exatamente a mesma norma
                if not normas or norma_iss.titulo != normas[0].titulo:
                    normas.append(norma_iss)
                break

        return normas
