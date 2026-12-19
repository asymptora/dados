# Carga horária por subsistema

Arquivos: `AAAA.csv` e `AAAA.parquet`, um par por ano. O CSV traz no topo,
em linhas que começam com `#`, a licença, a atribuição e o método; o Parquet
traz o mesmo nos metadados.

## Fonte

- ONS, Curva de carga horária por subsistema: [curva-carga](https://dados.ons.org.br/dataset/curva-carga), coletado desde 01/2020

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): [`manifesto/ons/curva-carga.json`](../../../manifesto/ons/curva-carga.json).

## Licença

Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS.

Atribuição: Fonte: ONS, Dados Abertos (dados.ons.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `instante` | Início do intervalo, em horário de Brasília (UTC-03:00) |
| `subsistema` | SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste), N (Norte) ou SIN (soma dos quatro) |
| `carga_mwmed` | Carga, em MWmed |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Valores da curva de carga horária do ONS (curva-carga), sem alteração.
- A carga inclui a estimativa de MMGD desde 29/04/2023.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
