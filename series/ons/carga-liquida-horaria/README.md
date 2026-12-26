# Carga líquida horária e rampa por subsistema e no SIN

Arquivos: `AAAA.csv` e `AAAA.parquet`, um par por ano. O CSV traz no topo,
em linhas que começam com `#`, a licença, a atribuição e o método; o Parquet
traz o mesmo nos metadados.

## Fonte

- ONS, Curva de carga horária por subsistema: [curva-carga](https://dados.ons.org.br/dataset/curva-carga), coletado desde 01/2020
- ONS, Geração horária por usina: [geracao-usina-2](https://dados.ons.org.br/dataset/geracao-usina-2), coletado desde 04/2023

Manifesto dos arquivos da fonte (URL, SHA-256, data e hora da coleta e o
anexo com o bruto na release mensal): [`manifesto/ons/curva-carga.json`](../../../manifesto/ons/curva-carga.json), [`manifesto/ons/geracao-usina-2.json`](../../../manifesto/ons/geracao-usina-2.json).

## Licença

Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), Asymptora.

Atribuição: Asymptora, a partir de dados do ONS (curva-carga e geracao-usina-2). Fonte: ONS, Dados Abertos (dados.ons.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `instante` | Início do intervalo, em horário de Brasília (UTC-03:00) |
| `subsistema` | SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste), N (Norte) ou SIN (soma dos quatro, só nas horas em que os quatro estão presentes) |
| `carga_mwmed` | Carga, em MWmed |
| `eolica_mwmed` | Geração eólica, em MWmed |
| `solar_mwmed` | Geração solar centralizada, em MWmed |
| `mmgd_mwmed` | Geração estimada de MMGD, em MWmed |
| `carga_liquida_mwmed` | Carga líquida, em MWmed |
| `rampa_mw_h` | Variação da carga líquida em relação à hora anterior, em MW/h |

Horário: Brasília (UTC-03:00); cada instante marca o início do intervalo.

## Método

- carga líquida(h) = carga(h) − eólica(h) − solar centralizada(h) − MMGD estimada(h), a partir de 29/04/2023.
- rampa(h) = carga líquida(h) − carga líquida(h − 1), em MW/h; vazia quando falta a hora anterior.
- A MMGD é subtraída porque a carga a inclui desde 29/04/2023. A MMGD é estimada pelo ONS com dados meteorológicos de previsão, não medida; a carga líquida e as rampas herdam essa incerteza.
- SIN: soma dos quatro subsistemas, só nas horas em que os quatro estão presentes.
- A carga líquida e a rampa ficam vazias na hora em que o ONS não publicou a eólica, a solar ou a MMGD, ou publicou só parte delas; os dias estão em qualidade/AAAA.csv.

## Revisões

Valores sujeitos a revisão pela fonte: o ONS informa que os dados passam por consistência recorrente e podem ser atualizados após a publicação. O histórico de cada valor é o histórico do git deste
repositório.
