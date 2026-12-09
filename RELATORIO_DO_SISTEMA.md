# Relatório Técnico: Extrator Municipal de Legislação Tributária (CTM & ISS/ISSQN)

Este documento descreve detalhadamente a arquitetura, funcionalidades, pipeline de execução e modos de uso do sistema **Extrator Municipal**.

---

## 1. Visão Geral e Propósito

No Brasil, cada município possui autonomia tributária, resultando em mais de 5.500 legislações com regras, alíquotas, regimes e formatações próprias, distribuídas por portais heterogêneos (LeisMunicipais, portais institucionais de prefeituras, câmaras municipais, diários oficiais e arquivos PDF).

O **Extrator Municipal** é um robô de automação, *web scraping* e mineração textual desenvolvido em Python com o objetivo de:
1. **Localizar e extrair** automaticamente o Código Tributário Municipal (CTM) e normas de ISS/ISSQN de qualquer município do país;
2. **Aplicar filtro estrito de vigência**, expurgando trechos, artigos e parágrafos revogados e preservando a redação consolidada em vigor;
3. **Classificar tematicamente** os dispositivos de ISS/ISSQN (fato gerador, alíquota, base de cálculo, etc.);
4. **Exportar a legislação consolidada** em arquivos estruturados em Markdown e compilar planilhas de manifesto analítico em CSV.

---

## 2. Pipeline de Processamento

```
[Município / UF] 
       │
       ▼
 1. Descoberta & Extração (Scrapers)
       ├─ Mirror / Portais Consolidados (LeisMunicipais, etc.)
       ├─ Buscador Web Inteligente (DuckDuckGo / Motores)
       └─ Extrator de Documentos (HTML institucional e PDFs)
       │
       ▼
 2. Parser Jurídico & Limpeza (law_parser.py)
       ├─ Expurgamento de texto revogado (tags <s>, <strike>, <del> e classes CSS)
       └─ Estruturação hierárquica (Caput, Parágrafos, Incisos, Alíneas)
       │
       ▼
 3. Filtragem Semântica de ISS/ISSQN (iss_filter.py)
       ├─ Identificação das 8 variantes de grafia do tributo
       └─ Classificação temática por badges (Fato Gerador, Alíquotas, Base de Cálculo, etc.)
       │
       ▼
 4. Persistência & Exportação
       ├─ Markdown individual: output/{UF}/{cidade}_ISS_CTM_Vigente.md
       ├─ Banco de dados SQLite de controle: extrator_ctm/data/extracao_brasil.sqlite
       └─ Manifesto consolidado em CSV: output/MANIFESTO_BRASIL_ISS_CTM.csv
```

---

## 3. Módulos e Arquitetura

O sistema está estruturado no pacote `extrator_ctm/`:

### 3.1. Motores de Raspagem (`extrator_ctm/scrapers/`)
* **`mirror_scraper.py`**: Consulta acervos compilados de legislação municipal (como a base compilada do LeisMunicipais), buscando leis com texto já consolidado.
* **`official_scraper.py` / `portal_resolver.py`**: Conecta a portais de câmaras e prefeituras, tratando diferentes encodings (*UTF-8, Latin-1, ISO-8859-1*).
* **`pdf_scraper.py`**: Extrai texto de normas publicadas exclusivamente em PDF via `pypdf`.
* **`searcher.py`**: Motor de busca web dinâmico para descobrir URLs e links legislativos quando não há correspondência imediata na base espelho.

### 3.2. Análise Jurídica e Filtros (`extrator_ctm/parsers/`)
* **`law_parser.py`**: Reconhece a estrutura legislativa (Artigos, Parágrafos, Incisos e Alíneas). Identifica e expurga trechos tachados (`<s>`, `<strike>`, `<del>`) e revogados, retendo as alterações trazidas por leis modificadoras (*"Redação dada pela Lei..."*).
* **`iss_filter.py`**: Mapeia as 8 variantes ortográficas do tributo e atribui tags temáticas:
  * 🎯 **Fato Gerador e Incidência**
  * 📊 **Alíquotas e Fixação**
  * 💰 **Base de Cálculo e Deduções**
  * 👥 **Sujeito Passivo e Responsabilidade Tributária / Retenção**
  * 📍 **Local da Prestação do Serviço**
  * 📋 **Lista de Serviços (LC 116/2003)**
  * ⚖️ **Isenções, Imunidades e Benefícios**

### 3.3. Orquestração e Concorrência Nacional (`extrator_ctm/engine.py`)
* **Base IBGE e SQLite (`extracao_brasil.sqlite`)**: Gerencia o ciclo de vida dos 5.571 municípios mapeados a partir de `municipios_ibge.json`.
* **Estados de Processamento**: `pendente`, `sucesso`, `sem_norma`, `erro`.
* **Mecanismo de Checkpoint (Tolerância a Falhas)**: Permite pausar e retomar execuções sem perder progresso ou reprocessar municípios já concluídos.
* **Execução Paralela**: Suporte a *multi-threading* configurável (ex.: 10 a 15 *workers* paralelos).

### 3.4. Exportação e Resultados
* **`markdown_exporter.py`**: Gera arquivos Markdown (`.md`) formatados com cabeçalho de metadados, contagem de ocorrências das variantes e a legislação estruturada com *badges* temáticos.
* **`extrair_manifesto_csv.py`**: Compila todos os arquivos gerados em uma planilha CSV analítica unificada (`MANIFESTO_BRASIL_ISS_CTM.csv`).

---

## 4. Modos de Uso (CLI)

O arquivo `main.py` disponibiliza comandos para diferentes cenários operacionais:

| Cenário | Comando |
| :--- | :--- |
| **Consulta Individual** | `python main.py --cidade "Curitiba" --uf PR` |
| **Lote por Arquivo** | `python main.py --arquivo cidades_exemplo.txt` |
| **Estado Inteiro** | `python main.py --uf SC --workers 10` |
| **Brasil Inteiro (5.571 municípios)** | `python main.py --brasil --workers 15` |
| **Painel de Progresso / Auditoria** | `python main.py --status` |

---

## 5. Resumo de Valor

O **Extrator Municipal** atua como uma solução completa de **auditoria e captura de inteligência fiscal municipal**, transformando um ecossistema fragmentado de milhares de portais em uma base de dados centralizada, estruturada e atualizada de legislação de ISS e CTM em vigor no Brasil.
