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
| DEC, FEC e limites do estado | a linha do ano ou dos 12 meses da série, que já segue os itens 202 e 204 | horas; interrupções | `por_estado` |
| DEC, FEC e limites de região e Brasil | média das linhas dos estados, ponderada pela média mensal de consumidores de cada um, com todos os estados do grupo | horas; interrupções | `por_regiao`, `do_brasil` |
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
- **Período da geração distribuída.** O mês é o de referência do arquivo da ANEEL. Quando o arquivo
  chega antes de o mês acabar, o período vai até o dia em que a coleta o recebeu (`coletado_em`, em
  `estado/distribuicao.json`). O arquivo de 12/2026 chegou em 27/12, e dizer "até 31/12" prometia
  quatro dias que ele não cobre. Função `ate_o_arquivo`.
- **Código novo.** Fonte que o cálculo não conhece interrompe a conta.
- **Sempre o mais recente.** A série guarda uma janela de 12 meses. `--dia` não vale aqui.

## Limites

- **12 meses contra um limite anual.** A comparação mostra a distância até o limite. Quem diz
  se o conjunto passou dele é o ano civil.
- **Média dentro do limite não quer dizer todos dentro.** Em 2025, o Brasil ficou abaixo
  do limite, e 23,0% dos consumidores estavam em conjuntos acima.
- **Longe do limite não quer dizer menos horas sem energia.** Cada estado tem o seu limite. O do
  Amazonas é de 41,48 horas; o do Piauí, de 17,98.
- **Permissionárias incluídas.** O Brasil aqui junta concessionárias e permissionárias, e dá
  10,28 horas em 2024 e 9,33 em 2025. A ANEEL divulgou 10,24 e 9,30. Só com as concessionárias,
  a mesma conta dava 10,24 e 9,31 antes da mudança de método da série, e não foi refeita depois.

### Por que a linha do período, e não as dos meses

A série traz a linha de cada mês e a do ano ou dos 12 meses. A do período já segue o item 204 e
protege a conta contra consumidores errados na fonte
([`continuidade.md`](continuidade.md)). A do mês mantém o número publicado. Quem junta os meses
pelos consumidores deles traz o erro de volta:

| 08/2025 a 07/2026, horas | Linha do período, em uso | Meses juntados pelo item 204 | Soma dos meses |
|---|---|---|---|
| DEC do Brasil | 9,079 | 9,083 | 9,087 |
| DEC de Santa Catarina | 8,290 | 8,342 | 8,287 |

Fora Santa Catarina nesses 12 meses, as duas primeiras contas diferem em até 0,0011 hora em
qualquer estado, de 2020 a 07/2026. Para região e Brasil, a média das linhas dos estados pela média de
consumidores de cada um é a mesma conta do item 204.

A soma dos meses, usada no painel atual, muda mais por estado. A maior diferença é a de Roraima
em 2021: 26,26 horas pela soma e 27,75 pelo item 204, porque os consumidores passaram de 120 mil
para 178 mil no ano.

## Falhas da fonte encontradas

O valor da fonte não é alterado. A série marca as duas na coluna `qualidade`.

- **Santa Catarina, 03/2026.** Os 121 conjuntos de uma distribuidora têm um consumidor cada nesse mês; em
  fevereiro somavam 3,48 milhões. A série troca o peso do mês pela mediana dos vizinhos, e o DEC
  de 12 meses sai em 8,29 horas.
- **São Paulo e Mato Grosso do Sul, 06/2025.** Os 130 conjuntos de uma distribuidora têm DEC e
  consumidores, mas não FEC. Entram na conta do DEC, e os dois estados ficam como `parcial`.

A tabela dos estados do arquivo da página traz a marca da linha dos 12 meses, em `qualidade`.

## Conferência

- **Porte:** antes da troca da agregação, os 499 valores do `dados.json` do painel atual, com as
  mesmas séries (`74fe212`), com diferença de até 0,00000000001. O limite do aceite é 0,001.
- **Agregação do Prodist:** as 2.349 linhas da série refeitas do original da ANEEL, por conjunto, em
  código próprio, sem diferença. Os valores de estado, região e Brasil da linha do período, contra os
  meses juntados pelo item 204, ficam a até 0,0012 hora fora o caso de Santa Catarina.
- **Limites contra as resoluções:** iguais nos 555 conjuntos de três distribuidoras, em todos os anos das
  resoluções [REA 14.533/2023](https://www2.aneel.gov.br/cedoc/rea202314533ti.pdf),
  [REA 14.758/2023](https://www2.aneel.gov.br/cedoc/rea202314758ti.pdf) e
  [REA 14.932/2023](https://www2.aneel.gov.br/cedoc/rea202314932ti.pdf).
- **Limites e apurados contra o ranking da ANEEL:** o índice de desempenho global de cada
  concessionária, a média das razões entre apurado e limite, refeito para os
  [rankings](https://www.gov.br/aneel/pt-br/centrais-de-conteudos/relatorios-e-indicadores/distribuicao/ranking-de-continuidade/2025)
  de 2021 a 2025. São 232 valores: 214 iguais com duas casas e 219 a até 0,01. Dos 13 restantes, um,
  de 2025, vem da falha de 06/2025, acima. A causa dos outros 12 não foi achada; a maior diferença é de
  1,54 contra 1,10, em 2022.
- **Estado de cada conjunto:** a série usa a maioria dos municípios do conjunto na base
  [IndQual Município](https://dadosabertos.aneel.gov.br/dataset/indqual-municipio), da ANEEL. O maior
  efeito é em Mato Grosso do Sul: 8,60 horas, e não 8,78, em 12 meses.
- **DEC comparável ao limite:** o DEC da ANEEL é a soma das duas parcelas do item 186 nas 179.981
  linhas de 2022 em diante; em 2020 e 2021, 2.863 das 75.001 não fecham.
- **Testes:** 30, em `testes/indicadores/test_distribuicao.py`. Na troca para a linha do período, as 12
  regras trocadas de propósito foram acusadas.

Higor Cazuza refez os valores pelo item 204 e propôs o uso da linha do período. Não foram conferidas
as resoluções das demais distribuidoras.
