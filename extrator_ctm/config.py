"""
Configurações, padrões de busca, catálogos e termos variantes para extração de
legislação tributária em vigor nas esferas Municipal (CTM/ISS), Estadual (CTE/ICMS/IPVA/ITCMD)
e Federal (CTN, Leis Complementares, IR, IPI, PIS/COFINS, Reforma Tributária, etc.).
"""

import re
import unicodedata
from typing import Dict, List, Any

ESFERAS_DISPONIVEIS = ("municipal", "estadual", "federal")

# 1. Variantes do imposto municipal (ISS / ISSQN) especificadas pelo usuário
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

# 2. Variantes tributárias da Esfera Estadual
ESTADUAL_TAX_VARIANTS = [
    "ICMS",
    "Imposto sobre Circulação de Mercadorias e Serviços",
    "IPVA",
    "Imposto sobre a Propriedade de Veículos Automotores",
    "ITCMD",
    "ITCD",
    "Imposto sobre Transmissão Causa Mortis e Doação",
    "Código Tributário Estadual",
    "Substituição Tributária",
    "DIFAL",
]

ESTADUAL_TAX_PATTERN = re.compile(
    r'\b(?:'
    r'ICMS|IPVA|ITCMD|ITCD|DIFAL|FECOEP|FECOP|FCP|'
    r'Imposto\s+sobre\s+(?:Opera[cç][oõ]es\s+relativas\s+[àa]\s+)?Circula[cç][aã]o\s+de\s+Mercadorias(?:\s+e\s+Servi[cç]os)?|'
    r'Imposto\s+sobre\s+(?:a\s+)?Propriedade\s+de\s+Ve[ií]culos\s+Automotores|'
    r'Imposto\s+sobre\s+Transmiss[aã]o\s+Causa\s+Mortis(?:\s+e\s+Doa[cç][aã]o)?|'
    r'C[oó]digo\s+Tribut[aá]rio\s+(?:do\s+Estado|Estadual)|'
    r'Substitui[cç][aã]o\s+Tribut[aá]ria|'
    r'Tributo[s]?\s+Estadua(?:l|is)'
    r')\b',
    re.IGNORECASE
)

# 3. Variantes tributárias da Esfera Federal
FEDERAL_TAX_VARIANTS = [
    "CTN",
    "IRPJ",
    "IRPF",
    "IPI",
    "IOF",
    "ITR",
    "PIS",
    "COFINS",
    "CSLL",
    "IBS",
    "CBS",
    "Imposto Seletivo",
    "Simples Nacional",
    "Contribuição Previdenciária",
]

FEDERAL_TAX_PATTERN = re.compile(
    r'\b(?:'
    r'CTN|IRPJ|IRPF|IPI|IOF|ITR|PIS|PASEP|COFINS|CSLL|IBS|CBS|INSS|CPRB|'
    r'Imposto\s+de\s+Renda|Imposto\s+sobre\s+a\s+Renda|'
    r'Imposto\s+sobre\s+Produtos\s+Industrializados|'
    r'Imposto\s+sobre\s+Opera[cç][oõ]es\s+(?:de\s+Cr[eé]dito|Financeiras)|'
    r'Imposto\s+sobre\s+(?:a\s+)?Propriedade\s+Territorial\s+Rural|'
    r'Imposto\s+Seletivo|'
    r'Contribui[cç][aã]o\s+(?:para\s+o\s+Financiamento\s+da\s+Seguridade\s+Social|Social\s+sobre\s+o\s+Lucro|sobre\s+Bens\s+e\s+Servi[cç]os|Previdenci[aá]ria)|'
    r'Imposto\s+sobre\s+Bens\s+e\s+Servi[cç]os|'
    r'Simples\s+Nacional|'
    r'Sistema\s+Tribut[aá]rio\s+Nacional|'
    r'Cr[eé]dito\s+Tribut[aá]rio|Fato\s+Gerador|Obrigação\s+Tribut[aá]ria|Obrigacao\s+Tributaria'
    r')\b',
    re.IGNORECASE
)

# Catálogo das 27 Unidades Federativas (26 Estados + DF) com portais oficiais
ESTADOS_BRASIL: Dict[str, Dict[str, Any]] = {
    "AC": {"nome": "Acre", "regiao": "Norte", "capital": "Rio Branco", "portais": ["https://sefaz.ac.gov.br", "https://legis.ac.gov.br", "https://www.al.ac.leg.br"]},
    "AL": {"nome": "Alagoas", "regiao": "Nordeste", "capital": "Maceió", "portais": ["https://www.sefaz.al.gov.br", "https://legislacao.sefaz.al.gov.br", "https://www.al.al.leg.br"]},
    "AP": {"nome": "Amapá", "regiao": "Norte", "capital": "Macapá", "portais": ["https://www.sefaz.ap.gov.br", "https://www.al.ap.gov.br"]},
    "AM": {"nome": "Amazonas", "regiao": "Norte", "capital": "Manaus", "portais": ["https://www.sefaz.am.gov.br", "https://online.sefaz.am.gov.br", "https://www.aleam.gov.br"]},
    "BA": {"nome": "Bahia", "regiao": "Nordeste", "capital": "Salvador", "portais": ["https://www.sefaz.ba.gov.br", "https://www.al.ba.gov.br"]},
    "CE": {"nome": "Ceará", "regiao": "Nordeste", "capital": "Fortaleza", "portais": ["https://www.sefaz.ce.gov.br", "https://www.al.ce.gov.br"]},
    "DF": {"nome": "Distrito Federal", "regiao": "Centro-Oeste", "capital": "Brasília", "portais": ["https://www.receita.fazenda.df.gov.br", "https://www.sinj.df.gov.br", "https://www.cl.df.gov.br"]},
    "ES": {"nome": "Espírito Santo", "regiao": "Sudeste", "capital": "Vitória", "portais": ["https://sefaz.es.gov.br", "https://www3.al.es.gov.br"]},
    "GO": {"nome": "Goiás", "regiao": "Centro-Oeste", "capital": "Goiânia", "portais": ["https://www.economia.go.gov.br", "https://legisla.casacivil.go.gov.br", "https://portal.al.go.leg.br"]},
    "MA": {"nome": "Maranhão", "regiao": "Nordeste", "capital": "São Luís", "portais": ["https://sistemas1.sefaz.ma.gov.br", "https://www.sefaz.ma.gov.br", "https://www.al.ma.leg.br"]},
    "MT": {"nome": "Mato Grosso", "regiao": "Centro-Oeste", "capital": "Cuiabá", "portais": ["https://www5.sefaz.mt.gov.br", "https://www.sefaz.mt.gov.br", "https://www.al.mt.gov.br"]},
    "MS": {"nome": "Mato Grosso do Sul", "regiao": "Centro-Oeste", "capital": "Campo Grande", "portais": ["https://www.sefaz.ms.gov.br", "https://www.spdo.ms.gov.br", "https://al.ms.gov.br"]},
    "MG": {"nome": "Minas Gerais", "regiao": "Sudeste", "capital": "Belo Horizonte", "portais": ["https://www.fazenda.mg.gov.br", "https://www.almg.gov.br"]},
    "PA": {"nome": "Pará", "regiao": "Norte", "capital": "Belém", "portais": ["https://www.sefa.pa.gov.br", "https://www.alepa.pa.gov.br"]},
    "PB": {"nome": "Paraíba", "regiao": "Nordeste", "capital": "João Pessoa", "portais": ["https://www.sefaz.pb.gov.br", "https://www.al.pb.leg.br"]},
    "PR": {"nome": "Paraná", "regiao": "Sul", "capital": "Curitiba", "portais": ["https://www.fazenda.pr.gov.br", "https://www.legislacao.pr.gov.br", "https://www.assembleia.pr.leg.br"]},
    "PE": {"nome": "Pernambuco", "regiao": "Nordeste", "capital": "Recife", "portais": ["https://www.sefaz.pe.gov.br", "https://legis.alepe.pe.gov.br"]},
    "PI": {"nome": "Piauí", "regiao": "Nordeste", "capital": "Teresina", "portais": ["https://portal.sefaz.pi.gov.br", "https://www.al.pi.leg.br"]},
    "RJ": {"nome": "Rio de Janeiro", "regiao": "Sudeste", "capital": "Rio de Janeiro", "portais": ["https://www.fazenda.rj.gov.br", "https://www.alerj.rj.gov.br"]},
    "RN": {"nome": "Rio Grande do Norte", "regiao": "Nordeste", "capital": "Natal", "portais": ["https://www.set.rn.gov.br", "https://www.al.rn.leg.br"]},
    "RS": {"nome": "Rio Grande do Sul", "regiao": "Sul", "capital": "Porto Alegre", "portais": ["https://receita.fazenda.rs.gov.br", "https://www.al.rs.gov.br"]},
    "RO": {"nome": "Rondônia", "regiao": "Norte", "capital": "Porto Velho", "portais": ["https://www.sefin.ro.gov.br", "https://legislacao.sefin.ro.gov.br", "https://www.al.ro.leg.br"]},
    "RR": {"nome": "Roraima", "regiao": "Norte", "capital": "Boa Vista", "portais": ["https://www.sefaz.rr.gov.br", "https://al.rr.leg.br"]},
    "SC": {"nome": "Santa Catarina", "regiao": "Sul", "capital": "Florianópolis", "portais": ["https://www.sef.sc.gov.br", "https://legislacao.sef.sc.gov.br", "https://leis.alesc.sc.gov.br"]},
    "SP": {"nome": "São Paulo", "regiao": "Sudeste", "capital": "São Paulo", "portais": ["https://legislacao.fazenda.sp.gov.br", "https://www.al.sp.gov.br"]},
    "SE": {"nome": "Sergipe", "regiao": "Nordeste", "capital": "Aracaju", "portais": ["https://www.sefaz.se.gov.br", "https://aleselegis.al.se.leg.br"]},
    "TO": {"nome": "Tocantins", "regiao": "Norte", "capital": "Palmas", "portais": ["https://www.to.gov.br/sefaz", "https://www.al.to.leg.br"]},
}

# Catálogo oficial de normas tributárias federais em vigor (Planalto / Presidência da República)
FEDERAL_LAWS_CATALOG: List[Dict[str, Any]] = [
    {
        "codigo": "CTN",
        "titulo": "Lei nº 5.172/1966 - Código Tributário Nacional (CTN)",
        "categoria": "Código Geral",
        "tributo_principal": "Normas Gerais / CTN",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/l5172compilado.htm",
            "https://www.planalto.gov.br/ccivil_03/leis/l5172.htm",
        ],
        "keywords": ["ctn", "codigo tributario nacional", "5172", "5.172", "normas gerais"],
    },
    {
        "codigo": "CF88_TRIBUTARIO",
        "titulo": "Constituição Federal de 1988 - Sistema Tributário Nacional",
        "categoria": "Constituição",
        "tributo_principal": "Sistema Tributário Nacional",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/constituicao/constituicaocompilado.htm",
        ],
        "keywords": ["cf88", "constituicao", "sistema tributario nacional", "imunidade", "reparticao"],
    },
    {
        "codigo": "EC_132_2023",
        "titulo": "Emenda Constitucional nº 132/2023 - Reforma Tributária",
        "categoria": "Emenda Constitucional",
        "tributo_principal": "IBS / CBS / Reforma Tributária",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc132.htm",
        ],
        "keywords": ["ec 132", "emenda 132", "reforma tributaria", "ibs", "cbs"],
    },
    {
        "codigo": "LC_214_2025",
        "titulo": "Lei Complementar nº 214/2025 - IBS, CBS e Imposto Seletivo",
        "categoria": "Lei Complementar",
        "tributo_principal": "IBS / CBS / Imposto Seletivo",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm",
        ],
        "keywords": ["lc 214", "214", "ibs", "cbs", "imposto seletivo", "reforma tributaria"],
    },
    {
        "codigo": "LC_116_2003",
        "titulo": "Lei Complementar nº 116/2003 - ISS / ISSQN Nacional",
        "categoria": "Lei Complementar",
        "tributo_principal": "ISS / ISSQN",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp116.htm",
        ],
        "keywords": ["lc 116", "116", "iss", "issqn", "servicos"],
    },
    {
        "codigo": "LC_87_1996",
        "titulo": "Lei Complementar nº 87/1996 - Lei Kandir (ICMS)",
        "categoria": "Lei Complementar",
        "tributo_principal": "ICMS",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp87.htm",
        ],
        "keywords": ["lc 87", "87", "kandir", "icms"],
    },
    {
        "codigo": "LC_123_2006",
        "titulo": "Lei Complementar nº 123/2006 - Simples Nacional",
        "categoria": "Lei Complementar",
        "tributo_principal": "Simples Nacional",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm",
        ],
        "keywords": ["lc 123", "123", "simples nacional", "microempresa", "epp", "mei"],
    },
    {
        "codigo": "LEI_10637_2002",
        "titulo": "Lei nº 10.637/2002 - PIS/PASEP Não-Cumulativo",
        "categoria": "Lei Ordinária",
        "tributo_principal": "PIS/PASEP",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/2002/l10637compilado.htm",
            "https://www.planalto.gov.br/ccivil_03/leis/2002/l10637.htm",
        ],
        "keywords": ["10637", "10.637", "pis", "pasep", "nao cumulativo"],
    },
    {
        "codigo": "LEI_10833_2003",
        "titulo": "Lei nº 10.833/2003 - COFINS Não-Cumulativa",
        "categoria": "Lei Ordinária",
        "tributo_principal": "COFINS",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/2003/l10.833compilado.htm",
            "https://www.planalto.gov.br/ccivil_03/leis/2003/l10.833.htm",
        ],
        "keywords": ["10833", "10.833", "cofins", "nao cumulativa"],
    },
    {
        "codigo": "LEI_9718_1998",
        "titulo": "Lei nº 9.718/1998 - PIS/COFINS Cumulativo e Legislação Tributária Federal",
        "categoria": "Lei Ordinária",
        "tributo_principal": "PIS / COFINS",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/l9718compilada.htm",
            "https://www.planalto.gov.br/ccivil_03/leis/l9718.htm",
        ],
        "keywords": ["9718", "9.718", "pis", "cofins", "cumulativo", "faturamento"],
    },
    {
        "codigo": "DEC_9580_2018",
        "titulo": "Decreto nº 9.580/2018 - Regulamento do Imposto de Renda (RIR/2018)",
        "categoria": "Decreto / Regulamento",
        "tributo_principal": "IRPJ / IRPF",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/decreto/d9580.htm",
        ],
        "keywords": ["9580", "9.580", "rir", "imposto de renda", "irpj", "irpf"],
    },
    {
        "codigo": "LEI_9430_1996",
        "titulo": "Lei nº 9.430/1996 - Legislação Tributária Federal (IRPJ, CSLL e Retenções)",
        "categoria": "Lei Ordinária",
        "tributo_principal": "IRPJ / CSLL",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/l9430compilada.htm",
            "https://www.planalto.gov.br/ccivil_03/leis/l9430.htm",
        ],
        "keywords": ["9430", "9.430", "irpj", "csll", "retencao"],
    },
    {
        "codigo": "LEI_7689_1988",
        "titulo": "Lei nº 7.689/1988 - Contribuição Social sobre o Lucro (CSLL)",
        "categoria": "Lei Ordinária",
        "tributo_principal": "CSLL",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/l7689.htm",
        ],
        "keywords": ["7689", "7.689", "csll", "lucro liquido"],
    },
    {
        "codigo": "DEC_7212_2010",
        "titulo": "Decreto nº 7.212/2010 - Regulamento do IPI (RIPI/2010)",
        "categoria": "Decreto / Regulamento",
        "tributo_principal": "IPI",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2010/decreto/d7212.htm",
        ],
        "keywords": ["7212", "7.212", "ripi", "ipi", "produtos industrializados"],
    },
    {
        "codigo": "DEC_6306_2007",
        "titulo": "Decreto nº 6.306/2007 - Regulamento do IOF (RIOF)",
        "categoria": "Decreto / Regulamento",
        "tributo_principal": "IOF",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2007/decreto/d6306.htm",
        ],
        "keywords": ["6306", "6.306", "riof", "iof", "operacoes financeiras"],
    },
    {
        "codigo": "LEI_9393_1996",
        "titulo": "Lei nº 9.393/1996 - Imposto Territorial Rural (ITR)",
        "categoria": "Lei Ordinária",
        "tributo_principal": "ITR",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/l9393.htm",
        ],
        "keywords": ["9393", "9.393", "itr", "territorial rural"],
    },
    {
        "codigo": "LEI_8212_1991",
        "titulo": "Lei nº 8.212/1991 - Contribuições Previdenciárias e Seguridade Social",
        "categoria": "Lei Ordinária",
        "tributo_principal": "Contribuição Previdenciária",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/l8212cons.htm",
            "https://www.planalto.gov.br/ccivil_03/leis/l8212compilado.htm",
        ],
        "keywords": ["8212", "8.212", "inss", "previdenciaria", "seguridade social"],
    },
    {
        "codigo": "DEC_70235_1972",
        "titulo": "Decreto nº 70.235/1972 - Processo Administrativo Fiscal (PAF)",
        "categoria": "Decreto",
        "tributo_principal": "Processo Administrativo Fiscal",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/decreto/d70235cons.htm",
            "https://www.planalto.gov.br/ccivil_03/decreto/d70235.htm",
        ],
        "keywords": ["70235", "70.235", "paf", "processo administrativo fiscal", "carf"],
    },
    {
        "codigo": "LEI_6830_1980",
        "titulo": "Lei nº 6.830/1980 - Lei de Execução Fiscal (LEF)",
        "categoria": "Lei Ordinária",
        "tributo_principal": "Execução Fiscal",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/l6830.htm",
        ],
        "keywords": ["6830", "6.830", "execucao fiscal", "divida ativa", "cda"],
    },
    {
        "codigo": "LC_24_1975",
        "titulo": "Lei Complementar nº 24/1975 - Convênios de ICMS e Benefícios Fiscais",
        "categoria": "Lei Complementar",
        "tributo_principal": "ICMS / Convênios CONFAZ",
        "urls": [
            "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp24.htm",
        ],
        "keywords": ["lc 24", "24", "confaz", "convenio icms", "beneficio fiscal"],
    },
]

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
