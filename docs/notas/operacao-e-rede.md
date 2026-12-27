# Cálculos de operação e rede

Nota de 27/12/2026. Descreve `indicadores/operacao.py`, que entrou na `main` com
o dados #46.

## O que cada conta faz

`L` é a carga líquida, em MWmed; `h`, a hora; `d`, o dia. Tudo é soma do SIN, salvo
onde a tabela diz outra coisa.

| Medida | Conta | Unidade | Função |
|---|---|---|---|
| Carga líquida | carga - eólica - solar centralizada - MMGD, da série `carga-liquida-horaria` | MWmed | `carga_liquida_dos_ultimos_dias` |
| Média do dia | média das 24 horas, da carga e da carga líquida | MWmed | `media_por_dia` |
| Menor carga líquida | menor `L(h)` do dia, e a primeira hora em que ocorre | MWmed | `menor_carga_liquida` |
| Maior rampa | maior `L(h) - L(h - n)` do dia, e a hora em que termina; `n` é 1 por padrão | MWmed | `maior_rampa` |
| Geração | soma por fonte, em cada hora | MWmed | `geracao_do_dia` |
| Corte por dia, razão, submercado, estado e mês | soma da energia não gerada, por fonte | MWh | `corte_por_*` |
| Corte por hora do dia | soma de cada hora na janela, dividida pelo número de dias dela | MWh | `corte_por_hora` |
| Intercâmbio | média do dia em cada ligação, no sentido em que ela resulta positiva | MWmed | `intercambio` |
| Diferença de CMO no dia | CMO da hora mais cara - CMO da mais barata, por submercado | R$/MWh | `diferenca_no_dia` |
| Margem da bateria | média das `n` horas mais caras - média das `n` mais baratas / 0,85; `n` é 2 e 4 | R$/MWh | `margem_da_bateria` |

## Regras

- **Dia incompleto.** O dia que `qualidade/` marca como ausente ou parcial na
  carga ou na geração, e que a fonte não corrigiu, fica fora das contas de carga,
  carga líquida e geração. O mesmo vale se faltar alguma das 24 horas. O painel
  procura o último dia completo até 7 dias para trás e informa os que pulou.
- **Rampa na virada do dia.** As primeiras horas usam o dia anterior. Se ele
  falta, essas horas não entram.
- **Corte zero e corte desconhecido.** Dia coletado e sem corte vale zero. Mês sem
  arquivo e dia depois da última coleta ficam vazios. O último dia de cada fonte
  vem de `estado/coleta.json`. O ONS apura a solar desde 04/2024.
- **Código novo.** Razão, submercado ou hora que o cálculo não conhece interrompe
  a conta, para não sair da soma sem aviso.
- **Intercâmbio.** Até 2025, o par de submercados é fixo e o sinal dá o sentido;
  desde 2026, o par segue o fluxo. O cálculo põe cada ligação em uma ordem só,
  com sinal, antes da média.
- **Bateria.** Para vender 1 MWh, a bateria compra 1/0,85 MWh. A eficiência de
  ida e volta de 85% é a do NREL, Annual Technology Baseline 2024.

## Limites

- A MMGD é estimada pelo ONS. A carga líquida e a rampa herdam essa incerteza.
- O corte ainda usa o campo GNRa, que inclui geração que a usina não tinha como
  entregar. A troca pelo campo final está em
  [`parcela-cortada.md`](parcela-cortada.md).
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
- **Testes:** 29, em `testes/indicadores/test_operacao.py`.

As contas são as do painel atual. A comparação prova que o porte está certo, e
não que cada método seja o melhor: a rampa de 3 horas, a referência de 13 dias
iguais da semana e o campo final do corte são mudanças à parte.
