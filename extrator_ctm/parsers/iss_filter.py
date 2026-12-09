"""
Filtro semântico e analisador de variantes do ISS / ISSQN nas normas extraídas.
Garante o enquadramento estrito de todas as 8 formas de grafia e menção ao imposto.
"""

import re
from typing import Dict, List, Tuple
from ..config import ISS_VARIANTS, ISS_PATTERN, normalize_text
from .law_parser import NormaMunicipal, DispositivoLegal


class ISSFilter:
    """Validador e filtro de dispositivos relativos ao ISS."""

    @classmethod
    def find_matched_variants(cls, text: str) -> List[str]:
        """Identifica quais variantes exatas da lista do usuário foram encontradas no texto garantindo palavra inteira."""
        norm_text = normalize_text(text)
        found = []
        for variant in ISS_VARIANTS:
            norm_variant = normalize_text(variant)
            # Busca como palavra ou expressão delimitada por bordas de palavra para evitar falsos positivos
            pattern = r'\b' + re.escape(norm_variant) + r'\b'
            if re.search(pattern, norm_text):
                found.append(variant)
        return found

    @classmethod
    def filter_norma_for_iss(
        cls,
        norma: NormaMunicipal,
        incluir_contexto_geral: bool = False
    ) -> Tuple[List[DispositivoLegal], Dict[str, int]]:
        """
        Filtra os dispositivos da norma que tratam do ISS e computa estatísticas
        de frequência das 8 variantes do imposto.
        """
        dispositivos_filtrados: List[DispositivoLegal] = []
        variant_stats: Dict[str, int] = {v: 0 for v in ISS_VARIANTS}

        for disp in norma.dispositivos:
            # Apenas dispositivos em vigor
            if not disp.em_vigor:
                continue

            # Identifica variantes no texto do dispositivo ou no cabeçalho do capítulo
            full_context = f"{disp.capitulo} {disp.secao} {disp.texto}"
            matched = cls.find_matched_variants(full_context)

            for v in matched:
                variant_stats[v] += 1

            if matched or disp.contem_iss:
                disp.contem_iss = True
                dispositivos_filtrados.append(disp)
            elif incluir_contexto_geral and any(term in normalize_text(full_context) for term in ["cadastro", "obrigacao acessoria", "certidao negativa"]):
                dispositivos_filtrados.append(disp)

        return dispositivos_filtrados, variant_stats
