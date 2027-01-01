# Valores suspeitos nas contas de preço e hidrologia

Nota de 29/12/2026, atualizada em 01/01/2027. A marca é feita em [`coletor/coerencia.py`](../../coletor/coerencia.py) e
[`coletor/qualidade.py`](../../coletor/qualidade.py); a troca nas contas, em
[`indicadores/suspeitos.py`](../../indicadores/suspeitos.py).

A coleta já marcava o valor fora de um limite fixo, mas as contas de preço e de hidrologia não
liam a marca. Faltava também marcar o valor que cabe no limite e não combina com os vizinhos.

- **O valor da fonte não muda.** Ele fica na série, com `suspeito` na coluna `qualidade`, e nos
  números do próprio dia: o reservatório de hoje e o mapa de calor do CMO.
- **Média, faixa, desvio e ponderação** usam o valor trocado.
- **Todos os limites ficam na coleta.** As contas só leem a marca.

## O que marca

| Dado | Marca quando | Maior desvio de um dado bom | Limite |
|---|---|---|---|
| Reservatório | Fica acima, ou abaixo, da mediana de até 7 dias de cada lado | 3,8 pontos (S, 01/09/2023) | 5 pontos |
| Afluência, energia contra percentual | A média de longo termo (MLT) tirada dos dois foge à dos dias vizinhos | 2,1 vezes (N, virada do mês) | 3 vezes |
| Afluência, energia | Foge à mediana de 3 dias de cada lado | 1,8 vez (S) | 5 vezes |
| Eólica e solar, por hora | Passa do maior pico dos 7 dias de cada lado, com pico de 50 MWmed ou mais | 1,45 vez (eólica no N, 30/04/2026) | 3 vezes |
| CMO | Limite que já existia | R$ 5.793/MWh | R$ 10.000/MWh |

Os desvios são os da base inteira: reservatório e afluência desde 2000, CMO desde 2020 e geração
desde 04/2023. As regras que olham os dois lados esperam o dia seguinte, porque uma cheia ou um
parque novo sobem e ficam.

Na base de 29/12/2026, as regras novas marcam três linhas: o reservatório do NE em 6, 7 e
8/07/2018, com 30,3% entre dias de 39%. É salto que volta, de 8,3 pontos ou mais.

## O que entra no lugar

| Dado | Valor usado na conta |
|---|---|
| CMO | Média da hora boa de antes e da de depois, no mesmo dia |
| Eólica e solar | Mediana da mesma hora nos 3 dias de cada lado |
| Reservatório | Mediana dos 7 dias de cada lado; o SIN é refeito só nesse dia |
| Afluência | A energia publicada ou a refeita pelo percentual, a mais perto dos vizinhos em razão. Se as duas concordam e fogem juntas, a mediana dos vizinhos |

Deixar o dia vazio foi testado e é pior. No CMO, a média de 30 dias erra R$ 1,93/MWh, contra
R$ 0,01. Na faixa do reservatório, a mediana anda de 3,5 a 3,9 pontos, por ficar com nove anos.

## O que não sai em página nenhuma

A marca acima trata o valor estranho. Há também o impossível, conferido no arquivo pronto de cada
página, em [`indicadores/valores.py`](../../indicadores/valores.py):

| Regra | Onde olha | Na base de 01/01/2027 |
|---|---|---|
| Carga líquida negativa | Indicadores, gráficos e tabelas | Menor hora do SIN desde 29/04/2023: 28.345 MWmed, em 10/05/2026, às 12h |
| Parcela fora de 0 a 100% | Horas no piso, parcela cortada, parte de cada razão no corte, consumidores acima do limite | Nenhuma |
| PLD fora do piso e do teto horário do ano | Cada hora publicada desde 2021, nos quatro submercados, e os valores da página | Nenhuma, em 210.432 valores |

- **A página que foge de uma regra não é gravada.** O site continua com o último arquivo bom dela,
  com o aviso de erro no cálculo, e as outras páginas saem.
- **O dia que foge não fecha nem ganha versão**, mesmo com o prazo de sete dias vencido.
- **O motivo fica escrito** em `falhas.tsv`, ao lado dos arquivos montados: página, regra e valor. Entram
  também o erro no cálculo e o dia em que a carga e a geração não fecham. O site abre um aviso com a lista.
- **Ficam de fora as porcentagens que passam de 100 de verdade:** a energia armazenada, que já chegou a
  112,5% no Norte, em 29/05/2011, a afluência em % da MLT e o DEC em % do limite.
- **Um ano sem limites do PLD não é conferido.** O piso e os tetos entram à mão, em
  [`referencias/limites-pld.csv`](../../referencias/limites-pld.csv).

Com a carga que o ONS publicou em 28/12/2026 (`04bc85c`), as cinco páginas saem, o dia 25/12 não fecha, e
`falhas.tsv` diz por quê: 49.187 MWmed de diferença entre a carga e a geração numa hora, com limite de 5.000.

## Quanto resiste

Um erro de cada vez, em dia sorteado, com 600 a 1.500 sorteios por linha. O número é a distância
até a conta sem o erro.

| Conta | Erro posto | Sem ler a marca: média (maior) | Agora: média (maior) | Marcados |
|---|---|---|---|---|
| CMO, média de 30 dias, R$/MWh | Uma hora em 27.472 | 37,9 (38,2) | 0,01 (1,2) | 100% |
| CMO, volatilidade, R$/MWh | Uma hora em 27.472 | 257 (301) | 0,02 (6,9) | 100% |
| Afluência de 30 dias, pontos da MLT | Energia 10 vezes maior | 3,7 (84,6) | 0,01 (0,8) | 100% |
| | Percentual 10 vezes menor | 20,9 (143) | 0,03 (3,2) | 100% |
| | Percentual zero | 0,55 (9,3) | 0,02 (1,2) | 100% |
| | Os dois 10 vezes maiores | 27,5 (183) | 2,8 (181) | 95% |
| | Os dois 10 vezes menores | 2,7 (19,1) | 0,33 (19,1) | 97% |
| Reservatório, extremo de dez anos, pontos | 10 vezes menor | 30,2 (93,0) | 0,01 (0,9) | 100% |
| | Zero | 36,2 (104) | 0,01 (2,3) | 100% |
| | Um quarto a menos, por três dias | 2,3 (26,0) | 0,21 (7,3) | 93% |
| Razão de captura, NE | Uma hora 10 vezes maior | 0,0038 (0,067) | 0,0004 (0,010) | 82% |
| | Uma hora 100 vezes maior | 0,033 (0,363) | 0,0001 (0,003) | 100% |
| | Um dia 10 vezes maior | 0,034 (0,300) | 0,0041 (0,100) | 99,7% |

Sem erro posto, a diferença é zero em todas.

## O que não pega

- **O último dia.** Sem o dia seguinte, um salto do reservatório, da geração ou das duas colunas da
  afluência juntas não é marcado. A coleta seguinte marca.
- **CMO alto abaixo de R$ 10.000/MWh.** Uma hora 10 vezes maior só passa do limite em 3% dos
  sorteios e desloca a média de 30 dias em até R$ 40/MWh. Os picos de 04/02/2026 (4.833) e
  31/08/2026 (4.934) aparecem nos quatro submercados, e um limite menor marcaria dado bom.
- **Geração menor que a real.** Um dia de eólica ou solar 10 vezes menor não é marcado e desloca a
  razão de captura em 0,005, em média. A queda pode ser corte ou falta de vento.
- **Solar à noite.** Em 18/10/2025 o NE aparece com cerca de 684 MWmed durante a madrugada. O efeito
  na razão de captura de 30 dias é de até 0,002, e a regra não o trata.

## O que muda nos números

Refeitos com a mesma base, antes e depois, em 27/12/2026: de 13.233 valores de `preco.json` e
`hidrologia.json`, um muda. A razão de captura solar do NE em setembro de 2026 passa de 0,563207
para 0,563213, porque a hora de geração negativa de 22/09/2026 sai da conta. `operacao.json`,
`distribuicao.json` e os dias fechados não mudam.

Em datas passadas a diferença aparece. Em 20/10/2020, o CMO médio de 10/10 no N era de
R$ 1.345,11/MWh e passa a R$ 209,34, sem a hora publicada em R$ 27.472,44.
