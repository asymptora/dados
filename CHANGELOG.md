# Mudanças nos dados

Mudanças de endereço, de formato ou de método que afetam quem usa os arquivos.
As mudanças de valor feitas pela fonte ficam em [`revisoes/`](revisoes/).

## 01/01/2027: a hora de geração suspeita sai das faixas de Operação e rede

- **Método.** Em `operacao.json`, a faixa por hora da carga líquida, as referências da menor carga líquida e da
  maior rampa, os perfis de 91 dias e a rampa por ano trocam a hora de eólica, solar ou MMGD marcada como `suspeito` pela
  mediana da mesma hora nos 3 dias de cada lado. Os números do próprio dia não mudam.
- **Efeito.** Nenhum valor muda nas páginas de 22 a 30/12/2026. Veja
  [`docs/notas/operacao-e-rede.md`](docs/notas/operacao-e-rede.md).

## 01/01/2027: o corte e a parcela cortada ganham referência

- **Só acrescenta.** Em `operacao.json`, `corte_30_dias` e `parcela_cortada` passam a trazer `referencia`, com
  a mesma janela de 30 dias dos anos anteriores. Os valores dos dois não mudam.
- **Desde quando.** Só entram anos em que a janela inteira tem eólica e solar. O ONS apura a solar desde
  04/2024, e em dezembro de 2026 a faixa tem 2024 e 2025. Veja
  [`docs/notas/operacao-e-rede.md`](docs/notas/operacao-e-rede.md).

## 01/01/2027: a tabela de intercâmbio leva à ficha dela

- **Método.** Em `operacao.json`, `tabelas.intercambio.metodo` passa de nulo para `intercambio`, o nome da
  ficha em `www.asymptora.com/metodo/`. Nenhum valor muda.

## 01/01/2027: o período da geração distribuída acaba no dia em que o arquivo chegou

- **Período.** Em `distribuicao.json` e no CSV do site, `geracao-distribuida` e
  `geracao-distribuida-por-regiao` diziam o mês inteiro. Quando o arquivo da ANEEL chega antes de o mês
  acabar, o fim passa a ser o dia em que a coleta o recebeu: em 12/2026, 27/12 no lugar de 31/12.
- **O que não muda.** Nenhum valor, nenhuma coluna e nenhum endereço. Com o arquivo de um mês já
  encerrado, o fim continua no último dia dele.

## 01/01/2027: um dia com valor impossível não fecha

- **Regra nova.** Carga líquida negativa, parcela fora de 0 a 100% e PLD fora do piso e do teto do ano não
  saem em `dias/`. O dia espera a correção da fonte, mesmo depois de sete dias, e um dia já fechado não
  ganha versão com um valor assim. Nenhum arquivo já gravado muda. Veja
  [`docs/notas/valores-suspeitos.md`](docs/notas/valores-suspeitos.md).

## 01/01/2027: a faixa do corte de um dia deixa de incluir o próprio dia

- **Faixa.** Em `dias/AAAA-MM-DD.json`, a referência de `corte_eolico_solar` passa de "30 dias até a data" para
  "30 dias anteriores". Com o dia na faixa, um recorde era igual ao máximo e nunca ficava acima dele.
- **Quando.** Vale nos dias que fecharem depois desta mudança. Os já fechados mudam quando saírem em versão
  nova, e `fechamento.anteriores` diz o que mudou. O corte de cada dia não muda.

## 01/01/2027: o arquivo de cada dia na versão 1.1

- **Só acrescenta.** Em `dias/AAAA-MM-DD.json`, `fechamento` pode trazer `correcao` igual a `true`. Nenhum
  arquivo já gravado muda.
- **Regra nova.** Quando a fonte corrige a carga média de um dia fechado em mais de 2%, sai uma versão nova
  na mesma coleta, sem esperar a data da seguinte. As versões de sete e de 30 dias continuam nas datas
  delas. Veja [`docs/notas/dias-fechados.md`](docs/notas/dias-fechados.md).

## 01/01/2027: a carga que não fecha com a geração é marcada

- **Regra nova.** O dia em que a carga e a soma da geração do SIN, com a MMGD, diferem em mais de
  5.000 MWmed em alguma hora recebe `parcial` na carga e na carga líquida. Em `qualidade/`, a grandeza é
  `carga e geracao`, e o motivo, `não fecham`. Vale desde 29/04/2023. Veja
  [`docs/notas/conferencia-e-balanco.md`](docs/notas/conferencia-e-balanco.md).
- **Uma linha nova em `qualidade/2026.csv`.** A carga de 25/12/2026, publicada errada em 28/12 e
  corrigida em 29/12. Nenhum valor das séries muda, e nenhum outro dia é marcado.

## 01/01/2027: o ano da janela que cruza dois anos

- **Rótulos.** Em `preco.json`, os 30 dias que começam em um ano e terminam no outro levam os dois: `2026/27`
  no lugar de `2027`. Vale para os itens de `cmo-na-mesma-janela` e para a descrição da faixa dos
  indicadores. Acontece de 1º a 29 de janeiro, e nos outros dias o rótulo é o ano.
- **CSV do site.** Na coluna `item` de `cmo-na-mesma-janela.csv`, os mesmos rótulos. O nome da coluna e os
  valores não mudam.

## 01/01/2027: `afluencia-no-ano` passa a ter 12 meses

- **Período.** Em `hidrologia.json` e no CSV do site, o gráfico `afluencia-no-ano` traz os 365 dias até o dia
  da página. Antes, começava em 1º de janeiro, e em 01/01/2027 teria um ponto só.
- **O que não muda.** O nome do gráfico, as colunas e o valor de cada dia. Os dias que já estavam no arquivo
  têm os mesmos números.

## 01/01/2027: carga errada no arquivo de 25/12/2026

- **Um arquivo errado na versão 2026.12.** `dias/2026-12-25.json` traz carga média de 65,06 GW. O valor certo
  é 85,80 GW, na versão 2 do arquivo, de 01/01/2027. A carga líquida por hora e o corte dele também mudam, e
  `fechamento.anteriores` lista cada mudança.
- **Por quê.** Em 27 e 28/12, o ONS publicou a carga desse dia abaixo da real. O dia fechou em 28/12, e a
  correção veio em 29/12.
- **As séries estão certas.** `series/ons/carga-horaria/` traz 85,76 GW para o dia na versão 2026.12, e 85,80
  desde a coleta de 31/12/2026, 13h07. O depósito 2026.12 não muda. A descrição da versão 2027.01 conta
  o erro.

## 31/12/2026: metadados no padrão da área de energia

- **Dois arquivos novos.** `metadados/oemetadata.json`, com as 13 séries no Open Energy Metadata 2.0, e
  `metadados/glossario.jsonld`, com o glossário em SKOS. Nenhum número, coluna ou endereço muda.

## 31/12/2026: citação, versão com DOI e glossário

- **Citação.** `CITATION.cff` com os dois autores, a versão e um resumo em inglês.
- **Versão com DOI.** Uma por mês, no formato `AAAA.MM`, em depósito no Zenodo. A lista fica em
  `deposito/versoes.json`.
- **Glossário.** `referencias/glossario/`, com termo, sigla, tradução, definição, coluna e a fonte da
  tradução. Nenhum número muda.

## 30/12/2026: somas e médias com a etiqueta "calculado"

- **Etiqueta.** Em `operacao.json`, a geração por fonte, os cortes em 12 meses e por estado e mês e o
  intercâmbio; em `distribuicao.json`, a geração distribuída por estado. São somas de usinas e de
  empreendimentos ou médias do dia. A MMGD continua `estimado`. Nenhum número muda.
- **CMO e faixas.** Também o CMO por hora, que é a média de duas meias horas, no mapa de calor e no
  arquivo de cada dia, e a energia armazenada dos submercados, desenhada com a faixa de dez anos.
- **Dias fechados.** Os arquivos já gravados guardam `publicado` em `cmo-e-pld` até a versão seguinte
  de cada dia.

## 30/12/2026: 18/12/2026 em `qualidade/`

- **Duas linhas novas em `qualidade/2026.csv`.** O ONS publicou 18/12 sem a geração nuclear e com parte da
  térmica, e corrigiu em 21/12. A tabela começou em 26/12, com o dia já corrigido. As linhas foram refeitas
  das coletas de 19 a 21/12 guardadas no git, com a mesma regra. Nenhum outro dia corrigido
  antes de 26/12 estava fora da tabela. Nenhum valor das séries muda.

## 30/12/2026: `recentes.json` na versão 1.1

- **Só acrescenta.** Cada série traz `atualizado_em`: quando a coleta recebeu o arquivo da fonte com o
  último dado. Verificação sem novidade não muda a hora.

## 29/12/2026: `distribuicao.json` na versão 1.1

- **Só acrescenta.** Tabelas `continuidade-por-regiao`, `continuidade-por-ano` e
  `geracao-distribuida-por-regiao`, com o Brasil. Em `continuidade-por-estado`, no fim: a parcela acima
  do limite de FEC, a região e a qualidade do dado. Em `geracao-distribuida`, a região.

## 29/12/2026: método de `continuidade-uf`

As colunas não mudam. Mudam valores de 693 das 2.349 linhas:

- **Ano e 12 meses.** Cada mês pesa pelos consumidores dele, como no Prodist (Módulo 8, itens 202
  e 204). Antes, os meses eram somados. O DEC do Brasil de 08/2025 a 07/2026 passa de 9,077 para
  9,079 horas, já com as mudanças abaixo. A maior diferença entre estados é a de Roraima em 2021, de
  26,26 para 27,75.
- **Estado do conjunto.** Vem dos municípios dele, e não mais da distribuidora. Muda sete estados;
  Mato Grosso do Sul passa de 8,78 para 8,60 horas em 12 meses.
- **Consumidores errados na fonte.** Quando o número de um conjunto fica mais de cinco vezes acima ou
  abaixo dos meses vizinhos, o peso do mês é a mediana deles, e o DEC e o FEC são os publicados ou os
  refeitos com esse peso, os que ficarem mais perto. A linha do mês mantém os consumidores
  publicados. Santa Catarina passa de 8,08 para 8,29 horas em 12 meses. Veja
  [`docs/notas/continuidade.md`](docs/notas/continuidade.md).
- **Conjunto sem um dos indicadores.** Entra na conta do outro. Uma distribuidora não enviou o FEC de
  06/2025: São Paulo e Mato Grosso do Sul ficam com `qualidade` igual a `parcial` no mês e no ano.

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
  consumidor em cada um dos 121 conjuntos de uma distribuidora. O valor da fonte não muda.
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
