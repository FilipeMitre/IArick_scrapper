# 🏛️ Extrator de Legislação Tributária em Vigor (Municipal, Estadual e Federal)

Script/robô de extração em Python desenvolvido para consultar, validar e extrair legislação tributária estritamente **EM VIGOR** nas três esferas:
- **Municipal**: Código Tributário Municipal (CTM) e dispositivos de **ISS / ISSQN**
- **Estadual**: Código Tributário Estadual (CTE), **ICMS**, **IPVA**, **ITCMD**
- **Federal**: **CTN**, Constituição (Sistema Tributário Nacional), **LC 116/2003**, **LC 87/1996**, **LC 123/2006**, **LC 214/2025 (IBS/CBS)**, **IR**, **IPI**, **PIS/COFINS**, **CSLL**, **IOF** e demais normas federais.

---

## 🎯 Principais Recursos

1. **Varredura Universal de Variantes do Imposto**:
   O extrator reconhece e mapeia todas as 8 formas de grafia solicitadas:
   - `ISS`
   - `ISSQN`
   - `Imposto sobre Serviços de Qualquer Natureza`
   - `Imposto sobre Serviços`
   - `Imposto sobre Serviço`
   - `Imposto sobre Servicos de Qualquer Natureza`
   - `Imposto sobre Servicos`
   - `Imposto sobre Servico`

2. **Filtro Rigoroso de Vigência**:
   - Expurgamento automático de redações anteriores, parágrafos e artigos revogados (`<s>`, `<strike>`, `<del>`, classes de revogação).
   - Preservação estrita do texto consolidado / compilado (`Redação dada pela Lei...`, `Acrescido pela Lei...`).

3. **Arquitetura CTM + Legislação Específica**:
   - Detecta e processa tanto cidades onde o CTM é unificado (ex: Curitiba - LC 40/2001), quanto cidades onde coexistem o CTM geral e leis/decretos específicos de ISSQN (ex: Joinville - Lei 1.715/79 + LC 155/2003, Campinas - Lei 5.626/85 + Lei 12.392/2005).

4. **Saída em Markdown Estruturado**:
   - Cabeçalho com metadados e data da extração.
   - Tabela de estatísticas das variantes identificadas.
   - Classificação temática por badges (`Fato Gerador`, `Alíquotas`, `Base de Cálculo`, `Sujeito Passivo / Retenção`, `Local da Prestação`, `Lista de Serviços`, etc.).
   - Artigos com formatação hierárquica (Caput, Parágrafos, Incisos e Alíneas).

---

## 📁 Estrutura do Projeto

```text
Extrator Municipal/
├── extrator_ctm/
│   ├── config.py              # Termos variantes, regex de busca e headers
│   ├── searcher.py            # Motor de busca web para portais municipais e diários
│   ├── scrapers/
│   │   ├── base_scraper.py    # Cliente HTTP com auto-detecção de charset
│   │   ├── mirror_scraper.py  # Acesso direto a CTM e leis consolidadas
│   │   ├── official_scraper.py# Raspador de portais institucionais e links diretos
│   │   └── pdf_scraper.py     # Extrator de PDFs normativos (pypdf)
│   ├── parsers/
│   │   ├── law_parser.py      # Parser de hierarquia legislativa e expurgo de revogações
│   │   └── iss_filter.py      # Filtro semântico e estatísticas de variantes
│   └── exporters/
│       └── markdown_exporter.py # Gerador de relatórios Markdown estruturados
├── output/                    # Diretório onde os Markdowns são salvos
├── cidades_exemplo.txt        # Exemplo para extração em lote
├── main.py                    # CLI principal (interativo ou linha de comando)
├── requirements.txt           # Dependências Python
└── README.md                  # Documentação completa
```

---

## 🚀 Como Executar

### 1. Instalação das Dependências

```bash
pip install -r requirements.txt
```

### 2. Execução Nacional Completa (Todos os 5.571 Municípios do Brasil)

Para rodar a automação no **Brasil inteiro** de forma concorrente:

```bash
# Executa os 5.571 municípios com 15 threads paralelas (padrão de threads: 10)
python main.py --brasil --workers 15
```

> [!TIP]
> **Tolerância a Falhas e Retomada Automática (Checkpoint):**
> O progresso de cada município é gravado em um banco de dados local SQLite (`extrator_ctm/data/extracao_brasil.sqlite`). Se você interromper a execução (`Ctrl + C`) ou reiniciar o computador, basta executar `python main.py --brasil` novamente e o robô **continuará exatamente de onde parou**, sem reprocessar municípios já concluídos!

### 3. Execução por Estado / UF Inteiro

Você também pode processar todos os municípios de uma unidade federativa específica:

```bash
# Todos os 295 municípios de Santa Catarina
python main.py --uf SC --workers 10

# Todos os 399 municípios do Paraná
python main.py --uf PR --workers 10

# Todos os 645 municípios de São Paulo
python main.py --uf SP --workers 15

# Todos os 853 municípios de Minas Gerais
python main.py --uf MG --workers 15
```

### 4. Visualizar Painel de Progresso e Status Nacional

Para verificar a cobertura atual do censo de municípios extraídos:

```bash
python main.py --status
```

### 5. Exportar Relatório Consolidado (Manifesto em Planilha)

Gera uma planilha CSV (`output/MANIFESTO_BRASIL_ISS_CTM.csv`) contendo todos os 5.571 municípios, status da extração, quantidade de artigos de ISS vigentes e caminho do arquivo:

```bash
python main.py --manifesto
```

### 6. Modo Interativo (Seleção de Esfera no Início)

```bash
python main.py
```

Logo no início da execução interativa, o sistema solicita a escolha da **esfera**:
1. **Municipal** (CTM e ISS/ISSQN)
2. **Estadual** (CTE, ICMS, IPVA, ITCMD)
3. **Federal** (CTN, Leis Complementares, PIS/COFINS, IR, IPI, IBS/CBS)

### 7. Execução por Linha de Comando nas Esferas Estadual e Federal

```bash
# Esfera Estadual: UF específica ou todas as 27 UFs
python main.py --esfera estadual --uf SC
python main.py --esfera estadual --uf SP --termo ICMS
python main.py --esfera estadual --todos --workers 8
python main.py --esfera estadual --status

# Esfera Federal: norma específica, busca ou catálogo completo
python main.py --esfera federal --termo CTN
python main.py --esfera federal --termo "LC 116"
python main.py --esfera federal --todos --workers 6
python main.py --esfera federal --status
```

### 8. Extração de Município Individual ou Lote Específico

```bash
# Município individual
python main.py --cidade "Curitiba" --uf "PR"

# Lista personalizada a partir de arquivo texto
python main.py --batch cidades_exemplo.txt
```

---

## 📄 Arquivos Gerados

Os arquivos são salvos na pasta `output/` organizados por esfera:
- **Municipal**: `output/<UF>/<municipio>_ISS_CTM_Vigente.md`
- **Estadual**: `output/ESTADUAL/<UF>/<uf>_Legislacao_Tributaria_Vigente.md`
- **Federal**: `output/FEDERAL/<codigo_ou_norma>_Vigente.md`
