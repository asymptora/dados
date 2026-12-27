# Intercâmbio horário entre subsistemas

Arquivos: `AAAA/AAAA-MM.csv`, um por mês. O CSV traz no topo, em linhas que
começam com `#`, a licença, a atribuição e o método. O ano inteiro em Parquet,
`intercambio-horario-AAAA.parquet`, com as mesmas linhas e o mesmo texto nos metadados,
é anexo da versão [`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet).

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
| `origem` | Subsistema de origem da linha. De 2023 a 2025, cada hora tem quatro pares fixos (N → NE, N → SE, NE → SE e SE → S) e o sentido do fluxo vem do sinal de verificado_mwmed; a partir de 2026, o par segue o sentido do fluxo verificado: a origem exporta |
| `destino` | Subsistema de destino da linha; a convenção de cada período está em origem |
| `verificado_mwmed` | Intercâmbio verificado, em MWmed. De 2023 a 2025, com sinal: positivo no sentido origem → destino, negativo no sentido contrário; a partir de 2026, sempre positivo, no sentido origem → destino |
| `programado_mwmed` | Intercâmbio programado, em MWmed, só a partir de 2026: positivo no sentido origem → destino da linha, negativo quando o programado era no sentido contrário ao verificado |
| `qualidade` | completo, parcial ou suspeito; o motivo está em `qualidade/AAAA.csv` |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Valores do ONS (intercambio-nacional), sem alteração: soma das medidas de fluxo de potência ativa nas linhas de fronteira entre os subsistemas, no sentido origem → destino.
- O programado fica vazio antes de 2026: os arquivos do ONS de 2023 a 2025 trazem só o verificado.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
