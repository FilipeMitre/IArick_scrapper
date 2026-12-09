"""
Configurações, padrões de busca e termos variantes para extração do Código Tributário Municipal (CTM)
e dispositivos legais do ISS / ISSQN em vigor.
"""

import re
import unicodedata

# 1. Variantes do imposto especificadas pelo usuário
ISS_VARIANTS = [
    "ISS",
    "ISSQN",
    "Imposto sobre Serviços de Qualquer Natureza",
    "Imposto sobre Serviços",
    "Imposto sobre Serviço",
    "Imposto sobre Servicos de Qualquer Natureza",
    "Imposto sobre Servicos",
    "Imposto sobre Servico",
]

# Regex robusto para localizar qualquer uma das variantes no texto (insensível a maiúsculas/minúsculas e acentos)
# Cobre tanto "ISS", "ISSQN", como "Imposto sobre Serviços", "Imposto sobre Serviço", etc. Tolera ruído OCR (como apostrofes)
ISS_PATTERN = re.compile(
    r'\b(?:ISSQN|ISS|Imposto\s+sobre[\'\s]+Servi[cç]os?(?:\s+de\s+Qualquer\s+Natureza)?)\b',
    re.IGNORECASE
)

# Termos que identificam o Código Tributário Municipal
CTM_KEYWORDS = [
    "código tributário municipal",
    "codigo tributario municipal",
    "código tributário do município",
    "codigo tributario do municipio",
    "código tributário",
    "codigo tributario",
    "ctm",
    "sistema tributário municipal",
    "sistema tributario municipal",
    "tributos municipais",
]

# Termos que indicam VIGÊNCIA / CONSOLIDAÇÃO da norma
VIGENCIA_POSITIVE = [
    "em vigor",
    "vigente",
    "texto compilado",
    "versão consolidada",
    "versao consolidada",
    "texto atualizado",
    "redação dada pela",
    "redacao dada pela",
    "acrescido pela",
]

# Termos que indicam REVOGAÇÃO da norma inteira (não está em vigor)
REVOGACAO_TOTAL = [
    "revogada totalmente",
    "revogado totalmente",
    "revogada integralmente",
    "revogado integralmente",
    "revogada pela lei",
    "revogado pela lei",
    "declarada inconstitucional",
]

# Headers HTTP padrão para requisições
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}


def normalize_text(text: str) -> str:
    """Remove acentos, aspas, apóstrofes e converte para minúsculas para comparações seguras."""
    if not text:
        return ""
    # Substitui apóstrofes e aspas comuns de OCR por espaço
    cleaned = text.replace("'", " ").replace('"', ' ').replace("`", " ").replace("´", " ")
    nfkd = unicodedata.normalize("NFKD", cleaned)
    res = "".join([c for c in nfkd if not unicodedata.combining(c)]).lower()
    return re.sub(r'\s+', ' ', res).strip()


def slugify_city(city: str) -> str:
    """Converte o nome da cidade para formato de URL/slug (ex: 'São Paulo' -> 'sao-paulo')."""
    normalized = normalize_text(city)
    slug = re.sub(r'[^a-z0-9]+', '-', normalized)
    return slug.strip('-')


def format_search_query(city: str, uf: str, term: str = "codigo tributario") -> str:
    """Gera query otimizada de busca para motores de pesquisa."""
    return f"{city} {uf} {term} iss em vigor"
