"""
Extrator de Legislação Municipal Tributária focado nos links do MANIFESTO_CTM_ATUALIZADO.csv.
Extrai CTM e ISS/ISSQN estritamente em vigor utilizando APENAS os sites oficiais fornecidos no CSV.
NÃO utiliza fontes externas de terceiros como leggicomunali.it.
"""

import sys
import os
import re
import csv
import time
import urllib3
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import urlparse, urljoin
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from extrator_ctm.parsers.law_parser import LawParser, NormaMunicipal
from extrator_ctm.parsers.iss_filter import ISSFilter
from extrator_ctm.exporters.markdown_exporter import MarkdownExporter
from extrator_ctm.scrapers.pdf_scraper import PDFScraper
from extrator_ctm.searcher import WebSearcher
from extrator_ctm.config import slugify_city, normalize_text

urllib3.disable_warnings()


class CSVPortalScraper:
    """Scraper robusto especializado em portais e links fornecidos no manifesto CSV."""

    def __init__(self, timeout: int = 8):
        self.timeout = timeout
        self.pdf_scraper = PDFScraper(timeout=timeout)
        self.session = requests.Session()
        self.session.verify = False
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        })

    @staticmethod
    def clean_url(raw_url: str) -> str:
        """Limpa breadcrumbs, espaços e garante http/https."""
        if not raw_url:
            return ""
        u = raw_url.strip()
        for sep in [" › ", " > ", "   "]:
            if sep in u:
                u = u.split(sep)[0].strip()
        if not u.startswith("http://") and not u.startswith("https://"):
            u = "https://" + u
        return u.rstrip("/")

    @staticmethod
    def extract_numbers_from_text(text: str) -> List[str]:
        """Extrai números de leis/decretos citados nas observações ou títulos."""
        if not text:
            return []
        cleaned = text.replace(".", "")
        nums = re.findall(r'\b\d{2,6}\b', cleaned)
        return list(dict.fromkeys(nums))

    def fetch_page_content(self, url: str) -> Tuple[Optional[str], Optional[str], str]:
        """Retorna (tipo, texto, url_final) com detecção automática de PDF."""
        try:
            r = self.session.get(url, timeout=self.timeout)
            if r.status_code == 200:
                if r.content.startswith(b"%PDF-") or url.lower().endswith(".pdf"):
                    txt = self.pdf_scraper.extract_text_from_bytes(r.content)
                    return ("pdf", txt, r.url)
                return ("html", r.text, r.url)
        except Exception:
            pass
        return (None, None, url)

    def score_candidate_link(self, href: str, text: str, law_numbers: List[str]) -> int:
        """Pontua links candidatos para priorizar os mais relevantes ao CTM/ISS."""
        h_low = href.lower()
        t_low = text.lower()
        
        # Ignora redes sociais ou arquivos não relevantes
        if any(bad in h_low for bad in ["facebook.com", "instagram.com", "twitter.com", "youtube.com", "whatsapp.com", ".jpg", ".png", ".zip", ".gif", ".mp4"]):
            return -100

        score = 0

        # Penaliza documentos administrativos que não são código tributário
        for bad_term in ["regimento", "diarias", "diaria", "diária", "concurso", "edital", "licitacao", "licitac", "dispensa", "folha", "contrato"]:
            if bad_term in h_low or bad_term in t_low:
                score -= 40

        # Menção direta ao número da norma
        for num in law_numbers:
            if num in h_low or num in t_low:
                score += 50

        # Termos exatos de Código Tributário
        if any(term in h_low or term in t_low for term in ["codigo-tributario", "codigo tributario", "código tributário", "sistema tributario", "sistema-tributario", "tributos municipais"]):
            score += 60
        if any(term in h_low or term in t_low for term in ["issqn", "iss"]):
            score += 40
        if any(term in h_low or term in t_low for term in ["tributario", "tributaria", "tributo", "tributos"]):
            score += 30
        if "drive.google.com" in h_low:
            score += 15
        if h_low.endswith(".pdf"):
            score += 15
        if any(term in h_low or term in t_low for term in ["legislacao", "leis", "publicac", "norma"]):
            score += 10

        return score

    def scrape_municipality(
        self,
        cidade: str,
        uf: str,
        raw_url: str,
        norma_vigente: str = "",
        obs: str = ""
    ) -> Optional[NormaMunicipal]:
        """
        Extrai a norma tributária do município exclusivamente a partir do link oficial fornecido no CSV.
        """
        url = self.clean_url(raw_url)
        if not url:
            return None

        parsed_url = urlparse(url)
        target_domain = parsed_url.netloc.lower()
        target_domain_clean = target_domain[4:] if target_domain.startswith("www.") else target_domain
        base_origin = f"{parsed_url.scheme}://{parsed_url.netloc}"

        # Validação estrita de UF: se o domínio governamental for de outro estado, rejeita
        uf_match = re.search(r'\.([a-z]{2})\.(?:gov|leg)\.br', target_domain)
        if uf_match and uf:
            domain_uf = uf_match.group(1).upper()
            if domain_uf != uf.upper().strip():
                return None

        law_numbers = self.extract_numbers_from_text(norma_vigente + " " + obs)

        # 1. Verificação direta do link
        ctype, content, final_url = self.fetch_page_content(url)
        if ctype == "pdf" and content:
            norma = LawParser.parse_law_text(content, municipio=cidade, uf=uf, url_origem=final_url)
            if norma and norma.dispositivos:
                disp_iss, _ = ISSFilter.filter_norma_for_iss(norma)
                if disp_iss:
                    return norma

        if ctype == "html" and content:
            if "art." in content.lower() and ("tribut" in content.lower() or "iss" in content.lower()):
                clean_txt = LawParser.clean_html(content)
                norma = LawParser.parse_law_text(clean_txt, municipio=cidade, uf=uf, url_origem=final_url)
                if norma and norma.dispositivos:
                    disp_iss, _ = ISSFilter.filter_norma_for_iss(norma)
                    if disp_iss:
                        return norma

        # 2. Descoberta de links e rotas na página inicial
        candidate_links: Dict[str, Tuple[str, int]] = {}
        soup = BeautifulSoup(content, "html.parser") if content else None

        if soup:
            for a in soup.find_all("a", href=True):
                h = a["href"].strip()
                t = a.get_text().strip()
                full_h = urljoin(url, h)
                score = self.score_candidate_link(full_h, t, law_numbers)
                if score > 0:
                    candidate_links[full_h] = (t, score)

        # 3. Consulta a SAPL (Sistema de Apoio ao Processo Legislativo)
        sapl_base = None
        if "leg.br" in target_domain or "sapl" in target_domain:
            sapl_base = url
        elif soup:
            for a in soup.find_all("a", href=True):
                if "sapl" in a["href"]:
                    sapl_base = urljoin(url, a["href"])
                    break

        if sapl_base:
            sapl_parsed = urlparse(sapl_base)
            sapl_root = f"{sapl_parsed.scheme}://{sapl_parsed.netloc}"
            sapl_queries = ["tributario", "iss"] + law_numbers[:2]
            for q in sapl_queries:
                try:
                    api_url = f"{sapl_root}/norma/pesquisar?format=json&ementa={q}"
                    r_sapl = self.session.get(api_url, timeout=self.timeout)
                    if r_sapl.status_code == 200:
                        data = r_sapl.json()
                        for res in data.get("results", []):
                            doc_link = res.get("texto_integral", "")
                            if doc_link:
                                full_doc_link = urljoin(sapl_root, doc_link)
                                candidate_links[full_doc_link] = (res.get("ementa", ""), 80)
                except Exception:
                    pass

        # 4. Rotas e Buscas em CMS Municipal (Wix, WordPress, etc.)
        search_terms = []
        if law_numbers:
            search_terms.extend(law_numbers[:2])
        search_terms.extend(["codigo tributario", "tributario", "issqn"])

        for term in search_terms[:3]:
            # Wix / search query
            wix_url = f"{base_origin}/search?q={term.replace(' ', '+')}"
            try:
                r_wix = self.session.get(wix_url, timeout=self.timeout)
                if r_wix.status_code == 200:
                    s_wix = BeautifulSoup(r_wix.text, "html.parser")
                    for a in s_wix.find_all("a", href=True):
                        h = a["href"].strip()
                        t = a.get_text().strip()
                        full_h = urljoin(base_origin, h)
                        score = self.score_candidate_link(full_h, t, law_numbers)
                        if score > 0:
                            candidate_links[full_h] = (t, score + 10)
            except Exception:
                pass

        # 5. Busca estritamente restrita ao domínio do município via motor web
        if not candidate_links:
            for q_term in ["codigo tributario", "tributario"] + (law_numbers[:1] if law_numbers else []):
                ddg_query = f"site:{target_domain_clean} {q_term}"
                ddg_results = WebSearcher.search(ddg_query, max_results=3)
                for r in ddg_results:
                    href = r.get("url", "")
                    if target_domain_clean in href:
                        score = self.score_candidate_link(href, r.get("title", ""), law_numbers)
                        candidate_links[href] = (r.get("title", ""), max(score, 20))
                if candidate_links:
                    break

        if not candidate_links:
            return None

        # Ordenar os candidatos pelo maior score e limitar aos top 8
        sorted_candidates = sorted(
            candidate_links.items(),
            key=lambda item: item[1][1],
            reverse=True
        )[:8]

        for doc_url, (title, score) in sorted_candidates:
            # Se for página intermediária de transparência/publicação, inspecionar links internos para achar o PDF ou Drive
            if any(k in doc_url for k in ["publicacoes-transparencia", "bdpublicacoes", "legislacao", "materia", "norma"]):
                try:
                    r_sub = self.session.get(doc_url, timeout=self.timeout)
                    if r_sub.status_code == 200:
                        s_sub = BeautifulSoup(r_sub.text, "html.parser")
                        for a in s_sub.find_all("a", href=True):
                            sub_h = a["href"].strip()
                            if "drive.google.com" in sub_h or sub_h.lower().endswith(".pdf") or "download" in sub_h:
                                doc_url = urljoin(doc_url, sub_h)
                                break
                except Exception:
                    pass

            # Baixar e processar PDF
            if "drive.google.com" in doc_url or doc_url.lower().endswith(".pdf"):
                txt_pdf = self.pdf_scraper.extract_text_from_url(doc_url)
                if txt_pdf and len(txt_pdf) > 200:
                    norma = LawParser.parse_law_text(txt_pdf, municipio=cidade, uf=uf, url_origem=doc_url)
                    if norma and norma.dispositivos:
                        disp_iss, _ = ISSFilter.filter_norma_for_iss(norma)
                        if disp_iss:
                            return norma
            else:
                try:
                    r_html = self.session.get(doc_url, timeout=self.timeout)
                    if r_html.status_code == 200:
                        if r_html.content.startswith(b"%PDF-"):
                            txt_pdf = self.pdf_scraper.extract_text_from_bytes(r_html.content)
                            if txt_pdf:
                                norma = LawParser.parse_law_text(txt_pdf, municipio=cidade, uf=uf, url_origem=doc_url)
                                disp_iss, _ = ISSFilter.filter_norma_for_iss(norma)
                                if disp_iss:
                                    return norma
                        else:
                            clean_txt = LawParser.clean_html(r_html.text)
                            if "art." in clean_txt.lower() and len(clean_txt) > 300:
                                norma = LawParser.parse_law_text(clean_txt, municipio=cidade, uf=uf, url_origem=doc_url)
                                disp_iss, _ = ISSFilter.filter_norma_for_iss(norma)
                                if disp_iss:
                                    return norma
                except Exception:
                    pass

        return None
