# Conferência das séries e balanço por subsistema

Nota de 20/12/2026. Dados até a coleta `16fe720` (20/12/2026, 13h, tentativa 3):
carga até 18/12/2026, geração e intercâmbio até 19/12/2026, CMO até 20/12/2026.
O balanço do ONS foi baixado em 20/12/2026 (arquivos de 2024 a 2026).

Atualização de 26/12/2026: a regra passou a cobrir também o PLD, a energia
armazenada, a afluência, o intercâmbio e a fonte de geração que falta em um só
subsistema. A coleta a usa em `estado/fontes.json`, na tabela `qualidade/` e na
carga líquida.

Atualização de 01/01/2027: entrou a conferência da carga contra a geração do SIN,
na seção [O balanço do SIN](#o-balanço-do-sin-5-gw). As contagens abaixo são as de 20/12/2026; a lista em dia está em
`qualidade/AAAA.csv`.

## O que entrou no repositório

A regra de completude (`coletor/conferencia.py`), com o balanço do SIN desde 01/01/2027. O comando
`python -m coletor conferencia` lê as séries gravadas, não grava nada no
repositório, não usa a rede e sai sempre com 0.

```bash
python -m coletor conferencia                       # todo o histórico
python -m coletor conferencia --desde 2026-01-01
python -m coletor conferencia --json /tmp/conferencia.json   # o JSON vai para fora do repositório
```

Um dia é suspeito quando:

- **ausência:** uma grandeza não tem nenhuma linha no dia, mas os dias
  vizinhos têm. Vale para cada fonte de geração (soma do SIN), para a carga e
  para o CMO de cada subsistema. Nuclear com linha de valor 0 é parada real
  (28 e 29/10/2023, 15/11/2023), não ausência. Desde 26/12/2026, vale também
  para o PLD, a energia armazenada e a afluência de cada subsistema, para o
  intercâmbio e para a fonte de geração que falta em um só subsistema;
- **horas:** a grandeza tem linhas em menos de 24 horas do dia;
- **nível:** térmica, hidráulica (soma do SIN) ou carga de um subsistema ficam
  abaixo de 40% da mediana dos vizinhos; MMGD abaixo de 10%. Eólica e solar
  não têm regra de nível: entre 2023 e 2026 caem abaixo de 40% em 16 dias
  normais.

Vizinhos são os dias com a grandeza presente na janela de 15 dias centrada no
dia (até 7 antes e 7 depois, sem o próprio dia). O último dia publicado é
julgado pelos dias anteriores.

Os limiares vêm do histórico. A menor razão de um dia normal foi 0,58 na
térmica (06/01/2024), 0,70 na hidráulica (25/02/2024), 0,65 na carga (S,
03/05/2026) e 0,57 na MMGD (31/01/2025). O 18/12/2026 tem térmica em 0,24 e o
09/11/2024 tem MMGD em 0,01.

### Dias suspeitos encontrados

| Dia | O que falta |
|---|---|
| 18/12/2026 | nuclear sem linhas (vizinhos: 1.706 MWmed); térmica 1.970 contra 8.212 MWmed (24%) |
| 09/11/2024 | MMGD 67 contra 6.015 MWmed (1%) |
| 43 dias de 2020 a 2026 | CMO sem linhas nos quatro subsistemas |

Os dias sem CMO são: 17/05/2020; 07/08 e 28/08/2021; 02/01, 08/01, 20/02,
22/02, 15/03, 29/10, 01/11, 05/11, 19/11, 03/12 a 07/12, 24/12 e 26/12/2022;
04/01, 08/01, 09/01, 14/01 a 17/01, 21/01, 23/01, 30/01, 04/02, 05/02, 26/03 e
02/10/2023; 08/02, 17/02, 13/07 e 29/12/2024; 16/05/2025; 21/01, 30/05, 09/08,
05/09 e 06/12/2026. São dias que o ONS não publicou no `cmo-semi-horario`;
os cinco de 2026 continuavam ausentes na fonte em 20/12/2026.

Nenhum dia do histórico tem uma grandeza com menos de 24 horas.

No 18/12/2026, a carga do N (6.961 MWmed, 69% da mediana) e a do SE/CO
(44.547) caíram junto com a geração, mas ficaram acima do limiar. O dia
aparece pela térmica e pela nuclear.

## O balanço do SIN: 5 GW

O dia é marcado quando a carga e a soma da geração do SIN, com a MMGD, diferem em
mais de 5.000 MWmed em alguma hora. A marca diz que uma das duas está errada, e não
qual: por isso a carga e a carga líquida do dia ficam `parcial` nos quatro
subsistemas, e o dia não fecha enquanto a fonte não corrige.

**O que levou à regra.** Em 27 e 28/12/2026, o ONS publicou a carga de 25/12 muito
abaixo da real. Os quatro subsistemas ficaram acima de 40% da mediana dos vizinhos, e
a regra de nível não marcou o dia. Ele fechou em 28/12, às 13h10, com carga líquida
negativa. O ONS corrigiu a carga em 29/12.

| Coleta | Maior diferença em 25/12 | A regra de completude marcava? |
|---|---:|---|
| 27/12, 13h | 60,4 GW | Sim: faltavam a hidráulica e a MMGD |
| 28/12, 13h, a do fechamento | 49,2 GW | Não |
| 28/12, 21h30 | 49,2 GW | Não |
| 29/12, 13h | menos de 5 GW | Não, e o dado já estava certo |

**O limite.** De 29/04/2023, quando a carga passou a incluir a MMGD, a 29/12/2026, são
1.341 dias. A maior diferença numa hora é de 3.291 MWmed, em 08/02/2024, e nenhum dia
passa de 5.000. Antes de 29/04/2023, as duas somas não são comparáveis, e a regra não
vale.

**O que ela não vê.** O dia em que a geração falta e a carga cai junto, como 18/12/2026:
quem o marca é a regra de completude. O dia que já tem falta de carga ou de geração não
ganha a marca de balanço, porque a soma não fecha por essa falta.

## O resíduo por subsistema não entrou, e por quê

Os motivos abaixo valem para a conta de cada subsistema, que depende do intercâmbio e
da atribuição de usinas. A soma do SIN não depende de nenhum dos dois.

A ideia era conferir cada subsistema com
`resíduo = geração + importação líquida - carga`. As fontes do ONS mostram que
essa conta não verifica nada de forma independente:

1. O ONS publica o próprio balanço (`balanco-energia-subsistema`), e ele fecha
   por construção. Em todas as horas de 2024, de 2025 e de junho a dezembro de
   2026, vale `geração - carga - intercâmbio = 0` com erro abaixo de 1 MWmed.
2. A carga do balanço é idêntica à nossa (`curva-carga`) em 100% das horas, nos
   quatro subsistemas e nos três anos. A nossa carga, portanto, já é a do
   balanço.
3. A geração do balanço é a nossa, com a MMGD somada à coluna solar. A soma
   das quatro colunas bate com a nossa geração total por dezenas de MWmed. A
   exceção é a eólica do NE (abaixo).
4. O intercâmbio do SIN no balanço é o intercâmbio internacional, e a soma dos
   intercâmbios dos quatro subsistemas é exatamente o do SIN.
5. O 18/12/2026 está igual no balanço do ONS: térmica de 1.274 MWmed no SE e
   carga de 6.961 MWmed no N. O resíduo do dia fica perto de zero (SE +137,
   NE -27, N e S em zero), e nenhum balanço o detecta. Quem detecta é a regra
   de completude.

O que o resíduo mede é a diferença entre duas bases do ONS: o
`intercambio-nacional`, que não tem as conversoras de fronteira, e a
atribuição de usinas a subsistemas no `geracao-usina-2`, que difere da do
balanço. As observações abaixo vêm dessa comparação. Os scripts ficaram fora
do repositório.

## Fontes

Páginas públicas de dados.ons.org.br e dicionários de dados, lidos em
20/12/2026:

- `curva-carga`: "perfil de consumo de energia elétrica com discretização
  horária". O dicionário não diz se a carga inclui perdas ou consumo interno.
  A página do `carga-energia` diz que, desde 29/04/2023, a carga incorpora "o
  valor estimado da micro e minigeração distribuída (MMGD)".
- `geracao-usina-2`: geração verificada por usina. Os grupos de pequenas
  usinas, como a MMGD, são previsões, não medidas.
- `intercambio-nacional`: soma dos fluxos nas linhas de fronteira entre
  subsistemas. O dicionário não diz a convenção de sinal e avisa que o
  intercâmbio do Sul com os países vizinhos não consta. A convenção mudou em
  2026 (ver a ficha de `intercambio-horario`).
- `balanco-energia-subsistema`: carga, geração hidráulica, térmica, eólica e
  solar, e intercâmbio líquido. O dicionário não dá o sinal. Pelos dados,
  `val_intercambio` é a exportação líquida, porque
  `geração - carga = intercâmbio`.
- `intercambio-internacional`: "dados positivos indicam exportação de energia
  do Brasil para outros países". A Argentina é atendida por Garabi I, Garabi II
  e Uruguaiana; o Uruguai, por Melo e Rivera; o Paraguai, por Acaray.

## Observações

Resíduo médio mensal por subsistema, em MWmed. O resíduo é calculado com a
nossa carga, a nossa geração (MMGD incluída) e o `intercambio-horario`, nas
horas em que as três existem. A última coluna é a exportação internacional
média do mês.

| Mês | SE | S | NE | N | Exportação |
|---|---:|---:|---:|---:|---:|
| 2024-01 | 4 | -457 | 0 | 182 | -452 |
| 2024-02 | 23 | 289 | 0 | 194 | 311 |
| 2024-03 | 17 | -100 | 0 | 205 | -84 |
| 2024-04 | 54 | -153 | 60 | 190 | -135 |
| 2024-05 | 69 | 5 | 61 | 141 | 58 |
| 2024-06 | 64 | 469 | 0 | 151 | 531 |
| 2024-07 | 59 | 1.142 | 0 | 152 | 1.202 |
| 2024-08 | 62 | 836 | 0 | 171 | 920 |
| 2024-09 | 61 | -127 | 0 | 195 | -144 |
| 2024-10 | 60 | -273 | 0 | 203 | -269 |
| 2024-11 | 42 | -18 | 0 | 203 | 24 |
| 2024-12 | 6 | -36 | 0 | 190 | -23 |
| 2025-01 | -17 | 391 | 0 | 179 | 391 |
| 2025-02 | -15 | 810 | 0 | 177 | 840 |
| 2025-03 | -22 | 156 | -2 | 166 | 193 |
| 2025-04 | -22 | -67 | 180 | 161 | -67 |
| 2025-05 | 0 | 17 | 0 | 150 | 19 |
| 2025-06 | -17 | 854 | 0 | 147 | 854 |
| 2025-07 | -142 | 1.534 | 110 | 74 | 1.585 |
| 2025-08 | -141 | 459 | 141 | 30 | 459 |
| 2025-09 | -163 | 43 | 163 | 22 | 45 |
| 2025-10 | -161 | -28 | 161 | 12 | -28 |
| 2025-11 | -89 | -15 | 89 | 9 | -15 |
| 2025-12 | -80 | 38 | 80 | 8 | 38 |
| 2026-01 | -151 | 78 | 96 | 24 | 80 |
| 2026-02 | -141 | 164 | 73 | 74 | 164 |
| 2026-03 | -91 | -68 | 90 | 13 | -68 |
| 2026-04 | -124 | 92 | 124 | 6 | 92 |
| 2026-05 | 21 | 749 | -74 | 7 | 745 |
| 2026-06 | 31 | 1.237 | -87 | 4 | 1.167 |
| 2026-07 | 9 | 985 | 98 | 7 | 916 |
| 2026-08 | 79 | 626 | 252 | 38 | 626 |
| 2026-09 | 8 | 92 | 237 | 17 | 92 |
| 2026-10 | 8 | -17 | 156 | 24 | -17 |
| 2026-11 | 11 | -10 | -28 | 20 | -13 |
| 2026-12 | 20 | -15 | -20 | 13 | -15 |

### Sul: o resíduo é a exportação internacional

- **O que o dado mostra:** o resíduo do S é positivo no inverno: +1.534 MWmed
  em jul/2025, +1.237 em jun/2026, +1.142 em jul/2024. A exportação
  internacional nesses meses foi de 1.585, 1.167 e 1.202 MWmed. Hora a hora,
  de 2024 a 2026, a correlação entre os dois é r = 0,988; a diferença média é
  -6,1 MWmed e fica abaixo de 1 MWmed em 64% das horas.
- **Hipótese:** o `intercambio-nacional` não inclui as conversoras de
  fronteira, que ficam no Sul (Garabi I e II, Uruguaiana, Rivera, Melo). A
  energia exportada aparece como geração do S sem carga nem intercâmbio
  correspondente.
- **Como confirmar:** comparar o resíduo do S com o `intercambio-internacional`
  e conferir se o intercâmbio do SIN no balanço do ONS é o internacional.
- **Resultado da conferência:** confirmado. O dicionário do
  `intercambio-nacional` diz que o intercâmbio do Sul com os países vizinhos
  não consta. O intercâmbio do SIN no balanço do ONS é igual ao
  internacional, com diferença mediana de 0,0 MWmed.

### NE e SE espelhados: uma usina eólica da Bahia

- **O que o dado mostra:** a partir de jul/2025, o resíduo do NE sobe e o do
  SE desce do mesmo valor (+110 e -110 em jul/2025, +163 e -163 em set/2025),
  até abr/2026 (+124 e -124). A partir de mai/2026, o espelhamento some. A
  diferença está toda na eólica: a nossa eólica do NE supera a do balanço do
  ONS pelo mesmo valor que falta na nossa eólica do SE.
- **Hipótese:** uma usina eólica é atribuída ao NE no `geracao-usina-2` e ao
  SE no balanço.
- **Como confirmar:** procurar, nos brutos do `geracao-usina-2` guardados na
  release `dados-2026-12`, uma eólica que entra em jul/2025 com cerca de
  110 MWmed e muda de subsistema depois.
- **Resultado da conferência:** confirmado. O "Conj. Serra das Almas II
  500 kV" (BA, código ONS `CJU_BASDA1`) aparece em jul/2025 com 110 MWmed, no
  subsistema NE. Ele continua NE no bruto de set/2025 e aparece como SE no
  bruto de mai/2026, com o nome "CONJUNTO EOLICO SERRA DAS ALMAS II 500KV".
  Arquivos conferidos: `GERACAO_USINA-2_2025_06`, `_2025_07`, `_2025_09` e
  `_2026_05`. As séries de jul/2025 a abr/2026 continuam com a usina no NE,
  como a fonte a publicou na época.

### Eólica do NE acima do balanço em 2026

- **O que o dado mostra:** a nossa eólica do NE supera a do balanço do ONS em
  +165 MWmed na média de 2026 (+77 em 2025, 0 em 2024). Depois de descontar a
  Serra das Almas II, sobra cerca de +420 MWmed em jan/2026, +350 em mar/2026,
  +238 em ago/2026 e +229 em set/2026, com meses negativos em nov e dez/2026
  (-89 e -136).
- **Hipótese:** em jan a mai/2026, a diferença é o que falta no próprio
  balanço do ONS (próxima observação). De jun a dez/2026, o balanço fecha, e a
  diferença vai direto para o resíduo do NE (+252 em ago/2026). Uma causa
  possível é a eólica com restrição de operação contada de forma diferente
  nas duas bases.
- **Como confirmar:** comparar, usina a usina, a eólica do NE no
  `geracao-usina-2` com a geração eólica do balanço em ago e set/2026, e
  cruzar com os cortes por usina (`cortes-usina-diario`).
- **Resultado da conferência:** hipótese, não conferida.

### O balanço do ONS não fecha de jan a mai/2026

- **O que o dado mostra:** em todas as horas de 2024, de 2025 e de jun a
  dez/2026, o balanço do ONS fecha com erro abaixo de 1 MWmed. De jan a
  mai/2026, não fecha em boa parte das horas: no NE, em 98% das horas de jan e
  29% das de mai. O fecho médio no NE fica entre -437 e -494 MWmed e não se
  relaciona com a MMGD (r entre 0,01 e 0,04). Quatro dias têm horas acima de
  1.000 MWmed (16/01, 13/02, 07/03 e 09/05/2026), com pico de 17,5 GW no NE.
- **Hipótese:** nesses meses, a coluna de geração do balanço deixou de fora
  parte da eólica do NE: a diferença do fecho (cerca de -450 MWmed) é da mesma
  ordem que o excesso da nossa eólica do NE (+439 a +523 MWmed em jan e
  mar/2026).
- **Como confirmar:** baixar de novo o balanço de 2026 mais adiante e ver se o
  ONS republicou esses meses; comparar hora a hora o fecho do NE com a
  diferença da eólica.
- **Resultado da conferência:** hipótese. O balanço de 2026 foi baixado em
  20/12/2026 e está registrado com SHA-256 fora do repositório.

### Norte: térmica acima do balanço até meados de julho de 2025

- **O que o dado mostra:** o resíduo do N ficou entre +150 e +200 MWmed até a
  primeira quinzena de julho de 2025 (+113) e caiu para +37 na segunda (+10 a
  +30 depois disso). A nossa térmica do N superava a do balanço em
  +147 a +166 MWmed até jun/2025, e +74 em jul/2025.
- **Hipótese:** térmicas do Norte que o balanço não conta como geração do
  subsistema, ou que passaram a ser contadas a partir de julho de 2025. Entre
  os brutos de jun e jul/2025, nenhuma térmica do N grande o bastante sai da
  lista: a UTE Manauara só muda de nome (Pirarucu). A ligação de Roraima ao
  SIN, em 10/09/2025, é posterior à queda e não a explica sozinha.
- **Como confirmar:** comparar, usina a usina, a térmica do N do
  `geracao-usina-2` com a do balanço em jun e jul/2025.
- **Resultado da conferência:** mecanismo confirmado (é a térmica do N);
  usinas não identificadas.

### Resíduo exatamente zero

Horas com resíduo abaixo de 0,5 MWmed em módulo. Período total: de
01/04/2023, primeira hora da geração, a 18/12/2026, última hora da carga.

| Período | SE | S | NE | N |
|---|---:|---:|---:|---:|
| 01/04/2023 a 18/12/2026 | 15% | 32% | 58% | 1% |
| 2023 (desde abril) | 10% | 0% | 100% | 0% |
| 2024 | 3% | 5% | 94% | 0% |
| 2025 | 15% | 61% | 44% | 1% |
| 2026 (até 18/12) | 33% | 54% | 2% | 4% |

Um resíduo exatamente zero numa hora quer dizer que a carga do subsistema é a
geração mais o intercâmbio daquela hora, ou seja, que o ONS calculou a carga
por balanço. Isso muda com o tempo e com o subsistema. Por isso o resíduo não
serve para achar dias incompletos: quando falta geração, a carga cai junto,
como no 18/12/2026.
