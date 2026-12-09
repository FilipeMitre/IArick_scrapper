"""
Parser de legislação municipal para estruturação hierárquica de normas jurídicas (CTM e Leis de ISS)
com filtragem estrita de dispositivos em vigor (remoção de trechos revogados).
"""

import re
from typing import Dict, List, Optional, Any
from bs4 import BeautifulSoup, Tag
from ..config import (
    ISS_PATTERN,
    ESTADUAL_TAX_PATTERN,
    FEDERAL_TAX_PATTERN,
    normalize_text,
)


class DispositivoLegal:
    """Representa um dispositivo normativo (artigo, parágrafo, inciso, anexo)."""

    def __init__(
        self,
        numero: str,
        tipo: str,
        texto: str,
        capitulo: str = "",
        secao: str = "",
        contem_iss: bool = False,
        temas_iss: Optional[List[str]] = None,
        em_vigor: bool = True,
        redacao_dada_por: str = ""
    ):
        self.numero = numero
        self.tipo = tipo  # 'artigo', 'ementa', 'anexo', 'capitulo', 'secao'
        self.texto = texto.strip()
        self.capitulo = capitulo
        self.secao = secao
        self.contem_iss = contem_iss
        self.temas_iss = temas_iss or []
        self.em_vigor = em_vigor
        self.redacao_dada_por = redacao_dada_por

    def to_dict(self) -> Dict[str, Any]:
        return {
            "numero": self.numero,
            "tipo": self.tipo,
            "texto": self.texto,
            "capitulo": self.capitulo,
            "secao": self.secao,
            "contem_iss": self.contem_iss,
            "temas_iss": self.temas_iss,
            "em_vigor": self.em_vigor,
            "redacao_dada_por": self.redacao_dada_por,
        }


class NormaMunicipal:
    """Representa uma norma municipal compilada/estruturada."""

    def __init__(
        self,
        titulo: str,
        ementa: str,
        situacao: str = "EM VIGOR (Compilada / Consolidada)",
        municipio: str = "",
        uf: str = "",
        url_origem: str = "",
        data_norma: str = "",
        preambulo: str = "",
        esfera: str = "municipal"
    ):
        self.titulo = titulo.strip()
        self.ementa = ementa.strip()
        self.situacao = situacao
        self.municipio = municipio
        self.uf = uf
        self.url_origem = url_origem
        self.data_norma = data_norma
        self.preambulo = preambulo
        self.esfera = esfera.lower().strip() or "municipal"
        self.dispositivos: List[DispositivoLegal] = []
        self.anexos: List[str] = []

    @property
    def dispositivos_iss(self) -> List[DispositivoLegal]:
        """Retorna apenas os dispositivos que tratam direta ou contextualmente de ISS/ISSQN."""
        return [d for d in self.dispositivos if d.contem_iss and d.em_vigor]


class LawParser:
    """Parser responsável por limpar HTML/texto, expurgar textos revogados e estruturar a lei."""

    # Expressões regulares estruturais (exige 'Art.'/'Artigo'/'ART.' capitalizado para evitar falsos positivos em quebras de linha)
    RE_ARTIGO = re.compile(r'^((?:Art(?:igo|\.)?|ART(?:IGO|\.)?)\s*(\d+[º°ªoO°a-zA-Z\.\-]*))\s*[\.\-:]?\s*(.*)$')
    RE_CAPITULO = re.compile(r'^(CAP[IÍ]TULO\s+[IVXLCDM\d]+[^\n]*)$', re.IGNORECASE)
    RE_SECAO = re.compile(r'^(SE[CÇ][AÃ]O\s+[IVXLCDM\d]+[^\n]*)$', re.IGNORECASE)
    RE_LIVRO = re.compile(r'^(LIVRO\s+[IVXLCDM\d]+[^\n]*)$', re.IGNORECASE)
    RE_TITULO_SEC = re.compile(r'^(T[IÍ]TULO\s+[IVXLCDM\d]+[^\n]*)$', re.IGNORECASE)
    RE_REDACAO_DADA = re.compile(r'\((?:Reda[cç][aã]o\s+dada|Acrescido|Alterado)\s+pel[ao]\s+[^)]+\)', re.IGNORECASE)

    @classmethod
    def clean_html(cls, html_content: str) -> str:
        """
        Limpa o HTML garantindo que APENAS texto em vigor permaneça.
        Remove tags <strike>, <s>, <del>, classes com 'revogado',
        avisos de redirecionamento, scripts, etc.
        """
        soup = BeautifulSoup(html_content, 'html.parser')

        # 1. Remover scripts, styles, metas, iframes
        for tag in soup(["script", "style", "noscript", "iframe", "svg"]):
            tag.decompose()

        # 2. Localizar o container da lei, se for leismunicipais / leggicomunali / legisweb
        container = (
            soup.find(id="law-content")
            or soup.find(class_="legislacao-completa")
            or soup.find(class_="conteudo-lei")
            or soup.find("article")
            or soup.body
            or soup
        )

        # 3. Remover elementos expressamente marcados como revogados
        for revoked_tag in container.find_all(["s", "strike", "del"]):
            revoked_tag.decompose()

        for el in container.find_all(True):
            if getattr(el, "attrs", None) is None:
                continue
            cls_val = el.get("class")
            cls_str = " ".join(cls_val) if isinstance(cls_val, list) else str(cls_val or "")
            style_str = (el.get("style") or "").lower()
            if "revogado" in cls_str.lower() or "line-through" in style_str:
                el.decompose()

        # 4. Converter quebras de linha <br> e parágrafos em newlines
        for br in container.find_all("br"):
            br.replace_with("\n")

        for p in container.find_all(["p", "div", "li", "tr"]):
            p.append("\n")

        # 5. Extrair texto limpo e normalizar espaços não-quebráveis (comum em Planalto/SEFAZ)
        raw_text = container.get_text().replace("\xa0", " ").replace("\r", "")

        # 6. Remover linhas de navegação irrelevantes
        filtered_lines = []
        skip_phrases = [
            "você será redirecionado",
            "voce sera redirecionado",
            "leismunicipais evoluiu",
            "acessar menu",
            "minhas anotações",
            "leis favoritas",
            "entre em contato",
            "cadastre-se",
            "compartilhar no whatsapp",
        ]

        for line in raw_text.split("\n"):
            line_str = line.strip()
            if not line_str:
                continue
            line_lower = line_str.lower()
            if any(skip in line_lower for skip in skip_phrases):
                continue
            # Expurgar avisos residuais de revogação isolada
            if re.match(r'^\(?\s*(?:revogad[oa]|declarad[oa]\s+inconstitucional|vetad[oa])\b', line_lower):
                continue
            filtered_lines.append(line_str)

        return "\n".join(filtered_lines)

    @classmethod
    def identify_iss_topics(cls, text: str) -> List[str]:
        """Classifica os tópicos tributários presentes no texto (ISS e tributos estaduais/federais)."""
        topics = []
        norm = normalize_text(text)

        if "fato gerador" in norm or "hipotese de incidencia" in norm or "incide sobre" in norm:
            topics.append("Fato Gerador / Incidência")
        if "nao incide" in norm or "imunidade" in norm or "isencao" in norm:
            topics.append("Não-Incidência / Isenções")
        if "local da prestacao" in norm or "onde o servico" in norm or "local do estabelecimento" in norm or "local da operacao" in norm:
            topics.append("Local da Prestação / Operação")
        if (
            "sujeito passivo" in norm
            or "contribuinte" in norm
            or "responsavel" in norm
            or "retencao na fonte" in norm
            or "substituicao tributaria" in norm
        ):
            topics.append("Sujeito Passivo / Responsável / Retenção")
        if "base de calculo" in norm or "preco do servico" in norm or "deducao" in norm or "valor da operacao" in norm:
            topics.append("Base de Cálculo / Deduções")
        if "aliquota" in norm or "%" in text:
            topics.append("Alíquotas")
        if "nao cumulativ" in norm or "credito" in norm or "compensacao" in norm or "aproveitamento" in norm:
            topics.append("Crédito / Não-Cumulatividade")
        if "lista de servicos" in norm or "subitem" in norm or re.search(r'\b\d{1,2}\.\d{2}\b', text):
            topics.append("Lista de Serviços / Enquadramento")
        if "penalidade" in norm or "multa" in norm or "infracao" in norm:
            topics.append("Penalidades / Infrações")

        return topics

    @staticmethod
    def get_sphere_pattern(esfera: str):
        """Retorna o padrão regex de identificação tributária conforme a esfera."""
        esfera_norm = (esfera or "municipal").lower().strip()
        if esfera_norm == "estadual":
            return ESTADUAL_TAX_PATTERN
        if esfera_norm == "federal":
            return FEDERAL_TAX_PATTERN
        return ISS_PATTERN

    @classmethod
    def parse_law_text(
        cls,
        text: str,
        municipio: str = "",
        uf: str = "",
        url_origem: str = "",
        esfera: str = "municipal"
    ) -> NormaMunicipal:
        """Estrutura o texto da norma em dispositivos (artigos, capítulos, etc.) e anota os tributos da esfera."""
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        esfera_norm = (esfera or "municipal").lower().strip()
        tax_pattern = cls.get_sphere_pattern(esfera_norm)

        titulo = ""
        ementa = ""
        preambulo = ""

        # Localiza cabeçalho (Título da Lei e Ementa)
        idx = 0
        header_sample = " ".join(lines[:15]).lower()
        non_law_patterns = [
            "relatório resumido", "relatorio resumido", "rreo", "balanço orçamentário",
            "balanco orcamentario", "relatório de gestão fiscal", "relatorio de gestao fiscal",
            "rgf", "demonstrativo das receitas", "código de conduta", "codigo de conduta",
            "código de ética", "codigo de etica", "ata de registro de preços", "ata de registro de precos",
            "edital de licitação", "edital de licitacao", "termo de uso", "termos de uso",
            "política de privacidade", "politica de privacidade", "regimento interno"
        ]
        if any(bad in header_sample for bad in non_law_patterns):
            return NormaMunicipal(titulo="", ementa="", municipio=municipio, uf=uf, url_origem=url_origem, esfera=esfera_norm)

        re_titulo_norma = re.compile(
            r'^('
            r'LEI\s+(?:COMPLEMENTAR|ORDIN[AÁ]RIA|ESTADUAL|FEDERAL)?\s*N[º°\.]?\s*[\d\.\-/]+|'
            r'DECRETO(?:\-LEI)?\s*N[º°\.]?\s*[\d\.\-/]+|'
            r'EMENDA\s+CONSTITUCIONAL\s*N[º°\.]?\s*[\d\.\-/]+|'
            r'MEDIDA\s+PROVIS[OÓ]RIA\s*N[º°\.]?\s*[\d\.\-/]+|'
            r'CONSTITUI[CÇ][AÃ]O\s+DA\s+REP[UÚ]BLICA|'
            r'C[OÓ]DIGO\s+TRIBUT[AÁ]RIO\s+(?:NACIONAL|ESTADUAL|MUNICIPAL)'
            r')',
            re.IGNORECASE
        )

        while idx < len(lines) and idx < 20:
            line = lines[idx]
            next_joined = f"{line} {lines[idx + 1]}" if idx + 1 < len(lines) else line
            if re_titulo_norma.search(line):
                titulo = line
                idx += 1
                break
            if re_titulo_norma.search(next_joined):
                titulo = next_joined
                idx += 2
                break
            idx += 1

        if not titulo and lines:
            titulo = lines[0]
            idx = 1

        # Localiza ementa (geralmente começa com DISPÕE, INSTITUI, etc.)
        ementa_lines = []
        while idx < len(lines) and idx < 25:
            line = lines[idx]
            if (
                cls.RE_ARTIGO.match(line)
                or cls.RE_LIVRO.match(line)
                or cls.RE_TITULO_SEC.match(line)
                or cls.RE_CAPITULO.match(line)
                or cls.RE_SECAO.match(line)
            ):
                break
            if "faz saber que" in line.lower() or "sanciono a seguinte" in line.lower() or "decreta:" in line.lower():
                preambulo = line
                idx += 1
                break
            ementa_lines.append(line)
            idx += 1

        ementa = " ".join(ementa_lines).strip()

        norma = NormaMunicipal(
            titulo=titulo,
            ementa=ementa,
            municipio=municipio,
            uf=uf,
            url_origem=url_origem,
            preambulo=preambulo,
            esfera=esfera_norm
        )

        current_capitulo = ""
        current_secao = ""
        current_artigo_num = ""
        current_artigo_lines: List[str] = []

        # Rastreia se estamos em um Capítulo/Seção dedicado a tributo da esfera
        capitulo_is_iss = False

        def commit_artigo():
            nonlocal current_artigo_num, current_artigo_lines
            if not current_artigo_num or not current_artigo_lines:
                return
            art_text = "\n".join(current_artigo_lines).strip()

            # Verifica se o texto do artigo ou o contexto do capítulo menciona tributo da esfera
            has_tax_mention = bool(tax_pattern.search(art_text)) or capitulo_is_iss
            temas = cls.identify_iss_topics(art_text)

            # Detecta redação dada por
            redacao = ""
            m_red = cls.RE_REDACAO_DADA.search(art_text)
            if m_red:
                redacao = m_red.group(0)

            # Verifica se o artigo porventura possui texto indicando revogação
            em_vigor = True
            if re.search(r'^\(Revogad[oa]\s+pel[ao]', art_text, re.IGNORECASE):
                em_vigor = False

            dispositivo = DispositivoLegal(
                numero=current_artigo_num,
                tipo="artigo",
                texto=art_text,
                capitulo=current_capitulo,
                secao=current_secao,
                contem_iss=has_tax_mention,
                temas_iss=temas,
                em_vigor=em_vigor,
                redacao_dada_por=redacao
            )
            norma.dispositivos.append(dispositivo)
            current_artigo_lines = []

        while idx < len(lines):
            line = lines[idx]

            # Detecta Livro / Título
            if cls.RE_LIVRO.match(line) or cls.RE_TITULO_SEC.match(line):
                commit_artigo()
                current_capitulo = line
                capitulo_is_iss = bool(tax_pattern.search(line))
                idx += 1
                continue

            # Detecta Capítulo
            if cls.RE_CAPITULO.match(line):
                commit_artigo()
                # Próxima linha pode ser o nome do capítulo
                cap_nome = line
                if idx + 1 < len(lines) and not cls.RE_ARTIGO.match(lines[idx+1]) and not cls.RE_SECAO.match(lines[idx+1]):
                    idx += 1
                    cap_nome += " - " + lines[idx]
                current_capitulo = cap_nome
                capitulo_is_iss = bool(tax_pattern.search(cap_nome))
                idx += 1
                continue

            # Detecta Seção
            if cls.RE_SECAO.match(line):
                commit_artigo()
                sec_nome = line
                if idx + 1 < len(lines) and not cls.RE_ARTIGO.match(lines[idx+1]):
                    idx += 1
                    sec_nome += " - " + lines[idx]
                current_secao = sec_nome
                idx += 1
                continue

            # Detecta início de novo Artigo
            m_art = cls.RE_ARTIGO.match(line)
            if m_art:
                commit_artigo()
                current_artigo_num = m_art.group(1)
                current_artigo_lines = [line]
                idx += 1
                continue

            # Detecta Anexos (Lista de Serviços)
            if re.match(r'^(ANEXO\b|TABELA\b|LISTA\s+DE\s+SERVI[CÇ]OS)', line, re.IGNORECASE):
                commit_artigo()
                anexo_lines = [line]
                idx += 1
                while idx < len(lines):
                    anexo_lines.append(lines[idx])
                    idx += 1
                norma.anexos.append("\n".join(anexo_lines))
                break

            # Conteúdo contínuo do artigo atual (parágrafos, incisos, etc.)
            if current_artigo_num:
                current_artigo_lines.append(line)
            else:
                # Texto introdutório ou preâmbulo residual
                if line:
                    preambulo += "\n" + line

            idx += 1

        commit_artigo()
        return norma
