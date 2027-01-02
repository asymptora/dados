# Asymptora: dados

[![ci](https://github.com/asymptora/dados/actions/workflows/ci.yml/badge.svg)](https://github.com/asymptora/dados/actions/workflows/ci.yml)

Séries públicas do setor elétrico brasileiro, com a origem, a qualidade e as revisões de cada valor
registradas. As do ONS e da CCEE são coletadas duas vezes por dia; as da ANEEL, uma vez por semana. Aqui
estão também o código que as coleta e os cálculos que aparecem no
[www.asymptora.com](https://www.asymptora.com).

**In English.** Open data series on the Brazilian power sector (prices, load, generation, wind and solar
curtailment, reservoirs, continuity of supply), collected twice a day from the system operator (ONS) and
the trading chamber (CCEE), and once a week from the regulator (ANEEL). Every source file is identified by
its SHA-256, every day carries a quality flag and every later revision by the source is logged. The code
that computes each published indicator is included. Documentation and column names are in Portuguese; there
is a [bilingual glossary](referencias/glossario/). To use the data, start with the
[guide in English](README.en.md).

Copyright (c) 2026 Higor Cazuza e Janaína Cazuza.

## Por que este repositório existe

Os dados do setor são públicos, mas três problemas atrapalham quem quer usá-los em pesquisa:

1. **A fonte muda o passado.** Em 23/12/2026, o ONS republicou o histórico dos cortes de geração. O total de
   2026 até 24/12 passou de 38,8 para 32,6 TWh, no mesmo campo. Quem tinha baixado antes ficou com outro
   número.
2. **O dado pode vir incompleto.** Um dia sem a geração nuclear parece um dia com pouca geração.
3. **O número publicado raramente vem com a conta.** Sem a fórmula, o recorte e a versão dos dados, outra
   pessoa não consegue refazer nem contestar o resultado.

A resposta é guardar a origem de cada arquivo, marcar o que veio com defeito, registrar cada mudança e
publicar o cálculo junto com o dado.

## Usar em cinco minutos

O repositório inteiro tem cerca de 160 MB. Para baixar uma série só, cerca de 6 MB:

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/asymptora/dados
cd dados
git sparse-checkout set series/ons/cortes-horario
```

Com Python e pandas, o corte eólico e solar por razão, em GWh:

```python
from pathlib import Path

import pandas as pd

pasta = Path("series/ons/cortes-horario/2026")
cortes = pd.concat(pd.read_csv(mes, comment="#") for mes in sorted(pasta.glob("*.csv")))
cortes["mes"] = cortes.instante.str[:7]
gwh = cortes.pivot_table(index="mes", columns="razao", values="energia_nao_gerada_final_mwh", aggfunc="sum") / 1000
print(gwh.loc["2026-09":"2026-11"].round(1))
```

```text
razao      CNF     ENE    REL
mes
2026-09  875.7  2772.8  133.9
2026-10  466.0  2845.3  451.5
2026-11   52.9  2418.6  341.0
```

O resultado é o da versão de 31/12/2026. ENE é sobra de energia; CNF e REL são limites da rede. O que cada
coluna significa está na [ficha da série](series/ons/cortes-horario/). Antes de comparar anos, leia lá a nota
sobre a mudança de regra em 01/08/2025.

## As séries

| Pasta | Série | Fonte | Desde |
|---|---|---|---|
| [`series/ons/cmo-horario/`](series/ons/cmo-horario/) | CMO horário por subsistema | `cmo-semi-horario` | 01/2020 |
| [`series/ons/carga-horaria/`](series/ons/carga-horaria/) | Carga horária por subsistema | `curva-carga` | 01/2020 |
| [`series/ons/geracao-horaria/`](series/ons/geracao-horaria/) | Geração horária por subsistema e fonte | `geracao-usina-2` | 04/2023 |
| [`series/ons/carga-liquida-horaria/`](series/ons/carga-liquida-horaria/) | Carga líquida e rampa por subsistema e no SIN | `curva-carga`, `geracao-usina-2` | 04/2023 |
| [`series/ons/cortes-usina-diario/`](series/ons/cortes-usina-diario/) | Cortes eólicos e solares por usina e dia | `restricao_coff_eolica_usi`, `restricao_coff_fotovoltaica` | 10/2021 |
| [`series/ons/cortes-horario/`](series/ons/cortes-horario/) | Cortes por subsistema, hora e razão | os mesmos | 10/2021 |
| [`series/ons/geracao-apurada-horaria/`](series/ons/geracao-apurada-horaria/) | Geração verificada das usinas eólicas e solares com apuração de restrição | os mesmos | 10/2021 |
| [`series/ons/ear-diario/`](series/ons/ear-diario/) | Energia armazenada diária por subsistema | `ear-diario-por-subsistema` | 01/2000 |
| [`series/ons/ena-diario/`](series/ons/ena-diario/) | Energia natural afluente diária por subsistema | `ena-diario-por-subsistema` | 01/2000 |
| [`series/ons/intercambio-horario/`](series/ons/intercambio-horario/) | Intercâmbio horário entre subsistemas | `intercambio-nacional` | 01/2023 |
| [`series/aneel/continuidade-uf/`](series/aneel/continuidade-uf/) | DEC e FEC por estado, apurados e limites, ponderados por consumidores | ANEEL, indicadores coletivos de continuidade | 2020 |
| [`series/aneel/gd-uf-fonte/`](series/aneel/gd-uf-fonte/) | Geração distribuída por estado e fonte, por mês de referência | ANEEL, relação de empreendimentos de GD | 2026 |
| [`series/ccee/pld-horario/`](series/ccee/pld-horario/) | PLD horário por submercado | CCEE, `pld_horario` | 01/2021 |

Cada série do ONS e da CCEE tem um CSV por mês, `AAAA/AAAA-MM.csv`; as da ANEEL
têm um por ano, `AAAA.csv`. A ficha de dados (`README.md` da pasta) traz a
fonte, a licença, as colunas e o método. Os horários são de Brasília (UTC-03:00).

A coluna `qualidade` diz se o dia está `completo`, `parcial` ou `suspeito`. O
motivo, e os dias sem dado, estão em [`qualidade/`](qualidade/).

O ano inteiro de cada série do ONS também sai em Parquet, com os mesmos valores,
como anexo da versão
[`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet),
com o nome `<serie>-AAAA.parquet`. Os anexos são trocados a cada coleta com dado
novo.

**Mudança de endereço, de coluna ou de método** está em [`CHANGELOG.md`](CHANGELOG.md).

## Como funciona

```mermaid
flowchart LR
    F["ONS, CCEE e ANEEL"] --> C["Coleta<br/>ONS e CCEE, duas vezes por dia<br/>ANEEL, uma vez por semana"]
    C --> O["Originais<br/>anexos mensais, com SHA-256"]
    C --> V{"Validação<br/>do esquema"}
    V -- "não passa" --> I["Issue aberta<br/>a série fica como estava"]
    V -- "passa" --> S["Séries<br/>um CSV por mês"]
    S --> Q["Qualidade<br/>o que veio com defeito"]
    S --> R["Revisões<br/>o que a fonte mudou"]
    S --> K["Indicadores<br/>cálculo em Python"]
    Q --> K
    K --> W["Painéis do site"]
    S --> N["Notebooks que refazem<br/>a conta por outro caminho"]
    W <-. "comparação" .-> N
```

Os notebooks ficam em [asymptora/metodos](https://github.com/asymptora/metodos) e não importam nada de
`indicadores/`. Se os dois caminhos divergem, há erro em um deles.

## O que protege o número

| O que pode dar errado | O que é feito | Onde ver |
|---|---|---|
| A fonte troca um arquivo antigo | Todos os arquivos, de qualquer ano, são comparados a cada coleta | [`revisoes/`](revisoes/), [`manifesto/`](manifesto/) |
| O dia vem sem uma parcela ou com um valor impossível | O valor é publicado como veio, com a marca `parcial` ou `suspeito` | [`qualidade/`](qualidade/) |
| A fonte muda uma coluna ou um código | O conjunto para, a última versão boa fica, e abre-se uma issue | [`docs/coleta.md`](docs/coleta.md) |
| A conta tem um erro de programação | Testes em cada mudança, e o outro autor refaz o número sem usar o código | [`docs/notas/`](docs/notas/) |
| A conta está certa, e o método é ruim | Cada nota compara alternativas e diz os limites | [`docs/notas/parcela-cortada.md`](docs/notas/parcela-cortada.md) |
| A página de um dia muda sem ninguém ver | Cada dia fechado é um arquivo com versões, que dizem o que mudou | [`dias/`](dias/) |

## Decisões e motivos

As principais escolhas, com as alternativas e o custo de cada uma, estão em
[`docs/decisoes.md`](docs/decisoes.md). Três delas explicam a forma do repositório:

- **O valor da fonte nunca é corrigido.** Quem corrige em silêncio cria um dado que não existe em lugar
  nenhum. Aqui o defeito é marcado, e a troca, quando a conta precisa dela, é feita no cálculo e documentada.
- **O git guarda as séries, e não os originais.** Os arquivos por usina têm dezenas de MB por mês e são
  republicados todo dia. Eles vão para os anexos mensais, com o SHA-256 no manifesto.
- **O cálculo é público e separado do site.** A página só formata e desenha. Quem quer conferir um número
  encontra a conta em Python, com os testes.

## Limites

- As séries são agregadas por subsistema, estado ou usina. Não há dado de consumidor, de contrato nem de
  empresa distribuidora.
- O corte de geração é uma estimativa do ONS, e não uma medição. O erro dela foi medido em
  [`docs/notas/parcela-cortada.md`](docs/notas/parcela-cortada.md).
- Os valores mais recentes ainda mudam. O ONS costuma aumentar o corte de um dia depois da primeira
  publicação.
- A primeira publicação de cada valor só é conhecida dos dias de operação de 19/12/2026 em diante. Antes
  disso, a série tem o que a fonte mostrava quando o histórico foi baixado.
- O PLD é conferido contra o piso e o teto do ano, mas as revisões da CCEE não entram em `revisoes/`.

A descrição completa do conjunto, com o que ele permite e o que não permite concluir, está na
[ficha do conjunto](docs/ficha-do-conjunto.md).

## Refazer e testar

Precisa de Python 3.12.

```bash
python3.12 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.txt -r requirements-testes.txt -r requirements-indicadores.txt
.venv/bin/pip install --require-hashes -r deposito/requirements.txt
.venv/bin/python -m unittest discover -s testes -t .      # todos os testes
.venv/bin/python -m indicadores montar --destino paginas  # os números dos painéis
```

Os testes não usam a rede. Os demais comandos, inclusive os da coleta, estão em
[`docs/coleta.md`](docs/coleta.md).

## Onde está cada coisa

| Pasta | O que tem |
|---|---|
| [`series/`](series/) | Os dados, com uma ficha por série |
| [`qualidade/`](qualidade/), [`revisoes/`](revisoes/) | O que veio com defeito e o que a fonte mudou |
| [`dias/`](dias/) | Um arquivo por dia fechado, com versões |
| [`manifesto/`](manifesto/), [`estado/`](estado/) | Origem de cada arquivo e situação da coleta |
| [`referencias/`](referencias/) | Limites do PLD, com o ato da ANEEL, e o glossário |
| [`metadados/`](metadados/) | A descrição das séries para programas, no padrão Open Energy Metadata, e o glossário como vocabulário SKOS |
| `coletor/` | Baixa, valida, agrega e grava |
| `indicadores/` | Calcula o que os painéis mostram |
| [`esquemas/`](esquemas/) | O formato dos arquivos de página, em JSON Schema |
| `testes/` | Testes da coleta, dos cálculos e dos esquemas |
| [`docs/`](docs/) | Método, decisões, operação e notas técnicas |

## Citar

Os autores, o título e a versão estão em [`CITATION.cff`](CITATION.cff), que o GitHub lê em
"Cite this repository". Cada versão (`AAAA.MM`) é um depósito no Zenodo, na comunidade
[Asymptora](https://zenodo.org/communities/asymptora), com DOI próprio; as publicadas estão em
[`deposito/versoes.json`](deposito/versoes.json). Cite também a fonte original de cada série.

Entre uma versão e outra, o commit identifica os dados: é ele que as páginas do site e os
[notebooks](https://github.com/asymptora/metodos) declaram.

## Licenças

O código é MIT. Os dados não: cada pasta tem a sua licença, e cada arquivo de
dados traz a licença e a atribuição dentro dele (linhas de comentário no topo
do CSV, metadados chave-valor no Parquet).

| Pasta | Conteúdo | Licença |
|---|---|---|
| `coletor/`, `indicadores/`, `deposito/`, `testes/`, `.github/` | Código dos coletores, dos cálculos, do depósito e da automação | MIT (`LICENSE`) |
| `series/ons/` (exceto `carga-liquida-horaria/`) | Séries do ONS agregadas por subsistema e hora (ou dia) e cortes por usina e dia | A da fonte: Creative Commons Atribuição (CC BY), ONS |
| `series/ons/carga-liquida-horaria/` | Série própria, calculada a partir de dados do ONS | CC BY 4.0, Asymptora, com atribuição ao ONS |
| `series/ccee/pld-horario/` | PLD horário por submercado, sem transformação | A da fonte: CC BY 4.0, CCEE |
| `manifesto/`, `estado/` | Registro dos arquivos da fonte e estado da coleta | CC BY 4.0, Asymptora |
| `referencias/` | Limites do PLD por ano, com o ato da ANEEL, e glossário em português e inglês | CC BY 4.0, Asymptora |
| `metadados/` | Descrição das séries e vocabulário, gerados das fichas e do glossário | CC0 1.0 (`oemetadata.json`) e CC BY 4.0, Asymptora (`glossario.jsonld`) |
| `esquemas/externos/` | Esquema do Open Energy Metadata, sem mudança | MIT, do projeto de origem |
| `revisoes/` | O que a fonte mudou depois de publicado | CC BY 4.0, Asymptora, com atribuição ao ONS |
| `qualidade/` | Dias em que a fonte publicou dado ausente, parcial ou suspeito | CC BY 4.0, Asymptora, com atribuição ao ONS e à CCEE |
| `dias/` | Um arquivo por dia fechado, com versões | CC BY 4.0, Asymptora, com atribuição ao ONS e à CCEE |
| Anexos das releases `dados-AAAA-MM` | Arquivos originais da fonte | A da fonte, em [`docs/LICENCAS-DOS-ORIGINAIS.md`](docs/LICENCAS-DOS-ORIGINAIS.md) |

As séries derivadas de dados da ANEEL (`series/aneel/`) são publicadas sob a
Open Database License (ODbL) 1.0, com atribuição à ANEEL; a licença está no topo
de cada arquivo. Só agregados por estado: nenhuma distribuidora, pessoa ou
empreendimento é identificado.

## Dados pessoais e pedido de retirada

As séries só trazem agregados. Os originais são cópias do que a fonte publicou e
podem conter dado pessoal, como o CPF no nome empresarial de um microempreendedor
individual. Eles são guardados para que cada número possa ser refeito e conferido.

Quem encontrar um dado pessoal seu nesses arquivos pode pedir a retirada pelo
e-mail higor@asymptora.com, dizendo o nome do arquivo e o que quer retirar, sem
enviar documento. Se o pedido proceder, o anexo sai da versão pública, e o
registro guarda o SHA-256 e a data da retirada. As séries não mudam. A correção na
origem precisa ser pedida à própria fonte.

## Contribuir

Achou um número errado? Abra uma [issue](https://github.com/asymptora/dados/issues) com o arquivo, a data e o
valor esperado. As regras de commit, pull request, código, dados e método estão em
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Autores

| Autor | Responde por |
|---|---|
| [Higor Cazuza](https://www.asymptora.com/higor/) | Coleta, formato dos dados, preço e hidrologia |
| [Janaína Cazuza](https://www.asymptora.com/janaina/) | Operação, rede, armazenamento e distribuição |

Um confere o cálculo do outro antes de publicar. É conferência interna, e não revisão por pares.
Contato: contact@asymptora.com.
