# Mudanças nos dados

Mudanças de endereço, de formato ou de método que afetam quem usa os arquivos.
As mudanças de valor feitas pela fonte ficam em [`revisoes/`](revisoes/).

## 29/12/2026: médias e parcelas com a etiqueta "calculado"

- **Etiqueta.** Média, mediana e parcela das horas são conta da Asymptora e saem como `calculado` em
  `preco.json`, `recentes.json` e no arquivo de cada dia. Antes, parte delas saía como `publicado`,
  que é o valor da fonte sem cálculo. Nenhum número muda.
- **Dias fechados.** Os arquivos já gravados guardam a etiqueta antiga no PLD médio, nas horas no piso
  e na carga média até a versão seguinte de cada dia.

## 29/12/2026: valor suspeito fora das médias e das faixas

- **Marca nova.** `suspeito` também para o reservatório, a afluência e a hora eólica ou solar que
  não combinam com os dias vizinhos. Na base atual, só o reservatório do NE em 6, 7 e 8/07/2018.
  O valor da fonte não muda.
- **Método.** As médias e as faixas de preço e hidrologia usam os valores vizinhos no lugar do
  suspeito. Em 27/12/2026, só um valor muda: a razão de captura solar do NE em setembro, de
  0,563207 para 0,563213. A regra e os limites estão em
  [`docs/notas/valores-suspeitos.md`](docs/notas/valores-suspeitos.md).

## 28/12/2026: qualidade e consumidores acima do limite em `continuidade-uf`

- **Coluna nova, a última.** `qualidade`, em `series/aneel/continuidade-uf`: `suspeito` quando os
  consumidores do estado no mês ficam abaixo de metade da mediana dos meses vizinhos, e nos
  períodos que têm um mês assim. Hoje, só Santa Catarina em 03/2026: a ANEEL publicou um
  consumidor em cada um dos 121 conjuntos da Celesc. O valor da fonte não muda.
- **Correção.** Seis conjuntos com DEC ou FEC igual ao limite contavam como acima dele, por
  arredondamento. No Brasil, a parcela acima do limite de DEC em 2025 passa de 22,65% para 22,61%.

## 27/12/2026: o histórico dos cortes por dia ganha a energia final

- **Coluna nova, a última.** `valor_final_mwh`, em `revisoes/cortes-por-dia.csv`: o total
  do dia pela energia não gerada final. As outras colunas e os 60 registros não mudam.
- **Vazia antes de 23/12/2026.** É a primeira coleta em que o arquivo do ONS traz esse
  campo. Para os dias 19 a 21/12, a primeira publicação do valor final é a de 23/12, e não
  a do corte.
- **De onde veio.** Dos originais que cada coleta guardou na versão `dados-2026-12`; nas
  de 27/12 em diante, das séries dela.
- **`relevante`, a última coluna de `revisoes/AAAA.csv`.** Diz se a revisão passou do limite
  que abre um aviso: 1% do total de um mês ou 0,5 ponto percentual da energia armazenada.
  Vazia nos registros anteriores a 27/12/2026.

## 27/12/2026: energia não gerada final e geração das usinas apuradas

- **Coluna nova.** `energia_nao_gerada_final_mwh`, em `cortes-horario` e em
  `cortes-usina-diario`, ao lado de `energia_nao_gerada_mwh`, que não muda. Usa o campo
  final do ONS, que não conta o que a usina não tinha como entregar.
- **A regra da fonte mudou em 01/08/2025.** Até 31/07/2025, a coluna nova fica cerca de
  15% abaixo do que a regra atual daria. O porquê e o tamanho estão em
  [`docs/notas/parcela-cortada.md`](docs/notas/parcela-cortada.md).
- **Coluna para comparar anos.** `energia_nao_gerada_regra_atual_mwh`, nas mesmas duas
  séries: a regra atual em todo o período. Até 31/07/2025 e em 09/2026 é calculada pela
  Asymptora, e não publicada pelo ONS; nos outros meses é igual à energia final.
- **Série nova.** `geracao-apurada-horaria`: a geração verificada das usinas em que o ONS
  apura restrição, em todas as horas.
- **Quem lê pela posição da coluna** precisa ajustar: em `cortes-usina-diario`,
  `minutos_restricao` passa da 11ª para a 13ª coluna; `qualidade` continua a última.

## 27/12/2026: os arquivos anuais saem do repositório

- **O que saiu.** Os 98 CSV anuais do ONS e da CCEE (`series/ons/<serie>/AAAA.csv` e
  `series/ccee/pld-horario/AAAA.csv`) e os 92 Parquet do ONS. As séries da ANEEL não
  mudam.
- **O que usar.** Os CSV mensais, `AAAA/AAAA-MM.csv`, com as mesmas 2.098.158 linhas e a
  coluna `qualidade`. O Parquet do ano inteiro é anexo da versão
  [`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet),
  que nasce na primeira coleta com dado novo.
- **Quem usa um endereço antigo.** Fixar o commit `00d14e5`, o último com eles, ou trocar
  para os mensais.

## 26/12/2026: arquivos mensais, coluna de qualidade e Parquet fora do git

- **Endereço novo.** As séries do ONS e da CCEE passam de `AAAA.csv` para
  `AAAA/AAAA-MM.csv`. Exemplo: `series/ons/cmo-horario/2026.csv` virou
  `series/ons/cmo-horario/2026/2026-12.csv` e os outros meses. As da ANEEL não
  mudam.
- **Arquivos antigos.** Os anuais param nos dados de 26/12/2026 e saem do
  repositório a partir de 27/12/2026. Continuam no histórico do git.
- **Parquet.** O arquivo do ano inteiro passa a ser anexo da versão
  [`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet),
  como `cmo-horario-2026.parquet`.
- **Coluna nova.** `qualidade`, a última de cada arquivo: `completo`, `parcial` ou
  `suspeito`. O motivo está em `qualidade/AAAA.csv`.
- **Valores.** Nenhum mudou: as 2.098.062 linhas dos anuais foram comparadas uma a
  uma com as dos mensais.

Para juntar os meses de um ano: `pandas.concat` dos arquivos da pasta `AAAA/`,
lidos com `comment="#"`, ou o Parquet do ano.

## 26/12/2026: carga líquida vazia quando falta uma parcela

A carga líquida e a rampa ficam vazias na hora em que falta a eólica, a solar ou a
MMGD. No histórico, muda só 09/11/2024 e a rampa das 0h do dia seguinte.
