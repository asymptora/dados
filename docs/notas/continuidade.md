# DEC e FEC por estado: a conta da série

Nota de 29/12/2026. Descreve a série [`continuidade-uf`](../../series/aneel/continuidade-uf/),
feita por `coletor/distribuicao.py`.

## A regra e onde a série se afasta dela

O [Prodist, Módulo 8](https://www2.aneel.gov.br/cedoc/aren2021956_2_7.pdf) (Anexo VIII da Resolução
Normativa ANEEL 956/2021) manda juntar os meses assim: `Σ(valor do mês × consumidores do mês) ÷
média mensal de consumidores`. É o item 202 para o conjunto e o 204 para o conjunto de conjuntos,
aqui o estado.

A série segue a regra, com uma proteção que o Prodist não tem: quando o número de consumidores de
um conjunto no mês é um erro evidente da fonte, o peso do mês é a mediana dos meses vizinhos. O
número publicado continua na linha do mês.

## Por que proteger o peso

Em 03/2026, 120 conjuntos de Santa Catarina e um do Paraná vieram com um consumidor cada. O DEC do
mês do estado passava a ser o dos conjuntos que sobraram, com 326 mil de 3,8 milhões de consumidores.

A proteção foi escolhida por comparação. Os anos de 2020 a 2025 receberam erros de propósito, um por
estado, em 20 sorteios. A tabela mostra o erro no DEC anual do estado, em horas, médio e máximo,
contra a conta do Prodist sem o erro. A soma dos meses é comparada com ela mesma.

| Erro posto na base | Soma dos meses | Prodist, sem proteção | Mediana do ano como peso | Vizinhos, fator 5 (em uso) |
|---|---|---|---|---|
| 80% dos conjuntos do estado com 1 consumidor, num mês | 0,298; 10,91 | 0,245; 2,20 | 0,030; 0,78 | 0,007; 1,50 |
| 5% dos conjuntos e meses com 1 consumidor | 0,124; 2,92 | 0,116; 2,99 | 0,026; 0,67 | 0,016; 0,41 |
| Um conjunto com 10 vezes mais, num mês | 0,123; 4,03 | 0,206; 5,26 | 0,027; 0,63 | 0,000; 0,03 |
| Um conjunto com 100 vezes mais, num mês | 0,525; 12,63 | 1,749; 45,97 | 0,027; 0,63 | 0,000; 0,04 |
| 5% dos conjuntos e meses pela metade | 0,058; 1,85 | 0,056; 1,28 | 0,027; 0,66 | 0,056; 1,28 |

Sem erro nenhum, a proteção em uso muda o DEC anual de um estado em até 0,01 hora, e a mediana do
ano, em até 0,62.

## O fator

O mês é trocado quando fica mais de cinco vezes acima ou abaixo da mediana dos vizinhos, dos dois
lados, com até três meses de cada um. No primeiro e no último mês do conjunto só há um lado.

- **Cinco fica num vão da base.** De 2020 a 07/2026, o maior desvio aceito é de 3,5 vezes, e o
  menor trocado, de 6,3. Com fator de 2 a 10, o DEC de 12 meses de Santa Catarina é o mesmo, 8,29 horas.
- **Os dois lados separam erro de mudança.** Um conjunto que passa a atender dez vezes mais
  consumidores, e continua assim, fica com os números publicados.
- **São 125 trocas:** as 120 de Santa Catarina, a do Paraná, duas no Pará e duas em Alagoas. As
  de Alagoas são de um conjunto novo, que cresceu em janeiro e fevereiro de 2025, e podem não ser erro.

## Limites

- **Erro pequeno passa.** Um mês com metade ou o dobro dos consumidores não é trocado, porque na base
  isso também acontece por mudança real do conjunto.
- **Só o peso é protegido.** O DEC e o FEC de um conjunto não são corrigidos: um mês de temporal é
  alto de verdade, e cortar valores extremos esconderia isso. Nenhum valor da base é negativo nem
  passa das horas do mês.
- **Último mês.** Só tem os meses de antes para comparar. Pode mudar quando o seguinte chegar.
- **A linha do mês traz o número publicado.** Quem soma meses pelos consumidores dela traz o erro
  de volta. Para ano e 12 meses, use a linha do período.

## Conferência

As 2.349 linhas foram refeitas dos originais por outro código, em 7.803 comparações, sem diferença
na quarta casa.
