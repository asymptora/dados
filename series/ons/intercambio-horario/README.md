# Intercâmbio horário entre subsistemas

Arquivos: `AAAA.csv` e `AAAA.parquet`, um par por ano. O CSV traz no topo,
em linhas que começam com `#`, a licença, a atribuição e o método; o Parquet
traz o mesmo nos metadados.

## Fonte

- ONS, Intercâmbio horário entre subsistemas: [intercambio-nacional](https://dados.ons.org.br/dataset/intercambio-nacional), coletado desde 01/2023

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): [`manifesto/ons/intercambio-nacional.json`](../../../manifesto/ons/intercambio-nacional.json).

## Licença

Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS.

Atribuição: Fonte: ONS, Dados Abertos (dados.ons.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `instante` | Início do intervalo, em horário de Brasília (UTC-03:00) |
| `origem` | Origem da restrição (LOC, local, ou SIS, sistêmica) ou, no intercâmbio, subsistema de origem do fluxo |
| `destino` | Subsistema de destino do fluxo |
| `verificado_mwmed` | Intercâmbio verificado, em MWmed |
| `programado_mwmed` | Intercâmbio programado, em MWmed |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Valores do ONS (intercambio-nacional), sem alteração: soma das medidas de fluxo de potência ativa nas linhas de fronteira entre os subsistemas, no sentido origem → destino.
- O programado fica vazio antes de 2026: os arquivos do ONS de 2023 a 2025 trazem só o verificado.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
