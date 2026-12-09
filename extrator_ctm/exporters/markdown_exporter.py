"""
Exportador de legislação tributária municipal para formato Markdown estruturado e profissional.
Organiza metadados, análise de frequência das variantes do ISS e os dispositivos legais em vigor.
"""

import os
from datetime import datetime
from typing import Dict, List, Optional
from ..parsers.law_parser import NormaMunicipal, DispositivoLegal
from ..parsers.tax_filter import TaxFilter
from ..config import ESTADOS_BRASIL, normalize_text


class MarkdownExporter:
    """Gera relatórios em Markdown enriquecido e estruturado a partir das normas extraídas."""

    @classmethod
    def generate_markdown(
        cls,
        normas: List[NormaMunicipal],
        cidade: str,
        uf: str,
        somente_iss: bool = True,
        esfera: str = "municipal",
        termo_filtro: Optional[str] = None,
    ) -> str:
        """Gera o conteúdo Markdown completo consolidando as normas em vigor encontradas."""
        data_extracao = datetime.now().strftime("%d/%m/%Y às %H:%M:%S")
        esfera_norm = (esfera or getattr(normas[0], "esfera", "municipal") if normas else esfera or "municipal").lower().strip()
        uf_upper = uf.upper().strip()
        cidade_nome = cidade.strip().title() if cidade else ""
        variants = TaxFilter.get_variants_for_sphere(esfera_norm)

        md: List[str] = []
        if esfera_norm == "estadual":
            estado_info = ESTADOS_BRASIL.get(uf_upper, {})
            estado_nome = estado_info.get("nome", cidade_nome or uf_upper)
            md.append("# Legislação Tributária Estadual em Vigor: ICMS / IPVA / ITCMD / CTE")
            md.append(f"## Estado (UF): {estado_nome} ({uf_upper})\n")
            ente_label = f"{estado_nome} ({uf_upper})"
            filtro_label = (
                f"Dispositivos filtrados ({termo_filtro})"
                if termo_filtro
                else ("Dispositivos tributários estaduais (ICMS, IPVA, ITCMD, CTE)" if somente_iss else "Legislação Estadual Completa em Vigor")
            )
            tabela_titulo = f"### 🔍 Mapeamento das {len(variants)} Variantes Tributárias Estaduais Localizadas no Texto"
            rodape_esfera = "Extrator Estadual"
        elif esfera_norm == "federal":
            escopo_federal = cidade.strip() or (normas[0].titulo if normas else "Legislação Tributária Federal")
            md.append("# Legislação Tributária Federal em Vigor")
            md.append(f"## Norma / Escopo Federal: {escopo_federal}\n")
            ente_label = f"União Federal ({escopo_federal})"
            filtro_label = (
                f"Dispositivos filtrados ({termo_filtro})"
                if termo_filtro
                else ("Dispositivos tributários federais relevantes em vigor" if somente_iss else "Norma Federal Completa em Vigor")
            )
            tabela_titulo = f"### 🔍 Mapeamento das {len(variants)} Variantes Tributárias Federais Localizadas no Texto"
            rodape_esfera = "Extrator Federal"
        else:
            md.append("# Legislação Tributária Municipal em Vigor: ISS / ISSQN")
            md.append(f"## Município: {cidade_nome} - {uf_upper}\n")
            ente_label = f"{cidade_nome} - {uf_upper}"
            filtro_label = "Dispositivos específicos do ISS / ISSQN" if somente_iss else "Código Tributário Completo (destacando ISS)"
            tabela_titulo = "### 🔍 Mapeamento das 8 Variantes de ISS Localizadas no Texto"
            rodape_esfera = "Extrator Municipal"

        md.append("> [!IMPORTANT]")
        md.append("> **Status de Vigência:** Todas as normas e artigos compilados neste documento estão estritamente **EM VIGOR**. Trechos e dispositivos revogados por leis supervenientes foram previamente expurgados para assegurar segurança jurídica na consulta.\n")

        md.append("### 📌 Metadados da Extração")
        md.append(f"- **Esfera:** {esfera_norm.capitalize()}")
        md.append(f"- **Data da Consulta:** {data_extracao}")
        md.append(f"- **{'Município / UF' if esfera_norm == 'municipal' else 'Ente / Escopo'}:** {ente_label}")
        md.append(f"- **Total de Normas Estruturadas:** {len(normas)}")
        md.append(f"- **Filtro Aplicado:** {filtro_label}\n")

        # Seção de Estatísticas das Variantes Pesquisadas
        total_variant_stats: Dict[str, int] = {v: 0 for v in variants}
        for n in normas:
            _, stats = TaxFilter.filter_norma(n, esfera=esfera_norm, termo_especifico=termo_filtro)
            for k, v in stats.items():
                total_variant_stats[k] = total_variant_stats.get(k, 0) + v

        md.append(tabela_titulo)
        md.append("| Variante Pesquisada | Ocorrências Identificadas | Status |")
        md.append("| :--- | :---: | :---: |")
        for variant in variants:
            count = total_variant_stats.get(variant, 0)
            status_badge = "✅ Presente" if count > 0 else "⚪ Não mencionada"
            md.append(f"| `{variant}` | {count} | {status_badge} |")
        md.append("")

        # Processar cada norma
        for idx, norma in enumerate(normas, 1):
            if somente_iss or termo_filtro:
                dispositivos_exibir, _ = TaxFilter.filter_norma(
                    norma, esfera=esfera_norm, termo_especifico=termo_filtro
                )
            else:
                dispositivos_exibir = [d for d in norma.dispositivos if d.em_vigor]
            
            md.append("---")
            md.append(f"## 🏛️ Norma {idx}: {norma.titulo}")
            md.append(f"- **Situação:** `{norma.situacao}`")
            if norma.url_origem:
                md.append(f"- **Fonte Oficial / Origem:** [{norma.url_origem}]({norma.url_origem})")
            if norma.ementa:
                md.append(f"- **Ementa:** *{norma.ementa}*")
            if norma.preambulo:
                md.append(f"- **Preâmbulo:** {norma.preambulo[:300]}...")
            md.append("")

            # Resumo de tópicos encontrados
            topicos_presentes = set()
            for d in dispositivos_exibir:
                topicos_presentes.update(d.temas_iss)

            if topicos_presentes:
                md.append("#### 📑 Tópicos Tributários Abordados Nesta Norma:")
                for topico in sorted(topicos_presentes):
                    md.append(f"- 🔹 **{topico}**")
                md.append("")

            # Exibição dos artigos
            md.append("### 📜 Dispositivos Legais em Vigor\n")

            current_cap = ""
            current_sec = ""

            for disp in dispositivos_exibir:
                # Mudança de Capítulo
                if disp.capitulo and disp.capitulo != current_cap:
                    current_cap = disp.capitulo
                    md.append(f"\n#### {current_cap}\n")

                # Mudança de Seção
                if disp.secao and disp.secao != current_sec:
                    current_sec = disp.secao
                    md.append(f"\n##### {current_sec}\n")

                badges = []
                if disp.temas_iss:
                    for t in disp.temas_iss:
                        badges.append(f"`{t}`")
                
                badges_str = " " + " ".join(badges) if badges else ""

                md.append(f"**{disp.numero}**{badges_str}")
                
                # Formata o texto do artigo indentando parágrafos e incisos
                linhas_artigo = disp.texto.split("\n")
                if len(linhas_artigo) > 1:
                    md.append(f"{linhas_artigo[0]}\n")
                    for sublinha in linhas_artigo[1:]:
                        sub_strip = sublinha.strip()
                        if not sub_strip:
                            continue
                        # Omitir linhas residuais de revogação
                        if any(sub_strip.lower().startswith(x) for x in ["(revogado", "(revogada", "revogado pela", "revogada pela"]):
                            continue
                        if sub_strip.startswith("§") or sub_strip.lower().startswith("parágrafo"):
                            md.append(f"> {sub_strip}\n")
                        elif any(sub_strip.startswith(f"{x} -") for x in ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]):
                            md.append(f"  - {sub_strip}")
                        else:
                            md.append(f"  {sub_strip}")
                    md.append("")
                else:
                    md.append(f"{disp.texto}\n")

                if disp.redacao_dada_por:
                    md.append(f"*_{disp.redacao_dada_por}_*\n")

            # Se houver anexos (ex: Lista de Serviços)
            if norma.anexos:
                md.append("\n### 📋 Anexos e Tabelas de Serviços / Alíquotas\n")
                for anexo in norma.anexos:
                    md.append("```text")
                    md.append(anexo[:15000])  # Limite para não estourar tamanho razoável
                    md.append("```\n")

        md.append("---")
        md.append(f"> *Documento consolidado gerado automaticamente pelo {rodape_esfera} de Legislação Tributária em Vigor.*")

        return "\n".join(md)

    @classmethod
    def save_markdown_file(
        cls,
        normas: List[NormaMunicipal],
        cidade: str,
        uf: str,
        output_dir: str = "output",
        somente_iss: bool = True,
        subfolder_uf: bool = True,
        esfera: str = "municipal",
        termo_filtro: Optional[str] = None,
        nome_arquivo: Optional[str] = None,
    ) -> str:
        """Salva o markdown consolidado no diretório especificado e retorna o caminho do arquivo."""
        esfera_norm = (esfera or "municipal").lower().strip()
        uf_upper = uf.upper().strip()

        if esfera_norm == "estadual":
            target_dir = os.path.join(output_dir, "ESTADUAL", uf_upper) if subfolder_uf else os.path.join(output_dir, "ESTADUAL")
            os.makedirs(target_dir, exist_ok=True)
            if nome_arquivo:
                filename = nome_arquivo
            elif termo_filtro:
                termo_slug = normalize_text(termo_filtro).replace(" ", "_")
                filename = f"{uf_upper.lower()}_{termo_slug}_Vigente.md"
            else:
                filename = f"{uf_upper.lower()}_Legislacao_Tributaria_Vigente.md"
        elif esfera_norm == "federal":
            target_dir = os.path.join(output_dir, "FEDERAL")
            os.makedirs(target_dir, exist_ok=True)
            if nome_arquivo:
                filename = nome_arquivo
            else:
                base_slug = normalize_text(cidade or "norma_federal").replace(" ", "_")
                base_slug = "".join(c for c in base_slug if c.isalnum() or c == "_").strip("_") or "norma_federal"
                filename = f"{base_slug[:70]}_Vigente.md"
        else:
            target_dir = os.path.join(output_dir, uf_upper) if subfolder_uf else output_dir
            os.makedirs(target_dir, exist_ok=True)
            if nome_arquivo:
                filename = nome_arquivo
            else:
                cidade_slug = cidade.lower().strip().replace(" ", "_")
                filename = f"{cidade_slug}_ISS_CTM_Vigente.md"

        filepath = os.path.join(target_dir, filename)

        content = cls.generate_markdown(
            normas,
            cidade,
            uf,
            somente_iss=somente_iss,
            esfera=esfera_norm,
            termo_filtro=termo_filtro,
        )
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        return os.path.abspath(filepath)
