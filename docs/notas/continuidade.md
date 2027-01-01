# DEC e FEC por estado: a conta da série

Nota de 29/12/2026. Descreve a série [`continuidade-uf`](../../series/aneel/continuidade-uf/),
feita por `coletor/distribuicao.py`.

## A regra e onde a série se afasta dela

O [Prodist, Módulo 8, versão 14](https://git.aneel.gov.br/publico/centralconteudo/-/raw/main/procreg/prodist/modulo08/aren20251137_Prodist_modulo_8_v14.pdf)
(Anexo VIII da Resolução Normativa ANEEL 956/2021) manda juntar os meses assim: `Σ(valor do mês × consumidores do mês) ÷
média mensal de consumidores`. É o item 202 para o conjunto e o 204 para o conjunto de conjuntos,
aqui o estado.

Nos 12 meses mais recentes, DEC e FEC usam os 12 meses. O limite pondera só pelos meses do ano do
último mês, porque a ANEEL redesenha os conjuntos a cada ano.

A série segue a regra, com uma proteção que o Prodist não tem. Quando o número de consumidores de um
conjunto no mês é um erro evidente da fonte:

1. o peso do mês passa a ser a mediana dos meses vizinhos;
2. o DEC e o FEC do conjunto são os publicados ou os refeitos com esse peso (`publicado × consumidores
   publicados ÷ peso`), os que ficarem mais perto dos meses vizinhos.

A linha do mês continua com o número de consumidores publicado.

## Por que proteger o peso

Em 03/2026, 120 conjuntos de Santa Catarina e um do Paraná vieram com um consumidor cada. O DEC do
mês do estado passava a ser o dos conjuntos que sobraram, com 326 mil de 3,8 milhões de consumidores.

Há dois tipos de erro na base, e o segundo foi achado por Janaína Cazuza:

- **Só os consumidores estão errados.** É o caso de Santa Catarina: o DEC de cada conjunto continua no
  padrão dos meses vizinhos. Basta trocar o peso.
- **O DEC e o FEC foram calculados com os consumidores errados.** São dois conjuntos do Pará. No 14503,
  em 11/2025, os consumidores caem de 4.749 para 752 e o DEC sobe de 0,31 para 8,69 horas; refeito, dá
  1,33. No 15512, em 12/2021, são 11.680 consumidores no lugar de cerca de 790, e o DEC vai de 0,24 para
  3,56. Trocar só o peso multiplicaria o erro.

### Primeira comparação: qual peso usar

Anos de 2020 a 2025, com erros postos de propósito só nos consumidores, um por estado, em 20 sorteios.
Erro no DEC anual do estado, em horas, médio e máximo, contra a mesma conta sem o erro.

| Erro posto na base | Soma dos meses | Prodist, sem proteção | Mediana do ano como peso | Mediana dos vizinhos, fator 5 |
|---|---|---|---|---|
| 80% dos conjuntos do estado com 1 consumidor, num mês | 0,298; 10,91 | 0,245; 2,20 | 0,030; 0,78 | 0,007; 1,50 |
| 5% dos conjuntos e meses com 1 consumidor | 0,124; 2,92 | 0,116; 2,99 | 0,026; 0,67 | 0,016; 0,41 |
| Um conjunto com 10 vezes mais, num mês | 0,123; 4,03 | 0,206; 5,26 | 0,027; 0,63 | 0,000; 0,03 |
| Um conjunto com 100 vezes mais, num mês | 0,525; 12,63 | 1,749; 45,97 | 0,027; 0,63 | 0,000; 0,04 |
| 5% dos conjuntos e meses pela metade | 0,058; 1,85 | 0,056; 1,28 | 0,027; 0,66 | 0,056; 1,28 |

### Segunda comparação: os dois tipos de erro

Um erro por estado e ano, num conjunto sorteado, em 6.480 casos por linha.

| Erro posto na base | Prodist, sem proteção | Só o peso | Peso e indicador (em uso) |
|---|---|---|---|
| Só nos consumidores, 10 vezes menos | 0,025; 1,45 | 0,000; 0,15 | 0,002; 1,14 |
| Só nos consumidores, 10 vezes mais | 0,239; 14,88 | 0,000; 0,18 | 0,003; 0,93 |
| Também no DEC e no FEC, 10 vezes menos | 0,039; 1,51 | 0,376; 18,72 | 0,004; 1,32 |
| Também no DEC e no FEC, 10 vezes mais | 0,364; 11,60 | 0,039; 1,87 | 0,002; 0,63 |

A conta em uso perde um pouco no primeiro tipo e evita o pior caso do segundo.

- **A distância é a razão, e não a diferença.** O erro multiplica. Pela diferença, 23 conjuntos de
  Santa Catarina seriam refeitos para quase zero.
- **DEC e FEC decidem juntos.** Têm o mesmo divisor, então o erro está nos dois ou em nenhum. Na mesma
  comparação, decidir um de cada vez erra igual ou mais nas quatro linhas.

Sem erro posto de propósito, a proteção muda o DEC anual de um estado em até 0,007 hora.

## O fator

O mês é trocado quando fica mais de cinco vezes acima da mediana dos meses de cada lado, ou mais de
cinco vezes abaixo, no mesmo sentido, com até três meses de cada um.

- **Cinco fica num vão da base.** De 2020 a 07/2026, o maior desvio aceito é de 3,5 vezes, e o
  menor trocado, de 6,3. Com fator de 2 a 10, o DEC de 12 meses de Santa Catarina é o mesmo, 8,29 horas.
- **Os dois lados separam erro de mudança.** Um conjunto que passa a atender dez vezes mais
  consumidores, e continua assim, fica com os números publicados. Um conjunto novo que cresce fica
  acima dos meses de antes e abaixo dos de depois, e também não é trocado. É o caso do 17402, de Alagoas.
- **No mês em que o conjunto nasce ou acaba, só o número alto é erro.** Nascer pequeno é normal.
- **São 123 trocas:** 120 em Santa Catarina, uma no Paraná e as duas do Pará. Só nas do Pará o DEC e o
  FEC são refeitos.

## Limites

- **Erro pequeno passa.** Um mês com metade ou o dobro dos consumidores não é trocado, porque na base
  isso também acontece por mudança real do conjunto.
- **DEC e FEC só mudam junto com o peso.** Um valor extremo com consumidores no padrão fica como está: um
  mês de temporal é alto de verdade, e cortar esconderia isso. Nenhum valor da base é negativo nem
  passa das horas do mês.
- **Temporal no mês do erro.** Se o mês errado também teve um DEC muito fora do padrão, a escolha entre o
  publicado e o refeito pode sair trocada. É o que dá os máximos da tabela.
- **Último mês.** Só tem os meses de antes para comparar. Pode mudar quando o seguinte chegar.
- **A linha do mês traz o número publicado.** Quem soma meses pelos consumidores dela traz o erro
  de volta. Para ano e 12 meses, use a linha do período.

## Conferência

As 2.349 linhas foram refeitas dos originais por outro código, em 7.803 comparações, sem diferença
na quarta casa.
