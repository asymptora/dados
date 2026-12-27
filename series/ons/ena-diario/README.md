# Energia natural afluente (ENA) diária por subsistema

Arquivos: `AAAA/AAAA-MM.csv`, um por mês. O CSV traz no topo, em linhas que
começam com `#`, a licença, a atribuição e o método. O ano inteiro em Parquet,
`ena-diario-AAAA.parquet`, com as mesmas linhas e o mesmo texto nos metadados,
é anexo da versão [`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet).

## Fonte

- ONS, Energia natural afluente (ENA) diária por subsistema: [ena-diario-por-subsistema](https://dados.ons.org.br/dataset/ena-diario-por-subsistema), coletado desde 01/2000

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): [`manifesto/ons/ena-diario-por-subsistema.json`](../../../manifesto/ons/ena-diario-por-subsistema.json).

## Licença

Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS.

Atribuição: Fonte: ONS, Dados Abertos (dados.ons.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `data` | Dia de referência |
| `subsistema` | SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste) ou N (Norte) |
| `ena_bruta_mwmed` | ENA bruta, em MWmed |
| `ena_bruta_percentual_mlt` | ENA bruta, em % da MLT |
| `ena_armazenavel_mwmed` | ENA armazenável, em MWmed |
| `ena_armazenavel_percentual_mlt` | ENA armazenável, em % da MLT |
| `qualidade` | completo, parcial ou suspeito; o motivo está em `qualidade/AAAA.csv` |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Valores do ONS (ena-diario-por-subsistema), sem alteração. MLT: média de longo termo.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
