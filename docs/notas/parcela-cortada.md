# Parcela cortada e volume de cortes

Nota de 27/12/2026. Dados de 24/11 a 23/12/2026 (30 dias), dos arquivos do ONS
de novembro e dezembro guardados na release `dados-2026-12`.

Situação: conta e troca do campo do volume de cortes aprovadas por Janaína Cazuza e
por Higor Cazuza em 27/12/2026. Higor Cazuza conferiu os números com código próprio.
As séries trazem os dois campos, o anterior e o final. A troca vale para o site novo,
e nenhum número desta nota está no ar.

A série longa usa a regra atual em todo o período, escolha dos dois autores em
27/12/2026. Até 31/07/2025 e em 09/2026, o número é calculado pela Asymptora. Janaína
Cazuza conferiu os números com código próprio.

## A pergunta

De toda a energia que as usinas eólicas e solares poderiam ter gerado, que
parcela deixou de ser gerada por restrição de operação?

## A conta

```text
parcela = corte / (corte + geração verificada das mesmas usinas)

corte   = soma de GNRaf × 0,5 h, nas meias horas com razão de restrição
geração = soma de val_geracao × 0,5 h, em todas as meias horas
GNRaf   = max(geração de referência final - geração verificada, 0)
```

- **GNRaf** é o campo `val_geracaonaorealizadaapuradafinal`, a geração não
  realizada apurada final, em MWmed. O volume de cortes, em MWh, usa o mesmo
  campo.
- A soma vem antes da divisão. A média das parcelas de cada hora ou de cada
  usina responde a outra pergunta.
- O denominador inclui as horas sem corte, porque a pergunta é sobre toda a
  energia do período.
- O numerador e o denominador têm as mesmas usinas: as que o ONS apura, de
  Tipo I, II-B e II-C.
- PAR, a restrição do parecer de acesso, não aparece na janela. O ONS a tira da
  geração de referência final.

É a razão de corte da literatura: energia cortada dividida pela soma da gerada
com a cortada (Yasuda e outros, 2022, equações 2, 4 e 6, para eólica, solar e as
duas juntas).

## De onde vem a geração de referência final

A rotina RO-AO.BR.13 do ONS, revisão 09, define o cálculo por meia hora, no item
5.2.2.10:

1. parte do menor valor entre a geração de referência e a disponibilidade
   eletromecânica;
2. se a usina gerou abaixo do limite pedido, além da tolerância, desconta
   `geração limitada - geração verificada`. Essa parte não foi pedida pelo ONS;
3. se o resultado for negativo, vale zero.

A geração de referência é uma estimativa. Na eólica, sai da curva de potência
por velocidade do vento (item 4.10); na solar, da função de potência por
irradiância (item 4.11).

A tolerância tem duas redações na mesma rotina. O item 4.13 diz 5% ou 5 MW, "o
que for menor"; o item 5.2.1.2 diz "o que ocorrer primeiro". Os dados seguem a
primeira. Com o menor dos dois limites, a regra dá a referência final publicada em
99,95% das meias horas; com o maior, em 85,0%. A conta aplica o item 5.2.2.10 a
cada linha com referência final e aceita diferença de até 0,01 MWmed.

## Por que o campo final

O campo que as séries usam hoje, `val_geracaonaorealizadaapurada` (GNRa), é
`max(geração de referência - geração verificada, 0)`. Ele conta como corte duas
coisas que não são restrição do ONS:

| O que sai do GNRa para o GNRaf | GWh |
|---|---:|
| GNRa | 2.889,6 |
| Referência acima da disponibilidade: a usina não tinha máquina para gerar | -99,1 |
| Geração abaixo do limite pedido, além da tolerância | -263,8 |
| GNRaf | 2.526,7 |

Uma medida de corte por restrição não deve incluir nenhuma das duas.

## Resultado na janela

| Submercado | Corte (GNRaf), GWh | Geração das usinas apuradas, GWh | Parcela |
|---|---:|---:|---:|
| SE | 426,3 | 2.048,9 | 17,2% |
| S | 40,6 | 344,4 | 10,6% |
| NE | 2.042,4 | 11.468,9 | 15,1% |
| N | 17,5 | 219,6 | 7,4% |
| SIN | 2.526,7 | 14.081,7 | 15,2% |

| Fonte | Corte (GNRaf), GWh | Geração, GWh | Parcela |
|---|---:|---:|---:|
| Eólica | 1.587,8 | 9.942,3 | 13,8% |
| Solar | 938,9 | 4.139,5 | 18,5% |

| Fonte e razão | GNRa, GWh | GNRaf, GWh |
|---|---:|---:|
| Eólica, ENE | 1.538,5 | 1.286,2 |
| Eólica, REL | 172,5 | 158,8 |
| Eólica, CNF | 164,3 | 142,8 |
| Solar, ENE | 945,9 | 876,1 |
| Solar, REL | 49,4 | 45,8 |
| Solar, CNF | 19,0 | 17,1 |

## Alternativas comparadas

Parcela, em %, nos mesmos 30 dias:

| Corte | Geração no denominador | SE | S | NE | N | SIN |
|---|---|---:|---:|---:|---:|---:|
| GNRa | toda a eólica e a solar | 17,65 | 16,57 | 16,45 | 10,31 | 16,55 |
| GNRa | usinas apuradas | 18,27 | 17,08 | 16,92 | 10,34 | 17,03 |
| GNRa com teto na disponibilidade | usinas apuradas | 18,03 | 13,36 | 16,51 | 8,17 | 16,54 |
| **GNRaf** | **usinas apuradas** | **17,22** | **10,55** | **15,12** | **7,37** | **15,21** |
| GNRaf | toda a eólica e a solar | 16,63 | 10,21 | 14,69 | 7,35 | 14,77 |

"Toda a eólica e a solar" é a `geracao-horaria`, sem a MMGD: 14.575,3 GWh. As
usinas apuradas somam 96,6% dela. Com toda a geração no denominador, entram
usinas cujo corte ninguém mede, e a parcela fica menor sem que o corte tenha
diminuído.

## Conferências

Base: 342.192 linhas de meia hora, de 153 usinas ou conjuntos eólicos e 86
solares, sem linha repetida; 128.348 linhas com razão de restrição.

- **As fórmulas valem em todas as linhas.** GNRa refeito em 128.348 linhas e
  GNRaf em 125.956, com diferença abaixo de 0,000001 MWmed.
- **GNRaf vazio.** Em 2.392 linhas (1,9%) o campo não vem preenchido. Nelas, o
  GNRa também soma zero.
- **A regra do item 5.2.2.10 explica o dado.** A referência final é o menor
  valor entre referência e disponibilidade em 54,9% das linhas, e esse valor com
  o desconto em 45,1%. Em 28 linhas (0,02%) não é nenhum dos dois; a diferença até
  o mais próximo soma 0,21 GWh.
- **A tolerância decide certo entre os dois.** Com o menor limite, 60 linhas
  (0,05%) saem diferentes do publicado, contadas as 28 acima. A diferença soma
  0,91 GWh, 0,04% do GNRaf.
- **Segundo caminho.** Refeita só com a referência, a disponibilidade, o limite e
  a geração verificada, a parcela é 17,22 (SE), 10,55 (S), 15,11 (NE), 7,37 (N) e
  15,21 (SIN).
- **Mesma base das séries.** O GNRa dos arquivos soma 2.889,6 GWh, igual a
  `cortes-horario` na janela.

## Quanto a estimativa erra

Nas meias horas sem restrição, a usina gera o que pode, e a referência deveria
ser igual à geração verificada. Foram 127.919 linhas da eólica e 85.925 da solar.

| Fonte | Diferença total | Diferença absoluta média | Corte aparente, sem haver corte |
|---|---:|---:|---:|
| Eólica | +6,8% | 16,6% | 10,5% |
| Solar | -3,7% | 12,7% | 4,3% |

As duas primeiras colunas são em relação à geração verificada. A última é uma
parcela, com a mesma conta desta nota: `corte / (corte + geração verificada)`, em
que o corte é `max(referência - verificada, 0)` onde não houve restrição. Como só
as diferenças positivas são somadas, o erro da estimativa vira corte. Dividido só
pela geração, dá 11,7% na eólica e 4,5% na solar.

Referência dividida pela geração verificada, sem restrição:

| Fonte | SE | S | NE | N |
|---|---:|---:|---:|---:|
| Eólica | 1,038 | 1,457 | 1,049 | 1,134 |
| Solar | 0,943 | | 0,986 | |

No Sul, a referência da eólica passa 46% da geração mesmo sem restrição. É o
submercado com o número menos confiável.

Sensibilidade: a parcela com o menor valor entre referência e disponibilidade
corrigido pelo erro medido sem restrição.

| Correção | SE | S | NE | N | SIN |
|---|---:|---:|---:|---:|---:|
| Nenhuma | 17,2 | 10,6 | 15,1 | 7,4 | 15,2 |
| Por fonte e submercado | 19,8 | 7,2 | 14,7 | 6,0 | 15,2 |
| Por usina | 19,5 | 7,5 | 15,1 | 6,0 | 15,5 |
| Por fonte, submercado e nível de geração | 17,9 | 7,2 | 14,4 | 6,0 | 14,6 |

O SIN fica entre 14,6% e 15,5%. A ordem entre SE e NE se mantém, e o valor do Sul
muda em até um terço. A faixa não é um intervalo de confiança: ela supõe que o
erro durante a restrição é o mesmo de fora dela, o que não dá para medir.

O nível é o decil do menor valor entre referência e disponibilidade, sobre o
maior dele na janela, em cada usina.

## Como publicar

- Número inteiro, com a etiqueta "Calculado": 15% no SIN.
- Ao lado do número, que a geração de referência é uma estimativa do ONS.
- Sem classificação de submercados.
- Com a janela escrita. Entre 01/11 e 19/12, a parcela semanal foi de 15,2% a
  32,3% no SE, de 11,7% a 20,3% no NE, de 8,4% a 18,6% no S e de 5,3% a 11,6% no
  N.
- O volume e a parcela trocam de campo juntos. Um com GNRa e outro com GNRaf não
  se dividem.

## O histórico: a regra mudou em 01/08/2025

Os campos de referência final e de GNRaf existem nos 96 arquivos mensais, desde
10/2021 na eólica e 04/2024 na solar, para REL, CNF e ENE. O ONS os preencheu
também para trás, mas com a regra de cada época:

| Período | A usina gerou abaixo do limite, além da tolerância | Linhas explicadas, por mês |
|---|---|---|
| Até 31/07/2025 | A referência final é zero, e a meia hora não conta como corte | 99,1% a 100% |
| Desde 01/08/2025 | A referência final perde só `geração limitada - geração verificada` | 99,6% a 100%, fora 09/2026 |

- A quebra é exata: 01/08/2025 já segue a regra nova, nas duas fontes. Não há
  quebra em 18/06/2026.
- É o que dizem os documentos. Na revisão 07, de 12/05/2025, a usina nessa situação não
  faz jus à apuração (5.2.1.2), e a referência final é zero. O motivo da revisão 08, de
  01/08/2025, registra a troca do cálculo nos itens 5.2.2.10 e 5.2.2.11. A revisão 09, de
  18/06/2026, não lista mudança nesses itens.
- **Efeito.** De 10/2021 a 07/2025, o GNRaf publicado da eólica soma 13.452 GWh. Com
  a regra de hoje seriam 15.861 GWh: o publicado fica 15% abaixo. Na solar, de
  04/2024 a 07/2025, 3.630 contra 4.243 GWh, 14% abaixo.
- **09/2026.** Parte das linhas foi publicada sem o teto da disponibilidade: a regra
  explica 98,6% das linhas da eólica e 80,5% da solar, e 99,9% das duas quando se
  aceita a referência sem esse teto. Na solar, são 1.283 GWh publicados contra 997
  pela regra. Falta saber se o ONS vai corrigir.

## A série longa: a regra atual em todo o período

Somar o GNRaf publicado dos dois lados de 01/08/2025 mistura duas regras, e parte da
alta de 2025 seria só a troca. A coluna `energia_nao_gerada_regra_atual_mwh` tira
essa diferença:

| Período | De onde vem |
|---|---|
| Até 31/07/2025 | Calculado pela Asymptora: o item 5.2.2.10 da revisão 09 aplicado a cada meia hora, com a referência, a disponibilidade, o limite e a geração publicados pelo ONS |
| Desde 01/08/2025, menos 09/2026 | O GNRaf do ONS, sem mudança |
| 09/2026 | Calculado pela Asymptora, com a mesma regra |

```text
base  = min(geração de referência, disponibilidade)
falta = geração limitada - geração verificada
se falta > min(5% da geração limitada, 5 MW):  base = base - falta
energia = max(base - geração verificada, 0) × 0,5 h
```

Desde 01/08/2025 a regra já é a do ONS. Refazer a conta mudaria o mês em até 0,1%, e a
coluna repete o valor publicado. A exceção é 09/2026, em que parte das linhas saiu sem o
teto da disponibilidade:

| 09/2026, GWh | Publicado pelo ONS | Pela regra |
|---|---:|---:|
| Eólica | 2.499,1 | 2.485,5 |
| Solar | 1.283,4 | 997,4 |

Nos outros meses, de 08/2025 a 12/2026, o ONS aplicou o teto em 99,9% das linhas em que
ele pesa, e em todas as que têm disponibilidade menor que a geração. A exceção é o mês, e
não o tipo de linha. Por isso a série usa a regra também em 09/2026, por decisão dos dois
autores. O valor do ONS continua em `energia_nao_gerada_final_mwh`. A causa não é
conhecida; se o ONS corrigir o mês, a coluna volta a repetir o valor dele.

### Quanto muda

Energia em GWh, com a parcela `corte / (corte + geração das usinas apuradas)` entre
parênteses:

| Fonte e ano | GNRa | GNRaf publicado | Regra atual |
|---|---:|---:|---:|
| Eólica, 2021 (desde outubro) | 22,9 (0,13%) | 12,6 (0,07%) | 15,8 (0,09%) |
| Eólica, 2022 | 303,2 (0,39%) | 165,1 (0,21%) | 203,2 (0,26%) |
| Eólica, 2023 | 2.815,9 (3,00%) | 1.653,6 (1,78%) | 1.972,9 (2,12%) |
| Eólica, 2024 | 8.041,4 (7,28%) | 5.292,2 (4,92%) | 6.197,5 (5,71%) |
| Eólica, 2025 | 22.505,5 (16,86%) | 18.379,5 (14,21%) | 19.522,2 (14,96%) |
| Eólica, 2026 (até 25/12) | 22.962,6 (18,16%) | 19.943,2 (16,16%) | 19.929,6 (16,15%) |
| Solar, 2024 (desde abril) | 2.031,4 (8,80%) | 1.448,1 (6,44%) | 1.740,9 (7,64%) |
| Solar, 2025 | 6.016,0 (15,97%) | 5.158,4 (14,01%) | 5.478,5 (14,75%) |
| Solar, 2026 (até 25/12) | 9.737,1 (20,35%) | 9.094,8 (19,26%) | 8.808,8 (18,77%) |

As somas do GNRaf são dos arquivos do ONS. Na série, a energia final da solar em 2024
soma 1.419,1 GWh, porque a coluna fica vazia nas horas em que falta uma parcela.

O volume e a parcela da janela desta nota não mudam: 2.526,7 GWh e 15,21% no SIN.

### Por que a conta é confiável

- **Refaz o que o ONS publica com a regra atual.** De 08/2025 a 12/2026, fora 09/2026,
  a conta dá o GNRaf publicado em 99,96% das 1.953.275 linhas, e o total de cada mês
  difere até 0,1%.
- **Antes, só a regra trocada difere.** Até 07/2025, onde a usina gerou o limite ou
  ficou na tolerância, a conta dá o publicado em 99,98% das 856.336 linhas. Nas outras
  632.151, o publicado é zero em 99,99%: é essa parte que a regra atual recupera.
- **Nenhum insumo falta.** Os quatro valores estão preenchidos em todas as linhas com
  razão. As 61 meias horas de 08/2024 sem GNRaf também têm valor na coluna nova.
- **Segundo código.** As 65.346 linhas por hora e as 273.436 por usina foram
  conferidas com os 96 originais, com diferença de até 0,001 MWh, que é o arredondamento.

### O que ler com cuidado

- **Não é um valor do ONS.** Até 31/07/2025 e em 09/2026, a etiqueta é "Calculado", e o
  texto diz que é a regra atual. O ONS apurou o primeiro período com outra regra; a
  coluna não serve para conferir ressarcimento.
- **Disponibilidade menor que a geração.** Acontece em 9% a 48% das linhas de cada mês
  da eólica até 07/2025, e em 26% a 48% das da solar. A regra dá corte zero ali, como
  o ONS faz hoje. Sem o teto nessas linhas, a eólica teria mais 646 GWh até 07/2025
  (4,1%) e a solar, mais 103 GWh (2,4%).
- **O período de 09/2023 a 10/02/2025 pode mudar.** A Portaria Normativa MME 140/2026,
  no art. 5º, deixa os agentes corrigirem medição, geração verificada e disponibilidade
  dessas datas. O ONS analisa os dados e divulga uma base nova. Se ela entrar nos
  arquivos públicos, a série é refeita.
- **A referência continua sendo uma estimativa.** O erro medido na janela de 30 dias
  não foi medido nos anos anteriores.
- **A cobertura cresce.** A eólica começa em 10/2021 e a solar, em 04/2024. Uma soma
  das duas só vale para comparar desde 04/2024.

## O que mudou nas séries

1. `cortes-horario` e `cortes-usina-diario` ganham `energia_nao_gerada_final_mwh`, a
   soma do GNRaf, ao lado da coluna antiga.
2. As duas ganham também `energia_nao_gerada_regra_atual_mwh`, para comparar datas dos
   dois lados de 01/08/2025.
3. `geracao-apurada-horaria`, nova, tem a geração verificada das usinas apuradas em
   todas as horas, com corte ou sem.

Onde o GNRaf não veio e o GNRa é zero, a energia final é zero, porque a referência
final nunca passa da inicial. Em 61 meias horas da solar no NE, entre 08 e 16/08/2024,
o GNRaf não veio e o GNRa soma 4,5 GWh: ali a coluna fica vazia, com a marca
`parcial`.

## Submercado diferente em dois arquivos do ONS

De 06/2025 a 04/2026, o Conjunto Serra das Almas II (`CJU_BASDA1`) está no SE no
arquivo de restrições e no NE no de geração por usina, com a mesma geração. Por isso,
nesse período, a eólica do SE em `geracao-apurada-horaria` passa a de
`geracao-horaria`. É mais um motivo para o denominador ter as mesmas usinas do
numerador. Os dois arquivos concordam nos meses conferidos depois.

## O que não foi conferido

- As revisões 07 e 08 da rotina no site do ONS. A 07 foi lida por inteiro em cópia de
  terceiros; a 08, em parte, sem a fórmula nova. A regra de cada período foi conferida
  nos dados, linha a linha.
- A Portaria Normativa MME 140/2026 por inteiro: só o art. 5º e os prazos dele.
- Por que parte de 09/2026 saiu sem o teto da disponibilidade.
- O erro da estimativa e a sensibilidade fora da janela de 30 dias.
- Por que o ONS preencheu a referência final de todas as razões antes de 01/08/2025: na
  revisão 07, o item 5.2.2.1 a restringe à indisponibilidade externa; na 09, não há essa
  restrição.
- O SHA-256 dos quatro arquivos difere do que a fonte tinha: até o dados #39, a
  coleta regravava o arquivo ao guardar. Os valores foram conferidos refazendo as
  séries, com diferença de até 0,03 MWh.
- A rotina, os dicionários e o artigo foram lidos nos itens citados, e não por
  inteiro.

## Como refazer

Com os quatro arquivos `RESTRICAO_COFF_EOLICA` e `RESTRICAO_COFF_FOTOVOLTAICA`,
de `2026_11` e `2026_12`, da release `dados-2026-12`, em uma pasta:

```python
from pathlib import Path

import pandas as pd

pasta = Path("originais")
t = pd.concat([pd.read_parquet(p) for p in sorted(pasta.glob("RESTRICAO_COFF_*.parquet"))])
t["din_instante"] = pd.to_datetime(t.din_instante)
t = t[(t.din_instante >= "2026-11-24") & (t.din_instante < "2026-12-24")]

com_razao = t.cod_razaorestricao.fillna("").str.strip() != ""
gwh = pd.DataFrame(
    {
        "corte": t.val_geracaonaorealizadaapuradafinal.where(com_razao).fillna(0) * 0.5 / 1000,
        "geracao": t.val_geracao.fillna(0) * 0.5 / 1000,
    }
).groupby(t.id_subsistema).sum()
gwh.loc["SIN"] = gwh.sum()
gwh["parcela"] = 100 * gwh.corte / (gwh.corte + gwh.geracao)
print(gwh.round(2))
```

## Fontes

Lidas em 26 e 27/12/2026.

- ONS, [RO-AO.BR.13, Apuração de Restrição de Operação por Constrained-off de Usinas Eolioelétricas e Usinas Fotovoltaicas](https://www.ons.org.br//MPO/Documento%20Normativo/4.%20Rotinas%20Operacionais%20-%20SM%205.13/4.3.%20Rotinas%20P%C3%B3s-Opera%C3%A7%C3%A3o/4.3.2.%20Apura%C3%A7%C3%A3o%20de%20Dados/RO-AO.BR.13_Rev.09.pdf),
  revisão 09, de 18/06/2026: itens 3.1 a 3.3, 3.6, 4.2, 4.7, 4.8, 4.10, 4.11, 4.13,
  5.2.1.2 e 5.2.2.10.
- ONS, [dicionário de dados da eólica](https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_tm/DicionarioDados_RestricaoContrainedoff_UsiEolicas.pdf),
  versão 1.6, e [da solar](https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_fotovoltaica_tm/DicionarioDados_RestricaoContrainedoff_UsiFotovoltaica.pdf),
  versão 1.4, os dois de 18/12/2026.
- Yasuda, Y. e outros (2022). C-E (curtailment - Energy share) map: An objective
  and quantitative measure to evaluate wind and solar curtailment. *Renewable and
  Sustainable Energy Reviews*, 160, 112212.
  [doi:10.1016/j.rser.2022.112212](https://doi.org/10.1016/j.rser.2022.112212).
- MME, [Portaria Normativa 140, de 18/07/2026](https://www.gov.br/mme/pt-br/acesso-a-informacao/legislacao/portarias/2026/portaria-normativa-mme-n-140-2026.pdf),
  publicada em 21/07/2026: art. 5º.
- De terceiros, sobre a mudança de regra em 01/08/2025: [cópia comentada da revisão
  07](https://pt.scribd.com/document/948188338/Ro-Ao-br-13-rev-07-Comentado-Jps) e
  [relatório de janeiro de 2026](https://canalsolar.com.br/wp-content/uploads/2026/02/1770861861387LP_Curtailment_Eol_Ufv_jan26_rv00.pdf),
  sobre a revisão 08, e
  [notícia de 18/08/2025](https://cenarioenergia.com.br/2025/08/18/serena-energia-preve-aumento-de-15-em-ressarcimentos-apos-mudanca-de-criterio-do-ons/),
  sobre a tolerância.
