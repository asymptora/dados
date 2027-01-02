# Cálculos de operação e rede

Nota de 27/12/2026. Descreve `indicadores/operacao.py`, que entrou na `main` com
o dados #46, e o arquivo `operacao.json`, gerado por `python -m indicadores montar`.

## O que cada conta faz

`L` é a carga líquida, em MWmed; `h`, a hora; `d`, o dia. Tudo é soma do SIN, salvo
onde a tabela diz outra coisa.

| Medida | Conta | Unidade | Função |
|---|---|---|---|
| Carga líquida | carga - eólica - solar centralizada - MMGD, da série `carga-liquida-horaria` | MWmed | `carga_liquida_dos_ultimos_dias` |
| Média do dia | média das 24 horas, da carga e da carga líquida | MWmed | `media_por_dia` |
| Menor carga líquida | menor `L(h)` do dia, e a primeira hora em que ocorre | MWmed | `menor_carga_liquida` |
| Maior rampa | maior `L(h) - L(h - n)` do dia, e a hora em que termina; `n` é 1 por padrão | MWmed | `maior_rampa` |
| Faixa por hora | menor e maior `L(h)` nos 13 dias iguais da semana anteriores | MWmed | `faixa_por_hora` |
| Maior rampa de cada dia | maior `L(h) - L(h - 3)` do dia inteiro, para a faixa e a média | MWmed | `maiores_rampas` |
| Perfil de 91 dias | média de `L(h)` de segunda a sexta e de domingo, em três anos | MWmed | `perfil` |
| Rampa por ano | média das maiores rampas dos 91 dias e intervalo de 95% | MWmed | `rampa_por_ano` |
| Carga líquida menos o corte | `L(h)` - energia não gerada por corte na hora | MWmed | `menos_o_corte` |
| Geração | soma por fonte, em cada hora | MWmed | `geracao_do_dia` |
| Corte por dia, razão, submercado, estado e mês | soma da energia não gerada, por fonte | MWh | `corte_por_*` |
| Corte por hora do dia | soma de cada hora na janela, dividida pelo número de dias dela | MWh | `corte_por_hora` |
| Parcela cortada | corte / (corte + geração verificada das mesmas usinas), em 30 dias | % | `parcela_cortada` |
| Intercâmbio | média do dia em cada ligação, no sentido em que ela resulta positiva | MWmed | `intercambio` |
| Diferença de CMO no dia | CMO da hora mais cara - CMO da mais barata, por submercado | R$/MWh | `diferenca_no_dia` |
| Margem da bateria | média das `n` horas mais caras - média das `n` mais baratas / 0,85; `n` é 2 e 4 | R$/MWh | `margem_da_bateria` |

## Regras

- **Dia incompleto.** O dia que `qualidade/` marca como ausente ou parcial na
  carga ou na geração, e que a fonte não corrigiu, fica fora das contas de carga,
  carga líquida e geração. O mesmo vale se faltar alguma das 24 horas. O painel
  mostra o último dia em que todos os conjuntos dele estão completos, sem limite de
  dias (`dia_da_pagina`, em `indicadores/pagina.py`).
- **Geração suspeita.** A hora de eólica, solar ou MMGD que a coleta marcou como suspeita é
  trocada pela mediana da mesma hora nos 3 dias de cada lado, por submercado, nas contas que
  juntam dias: faixa por hora, referência da menor carga líquida e da maior rampa, perfil de 91
  dias e rampa por ano. Os números do próprio dia e a média de cada dia ficam como a fonte
  publicou. A marca e a troca são as de [`valores-suspeitos.md`](valores-suspeitos.md). O CMO
  desta página não junta dias, e por isso não tem troca. Função `liquida_das_contas`.
- **Rampa na virada do dia.** As primeiras horas usam o dia anterior. Se ele
  falta, essas horas não entram.
- **Dias iguais da semana.** A comparação usa os 13 anteriores, sem o próprio dia.
  Feriado conta como o dia que é. Dia incompleto não entra, e a página diz quantos
  entraram. Na rampa, sai também o dia sem a véspera: faltam as primeiras horas.
- **Três anos.** As janelas de 91 dias são deslocadas em 364, para manter os dias da
  semana. O sábado não entra em nenhum dos dois tipos de dia.
- **Intervalo da rampa média.** Sorteio de semanas inteiras, com reposição, entre as
  13 da janela: 5.000 sorteios, semente 1, percentis 2,5 e 97,5.
- **Corte zero e corte desconhecido.** Dia coletado e sem corte vale zero. Mês sem
  arquivo e dia depois da última coleta ficam vazios. O último dia de cada fonte
  vem de `estado/coleta.json`. O ONS apura a solar desde 04/2024.
- **Campo do corte.** A soma usa `energia_nao_gerada_regra_atual_mwh`, com a mesma regra
  em todas as datas. É o valor do ONS desde 08/2025, menos em 09/2026; até 31/07/2025 e em
  09/2026, é conta da Asymptora. A janela que passa por essas datas leva a etiqueta
  "Calculado".
- **Parcela cortada.** Fica vazia, nos submercados e no SIN, se faltar uma hora de geração
  ou um dia de corte de qualquer das duas fontes.
- **Código novo.** Razão, submercado ou hora que o cálculo não conhece interrompe
  a conta, para não sair da soma sem aviso.
- **Corte e parcela contra outros anos.** A mesma janela de 30 dias em cada ano anterior, desde
  que a janela inteira tenha as duas fontes. O ONS apura a solar desde 04/2024, e antes disso a
  soma teria só a eólica (ver [`parcela-cortada.md`](parcela-cortada.md)). Em dezembro de 2026, são
  2024 e 2025. A conta usa `energia_nao_gerada_regra_atual_mwh`, a única coluna com a mesma regra em
  todos os anos. O aviso diz o que é calculado pela Asymptora e que o parque cresceu: o volume
  maior não diz, sozinho, que a restrição piorou. Funções `anos_comparaveis` e `contra_outros_anos`.

  | 30 dias até 29/12 | Corte, GWh | Parcela | Na referência |
  |---|---:|---:|---|
  | 2022 | 22 | | Não: só eólica |
  | 2023 | 177 | | Não: só eólica |
  | 2024 | 659 | 5,4% | Sim |
  | 2025 | 1.523 | 11,9% | Sim |
  | 2026 | 2.643 | 15,7% | O valor do painel |
- **Intercâmbio.** Até 2025, o par de submercados é fixo e o sinal dá o sentido;
  desde 2026, o par segue o fluxo. O cálculo põe cada ligação em uma ordem só,
  com sinal, antes da média.
- **Bateria.** Para vender 1 MWh, a bateria compra 1/0,85 MWh. A eficiência de
  ida e volta de 85% é a do NREL, Annual Technology Baseline 2024.

## Quanto resiste a uma hora errada

Uma hora de eólica ou solar multiplicada por 10 ou por 100, num dos 13 dias iguais antes de
30/12/2026, em 400 sorteios por linha. O número é a distância, em GW, até a conta sem o erro:
média e, entre parênteses, a maior.

| Conta | Erro | Sem ler a marca | Agora | Marcados |
|---|---|---:|---:|---:|
| Faixa por hora | 10 vezes | 33,1 (204) | 0,79 (53,2) | 81,5% |
| | 100 vezes | 424 (2.252) | 0,12 (16,4) | 99,0% |
| Maior rampa dos 13 dias | 10 vezes | 22,8 (159) | 0,49 (49,5) | 81,5% |
| | 100 vezes | 367 (2.127) | 0,00 (0,01) | 99,0% |
| Perfil de 91 dias, segunda a sexta | 10 vezes | 0,52 (3,2) | 0,03 (0,9) | 81,5% |
| | 100 vezes | 6,1 (34,7) | 0,01 (0,4) | 99,0% |

O que sobra é, quase todo, o erro que a coleta não marca: uma hora 10 vezes maior, de madrugada
ou em submercado pequeno, ainda cabe no limite de 3 vezes o pico dos dias vizinhos.

Nos dados de verdade, só uma hora de eólica, solar ou MMGD está marcada desde 04/2023: a solar do NE em 22/09/2026, às
19h, com -0,156 MWmed. A troca muda a carga líquida dela em 1,4 MWmed. Em seis datas de página,
de 29/09 a 30/12/2026, com cerca de 2.850 valores em cada uma, um valor muda em duas delas, em
0,00002 GW. De 22 a 30/12, nenhum.

## Limites

- A MMGD é estimada pelo ONS. Ela entra na carga e sai na subtração, e o erro quase se
  cancela na carga líquida e na rampa. Em 365 dias até 29/12/2026, a carga líquida difere da
  soma de hidráulica, térmica e nuclear em 0,25 GW na mediana das horas, e a diferença não
  cresce com a MMGD. O erro fica na carga total. A conta está na seção 7.2 do notebook
  [Operação e rede](https://github.com/asymptora/metodos/blob/main/notebooks/operacao-e-rede.ipynb).
- A geração de referência, de onde sai o corte, é uma estimativa do ONS. O método e o
  erro medido estão em [`parcela-cortada.md`](parcela-cortada.md).
- O corte por estado cresce com o parque do estado. Não diz quem perdeu a maior
  parcela.
- A margem da bateria não é receita. Ela não considera a ordem entre carga e
  descarga, custo, nem os outros preços do mercado.

## Conferência

- **Contra o painel atual:** 202.480 valores em 65 datas de página, com diferença
  de até 0,000000005. O limite do aceite é 0,001.
- **Contra o arquivo publicado:** 1.908 valores do `dados.json` do site, iguais.
- **Por outra pessoa:** Higor Cazuza refez 42.838 comparações em 177 datas, sem
  diferença.
- **Arquivo da página:** em 23/12/2026, 2.243 valores iguais aos do exemplo do
  contrato, com diferença de até 0,000001. Os que o exemplo não trazia foram refeitos
  por outro caminho, a partir das séries: faixa da menor carga líquida, faixa por hora,
  carga líquida menos o corte, corte por hora e por submercado, perfis de três anos e
  corte por estado e mês. Higor Cazuza conferiu 1.510 valores
  em cinco datas, com código próprio, em 27/12/2026: diferença de até 0,0000005.
- **Campo final e parcela cortada:** 4.582 valores em 60 datas, de 2024 a 2026, refeitos
  dos CSV com código sem `indicadores/`: parcela, corte por razão, hora, submercado e
  estado. Diferença só de arredondamento. De 24/11 a 23/12/2026, os 2.526,7 GWh e os
  15,21% da nota da parcela. Higor Cazuza conferiu os volumes, as parcelas e as razões dessa janela em
  27/12/2026, com código próprio.
- **Testes:** 56, em `testes/indicadores/test_operacao.py`.

A comparação com o painel atual prova que o porte está certo, e não que cada método
seja o melhor. Ela é de antes da troca do campo do corte: o painel atual usa o GNRa, e os
volumes de corte daqui são menores. A rampa de 3 horas, os 13 dias iguais da semana e a
parcela cortada são contas novas.
