# Cálculos de distribuição

Nota de 29/12/2026. Descreve `indicadores/distribuicao.py` e o arquivo
`distribuicao.json`, gerado por `python -m indicadores montar`. Fontes: as séries
[`continuidade-uf`](../../series/aneel/continuidade-uf/) e
[`gd-uf-fonte`](../../series/aneel/gd-uf-fonte/), da ANEEL.

## O que a regra diz

Lido no [Prodist, Módulo 8, versão 14](https://git.aneel.gov.br/publico/centralconteudo/-/raw/main/procreg/prodist/modulo08/aren20251137_Prodist_modulo_8_v14.pdf),
Anexo VIII da Resolução Normativa ANEEL 956/2021, com a redação da 1.137/2025:

- **DEC e FEC (item 176).** Para cada conjunto de unidades consumidoras, a soma das
  horas (DEC) ou do número (FEC) de interrupções de cada unidade, dividida pelo número
  de unidades faturadas em baixa e média tensão.
- **O que não entra (itens 177 e 187).** Interrupção de menos de 3 minutos, em situação
  de emergência, em dia crítico, por racionamento, por alívio de carga e de origem
  externa à distribuição, entre outras. O DEC comparado com o limite não é, então, todo o
  tempo sem energia.
- **Limite (itens 209 a 212).** Anual, um por conjunto, fixado em resolução da ANEEL
  por comparação entre conjuntos semelhantes. Vale por ano civil.
- **Agregação (itens 201 a 204).** Estado, região e Brasil são médias dos conjuntos
  ponderadas pelas unidades consumidoras. Para juntar meses, cada mês também é
  ponderado: `Σ(DEC do mês × consumidores do mês) ÷ média mensal de consumidores`.

## O que cada conta faz

| Medida | Conta | Unidade | Função |
|---|---|---|---|
| DEC e FEC de estado, região e Brasil | `Σ(valor do mês × consumidores do mês) ÷ média mensal de consumidores`, com todos os estados do grupo | horas; interrupções | `por_estado`, `por_regiao`, `do_brasil` |
| Limites de região e Brasil | média dos limites dos estados, ponderada pelos consumidores de cada um | horas; interrupções | `por_regiao`, `do_brasil` |
| Consumidores acima do limite | consumidores em conjuntos acima do limite de DEC (ou FEC) ÷ todos os consumidores | % | `por_estado`, `por_regiao`, `do_brasil` |
| DEC em % do limite | 100 × DEC do estado ÷ limite do próprio estado | % | `dec_do_limite` |
| Estado mais perto do limite | o maior desses percentuais; acima de 100, o estado já passou do limite | % | `dec_do_limite` |
| Geração distribuída | potência e empreendimentos ativos do último mês, por estado e fonte | MW | `geracao_por_estado` |

## Regras

- **Dois períodos, sem mistura.** DEC, FEC e a distância até o limite usam os 12 meses
  mais recentes. A parcela de consumidores acima do limite usa o último ano civil
  completo, porque o limite é anual e por conjunto.
- **Dado que falta.** Estado sem os 12 meses fica vazio, e a região dele e o Brasil também.
  Limite que falta deixa vazio o limite do grupo. Ano incompleto no meio da série
  continua no eixo, sem valor.
- **Geração distribuída zero.** A relação da ANEEL traz todos os empreendimentos ativos:
  fonte sem linha no estado é zero, e não falta de dado.
- **Código novo.** Fonte que o cálculo não conhece interrompe a conta.
- **Sempre o mais recente.** A série guarda uma janela de 12 meses. `--dia` não vale aqui.

## Limites

- **12 meses contra um limite anual.** A comparação mostra a distância até o limite. Quem diz
  se o conjunto passou dele é o ano civil.
- **Média dentro do limite não quer dizer todos dentro.** Em 2025, o Brasil ficou abaixo
  do limite, e 22,7% dos consumidores estavam em conjuntos acima.
- **Longe do limite não quer dizer menos horas sem energia.** Cada estado tem o seu limite. O do
  Amazonas é de 41,48 horas; o do Piauí, de 17,98.
- **Permissionárias incluídas.** O Brasil aqui junta concessionárias e permissionárias, e dá
  10,28 horas em 2024 e 9,34 em 2025. A ANEEL divulgou 10,24 e 9,30. Só com as concessionárias,
  a mesma conta dá 10,24 e 9,31.

### A agregação do Prodist no lugar da soma dos meses

A série traz o DEC do ano e dos 12 meses como a soma dos meses do estado. O painel atual usa
essa soma. Aqui vale o item 204, por escolha de Janaína Cazuza em 29/12/2026, à espera da
conferência de Higor Cazuza. As duas contas são iguais quando o número de consumidores não muda no período. No Brasil, quase não muda:

| DEC do Brasil, horas | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 08/2025 a 07/2026 |
|---|---|---|---|---|---|---|---|
| Item 204, em uso | 11,590 | 11,849 | 11,223 | 10,460 | 10,282 | 9,344 | 9,082 |
| Soma dos meses | 11,590 | 11,849 | 11,227 | 10,461 | 10,284 | 9,343 | 9,077 |

Por estado muda mais. A maior diferença é a de Roraima em 2021: 26,26 horas pela soma e
27,75 pelo item 204, porque os consumidores passaram de 120 mil para 178 mil no ano. Nenhum
estado muda de lado do limite, em nenhum período.

O item 204 também resiste melhor a um mês com o número de consumidores errado, porque esse
mês pesa pouco. É o caso abaixo: o erro no DEC de Santa Catarina cai de 0,20 para 0,03 hora.

## Falhas da fonte encontradas

O valor da fonte não é alterado. As duas falhas dependem da coleta para serem marcadas.

- **Santa Catarina, 03/2026.** Os 121 conjuntos da Celesc têm um consumidor cada nesse mês; em
  fevereiro somavam 3,48 milhões. O DEC de 12 meses do estado sai em 8,32 horas. Com os consumidores
  de fevereiro, seria 8,29. Como o limite usa os mesmos consumidores, ele também muda.
- **Elektro, 06/2025.** Os 130 conjuntos têm DEC e consumidores, mas não FEC. A coleta exige os três
  e descarta o mês inteiro. Sem os 12 meses, os conjuntos também saem da conta dos consumidores
  acima do limite em 2025. Com eles, e com a correção de arredondamento de
  `fix/consumidores-da-aneel`, a parcela é de 22,98%, e não de 22,65%.

## Conferência

- **Porte:** antes da troca da agregação, os 499 valores do `dados.json` do painel atual, com as
  mesmas séries (`74fe212`), com diferença de até 0,00000000001. O limite do aceite é 0,001.
- **Agregação do Prodist:** 462 valores de estados, regiões e Brasil, de 2020 a 07/2026, refeitos
  dos CSV em Python puro, sem diferença. Do original da ANEEL, por conjunto, o Brasil fica a
  até 0,0001 dos que saem da série.
- **Limites contra as resoluções:** iguais nos 555 conjuntos da Cemig
  ([REA 14.533/2023](https://www2.aneel.gov.br/cedoc/rea202314533ti.pdf)), da Enel São Paulo
  ([REA 14.758/2023](https://www2.aneel.gov.br/cedoc/rea202314758ti.pdf)) e da Equatorial Goiás
  ([REA 14.932/2023](https://www2.aneel.gov.br/cedoc/rea202314932ti.pdf)), em todos os anos de cada
  resolução.
- **Limites e apurados contra o ranking da ANEEL:** o índice de desempenho global de cada
  concessionária, a média das razões entre apurado e limite, refeito para os
  [rankings](https://www.gov.br/aneel/pt-br/centrais-de-conteudos/relatorios-e-indicadores/distribuicao/ranking-de-continuidade/2025)
  de 2021 a 2025. São 232 valores: 214 iguais com duas casas e 219 a até 0,01. Dos 13 restantes, o da
  Elektro em 2025 vem da falha acima. A causa dos outros não foi achada; o maior é o da
  Equatorial Goiás em 2022, com 1,54 contra 1,10.
- **Estado de cada conjunto:** contra a base
  [IndQual Município](https://dadosabertos.aneel.gov.br/dataset/indqual-municipio), da ANEEL. Em
  07/2026, 20 de 3.174 conjuntos, com 0,46% dos consumidores, ficam em outro estado. O maior
  efeito é em Mato Grosso do Sul: 8,60 horas, e não 8,78, em 12 meses.
- **DEC comparável ao limite:** o DEC da ANEEL é a soma das duas parcelas do item 186 nas 179.981
  linhas de 2022 em diante; em 2020 e 2021, 2.863 das 75.001 não fecham.
- **Testes:** 27, em `testes/indicadores/test_distribuicao.py`. As 30 regras trocadas de propósito
  foram acusadas.

Não foram conferidas as resoluções das demais distribuidoras. Falta a conferência de Higor Cazuza
dos valores pelo item 204.
