# Cortes de geração eólica e solar por subsistema, hora e razão

Arquivos: `AAAA.csv` e `AAAA.parquet`, um par por ano. O CSV traz no topo,
em linhas que começam com `#`, a licença, a atribuição e o método; o Parquet
traz o mesmo nos metadados.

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
| `energia_nao_gerada_mwh` | Energia não gerada por restrição na hora, em MWh |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- Soma da energia não gerada (GNRa × 0,5 h) por subsistema, hora, fonte e razão.
- razao: REL (indisponibilidade externa, elétrica), CNF (confiabilidade), ENE (razão energética), PAR (parecer de acesso).

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
