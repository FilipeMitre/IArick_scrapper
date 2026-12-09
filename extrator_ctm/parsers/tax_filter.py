"""
Filtro semântico e analisador de variantes tributárias para todas as esferas:
Municipal (ISS/ISSQN), Estadual (ICMS, IPVA, ITCMD, CTE) e Federal (CTN, IR, IPI, PIS/COFINS, etc.).
"""

import re
from typing import Dict, List, Optional, Tuple
from ..config import (
    ISS_VARIANTS,
    ESTADUAL_TAX_VARIANTS,
    FEDERAL_TAX_VARIANTS,
    normalize_text,
)
from .law_parser import NormaMunicipal, DispositivoLegal
from .iss_filter import ISSFilter


class TaxFilter:
    """Validador e filtro de dispositivos tributários por esfera e termo opcional."""

    @staticmethod
    def get_variants_for_sphere(esfera: str) -> List[str]:
        """Retorna a lista de variantes tributárias rastreadas para a esfera."""
        esfera_norm = (esfera or "municipal").lower().strip()
        if esfera_norm == "estadual":
            return list(ESTADUAL_TAX_VARIANTS)
        if esfera_norm == "federal":
            return list(FEDERAL_TAX_VARIANTS)
        return list(ISS_VARIANTS)

    @classmethod
    def find_matched_variants(cls, text: str, variants: List[str]) -> List[str]:
        """Identifica variantes presentes no texto garantindo fronteira de palavra."""
        norm_text = normalize_text(text)
        found: List[str] = []
        for variant in variants:
            norm_variant = normalize_text(variant)
            pattern = r'\b' + re.escape(norm_variant) + r'\b'
            if re.search(pattern, norm_text):
                found.append(variant)
        return found

    @classmethod
    def filter_norma(
        cls,
        norma: NormaMunicipal,
        esfera: Optional[str] = None,
        termo_especifico: Optional[str] = None,
        incluir_contexto_geral: bool = False,
    ) -> Tuple[List[DispositivoLegal], Dict[str, int]]:
        """
        Filtra dispositivos em vigor relevantes para a esfera (ou para um termo específico)
        e computa estatísticas de frequência das variantes correspondentes.
        """
        esfera_norm = (esfera or getattr(norma, "esfera", "municipal") or "municipal").lower().strip()

        if esfera_norm == "municipal" and not termo_especifico:
            return ISSFilter.filter_norma_for_iss(norma, incluir_contexto_geral=incluir_contexto_geral)

        variants = cls.get_variants_for_sphere(esfera_norm)
        dispositivos_filtrados: List[DispositivoLegal] = []
        variant_stats: Dict[str, int] = {v: 0 for v in variants}

        termo_norm = normalize_text(termo_especifico) if termo_especifico else ""
        termo_pattern = r'\b' + re.escape(termo_norm) + r'\b' if termo_norm else ""

        contexto_geral_terms = [
            "fato gerador",
            "obrigacao tributaria",
            "credito tributario",
            "base de calculo",
            "aliquota",
            "contribuinte",
            "sujeito passivo",
            "isencao",
            "imunidade",
            "cadastro",
            "obrigacao acessoria",
            "certidao negativa",
            "divida ativa",
            "fiscalizacao",
        ]

        for disp in norma.dispositivos:
            if not disp.em_vigor:
                continue

            full_context = f"{disp.capitulo} {disp.secao} {disp.texto}"
            norm_context = normalize_text(full_context)
            matched = cls.find_matched_variants(full_context, variants)

            for v in matched:
                variant_stats[v] += 1

            if termo_pattern:
                if re.search(termo_pattern, norm_context):
                    disp.contem_iss = True
                    dispositivos_filtrados.append(disp)
            elif matched or disp.contem_iss:
                disp.contem_iss = True
                dispositivos_filtrados.append(disp)
            elif any(term in norm_context for term in contexto_geral_terms):
                # Em leis tributárias estaduais/federais (como CTN, RICMS, CTE), artigos estruturais
                # de obrigação/crédito/base de cálculo integram o núcleo normativo em vigor.
                if esfera_norm in ("estadual", "federal") or incluir_contexto_geral:
                    dispositivos_filtrados.append(disp)

        return dispositivos_filtrados, variant_stats
