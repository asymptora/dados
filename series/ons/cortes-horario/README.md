# Cortes de geração eólica e solar por subsistema, hora e razão

Arquivos: `AAAA/AAAA-MM.csv`, um por mês. O CSV traz no topo, em linhas que
começam com `#`, a licença, a atribuição e o método. O ano inteiro em Parquet,
`cortes-horario-AAAA.parquet`, com as mesmas linhas e o mesmo texto nos metadados,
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
| `fonte` | Fonte da usina com restrição: eolica ou solar |
| `razao` | Razão da restrição: REL, CNF, ENE ou PAR |
| `energia_nao_gerada_mwh` | Energia não gerada por restrição na hora, em MWh, pela geração de referência (GNRa) |
| `energia_nao_gerada_final_mwh` | Energia não gerada por restrição na hora, em MWh, pela geração de referência final (GNRaf) |
| `energia_nao_gerada_regra_atual_mwh` | A energia final com a regra atual em todo o período, em MWh; calculada pela Asymptora até 31/07/2025 e em 09/2026 |
| `qualidade` | completo, parcial ou suspeito; o motivo está em `qualidade/AAAA.csv` |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Soma da energia não gerada (GNRa × 0,5 h) por subsistema, hora, fonte e razão.
- energia_nao_gerada_final_mwh = a mesma soma com a geração não realizada apurada final (GNRaf), que não conta o que a usina não tinha máquina para gerar nem o que ela deixou de gerar abaixo do limite pedido pelo ONS.
- A GNRaf mudou de regra na fonte. Até 31/07/2025, a meia hora em que a usina gerou abaixo do limite pedido, além da tolerância, conta zero; desde 01/08/2025, só a diferença até o limite é descontada. Os dois trechos não são comparáveis sem ajuste (docs/notas/parcela-cortada.md).
- energia_nao_gerada_final_mwh fica vazia quando o ONS não publicou a GNRaf de alguma meia hora com corte.
- energia_nao_gerada_regra_atual_mwh = a energia final com a regra atual do ONS em todo o período, para comparar datas dos dois lados de 01/08/2025. Até 31/07/2025 e em 09/2026 é CALCULADA pela Asymptora, e não publicada pelo ONS: referência final = menor valor entre a geração de referência e a disponibilidade, menos (geração limitada - geração verificada) quando a usina gerou abaixo do limite além de 5% ou 5 MW, o que for menor (RO-AO.BR.13, revisão 09, item 5.2.2.10). Nos outros meses é igual a energia_nao_gerada_final_mwh.
- razao: REL (indisponibilidade externa, elétrica), CNF (confiabilidade), ENE (razão energética), PAR (parecer de acesso).

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
