# Geração horária por subsistema e fonte

Arquivos: `AAAA.csv` e `AAAA.parquet`, um par por ano. O CSV traz no topo,
em linhas que começam com `#`, a licença, a atribuição e o método; o Parquet
traz o mesmo nos metadados.

## Fonte

- ONS, Geração horária por usina: [geracao-usina-2](https://dados.ons.org.br/dataset/geracao-usina-2), coletado desde 04/2023

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): [`manifesto/ons/geracao-usina-2.json`](../../../manifesto/ons/geracao-usina-2.json).

## Licença

Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS.

Atribuição: Fonte: ONS, Dados Abertos (dados.ons.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `instante` | Início do intervalo, em horário de Brasília (UTC-03:00) |
| `subsistema` | SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste) ou N (Norte) |
| `fonte` | Fonte de geração: hidraulica, termica, nuclear, eolica, solar (centralizada) ou mmgd (estimativa do ONS) |
| `geracao_mwmed` | Geração, em MWmed |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Soma da geração por usina (geracao-usina-2) por subsistema, hora e fonte.
- fonte: hidraulica, termica, nuclear, eolica, solar (centralizada) e mmgd.
- mmgd: modalidade 'Pequenas Usinas (MMGD)', estimada pelo ONS a partir de dados meteorológicos de previsão; não é medida.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
