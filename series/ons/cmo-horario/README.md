# CMO horário por subsistema

Arquivos: `AAAA/AAAA-MM.csv`, um por mês. O CSV traz no topo, em linhas que
começam com `#`, a licença, a atribuição e o método. O ano inteiro em Parquet,
`cmo-horario-AAAA.parquet`, com as mesmas linhas e o mesmo texto nos metadados,
é anexo da versão [`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet).

## Fonte

- ONS, CMO semi-horário por subsistema: [cmo-semi-horario](https://dados.ons.org.br/dataset/cmo-semi-horario), coletado desde 01/2020

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): [`manifesto/ons/cmo-semi-horario.json`](../../../manifesto/ons/cmo-semi-horario.json).

## Licença

Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS.

Atribuição: Fonte: ONS, Dados Abertos (dados.ons.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `instante` | Início do intervalo, em horário de Brasília (UTC-03:00) |
| `subsistema` | SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste) ou N (Norte) |
| `cmo_rs_mwh` | Custo marginal de operação, em R$/MWh |
| `meias_horas` | Quantos valores semi-horários entraram na média da hora |
| `qualidade` | completo, parcial ou suspeito; o motivo está em `qualidade/AAAA.csv` |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- CMO horário = média dos dois valores semi-horários da hora (cmo-semi-horario).
- O ONS publica o CMO já por subsistema: calcula o CMO por barramento com o DESSEM e o agrega por subsistema, ponderado pela carga de cada barramento.
- meias_horas: quantos valores semi-horários entraram na média (2 quando a hora está completa).
- É o CMO, não o PLD: o PLD é calculado pela CCEE e limitado pelo piso e pelo teto definidos pela ANEEL.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
