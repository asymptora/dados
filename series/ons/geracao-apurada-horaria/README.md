# Geração verificada das usinas eólicas e solares com apuração de restrição, por subsistema e hora

Arquivos: `AAAA/AAAA-MM.csv`, um por mês. O CSV traz no topo, em linhas que
começam com `#`, a licença, a atribuição e o método. O ano inteiro em Parquet,
`geracao-apurada-horaria-AAAA.parquet`, com as mesmas linhas e o mesmo texto nos metadados,
é anexo da versão [`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet).

## Fonte

- ONS, Restrição de operação por constrained-off de usinas eólicas: [restricao_coff_eolica_usi](https://dados.ons.org.br/dataset/restricao_coff_eolica_usi), coletado desde 10/2021
- ONS, Restrição de operação por constrained-off de usinas fotovoltaicas: [restricao_coff_fotovoltaica](https://dados.ons.org.br/dataset/restricao_coff_fotovoltaica), coletado desde 04/2024

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): [`manifesto/ons/restricao_coff_eolica_usi.json`](../../../manifesto/ons/restricao_coff_eolica_usi.json), [`manifesto/ons/restricao_coff_fotovoltaica.json`](../../../manifesto/ons/restricao_coff_fotovoltaica.json).

## Licença

Creative Commons Atribuição (CC BY), conforme os termos do portal de dados abertos do ONS.

Atribuição: Fonte: ONS, Dados Abertos (dados.ons.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `instante` | Início do intervalo, em horário de Brasília (UTC-03:00) |
| `subsistema` | SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste) ou N (Norte) |
| `fonte` | Fonte da usina: eolica ou solar |
| `geracao_verificada_mwh` | Geração verificada das usinas com apuração de restrição, em MWh |
| `qualidade` | completo, parcial ou suspeito; o motivo está em `qualidade/AAAA.csv` |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Soma da geração verificada (em MWmed por meia hora) × 0,5 h das usinas das modalidades Tipo I, Tipo II-B e Tipo II-C, em todas as horas, com restrição ou sem.
- São as mesmas usinas de cortes-horario. É o denominador da parcela cortada: energia não gerada ÷ (energia não gerada + geração verificada), somadas antes de dividir (docs/notas/parcela-cortada.md).
- Não é toda a geração eólica e solar do subsistema, que está em geracao-horaria.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
