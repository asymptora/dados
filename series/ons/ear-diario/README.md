# Energia armazenada (EAR) diária por subsistema

Arquivos: `AAAA.csv` e `AAAA.parquet`, um par por ano. O CSV traz no topo,
em linhas que começam com `#`, a licença, a atribuição e o método; o Parquet
traz o mesmo nos metadados.

## Fonte

- ONS, Energia armazenada (EAR) diária por subsistema: [ear-diario-por-subsistema](https://dados.ons.org.br/dataset/ear-diario-por-subsistema), coletado desde 01/2000

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): [`manifesto/ons/ear-diario-por-subsistema.json`](../../../manifesto/ons/ear-diario-por-subsistema.json).

## Licença

Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS.

Atribuição: Fonte: ONS, Dados Abertos (dados.ons.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `data` | Dia de referência |
| `subsistema` | SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste), N (Norte) ou SIN (soma dos quatro) |
| `ear_max_mwmes` | EAR máxima do subsistema, em MWmês |
| `ear_mwmes` | EAR verificada, em MWmês |
| `ear_percentual` | EAR verificada, em % da máxima |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Valores do ONS (ear-diario-por-subsistema), sem alteração.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
