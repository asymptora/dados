# Formato dos arquivos de página

Cada página do site lê um arquivo JSON, gerado a partir das séries deste
repositório. Esta pasta diz que forma ele tem. A página formata e desenha; não
calcula.

| Arquivo | Página | Esquema |
|---|---|---|
| `dia/AAAA-MM-DD.json` | SIN no dia, um por dia fechado | [`dia.schema.json`](dia.schema.json) |
| `recentes.json` | Valores mais recentes | [`recentes.schema.json`](recentes.schema.json) |
| `preco.json` | Preço | [`preco.schema.json`](preco.schema.json) |
| `operacao.json` | Operação e rede | [`operacao.schema.json`](operacao.schema.json) |
| `hidrologia.json` | Hidrologia | [`hidrologia.schema.json`](hidrologia.schema.json) |
| `distribuicao.json` | Distribuição | [`distribuicao.schema.json`](distribuicao.schema.json) |

O que é comum está em [`comum.schema.json`](comum.schema.json), em JSON Schema
2020-12. O esquema de cada página lista os indicadores, os gráficos, as séries de
cada gráfico e as tabelas. Nome a mais ou a menos é erro.

## Regras

- **Valor que falta é `null`**, nunca zero. Indicador, referência, série ou tabela
  sem nenhum valor traz `motivo`.
- **`licencas`** tem um item por fonte da página, com a atribuição. O que deriva da
  ANEEL sai em ODbL.
- **Etiqueta:** `publicado`, `preliminar`, `estimado` ou `calculado`.
- **Unidade separada do nome.** Potência em GW, energia em GWh, preço em R$/MWh. A
  tabela `carga-liquida-7-dias` fica em MWmed, como o CSV público que ela mantém.
- **Até seis casas decimais.** Quem arredonda para o leitor é a página.
- **Um gráfico por quadro.** Quatro submercados são quatro gráficos, com o mesmo
  começo de nome: `armazenamento-se-co`, `armazenamento-s`, `armazenamento-ne` e
  `armazenamento-n`. A escala comum é da página.
- **Faixa:** as séries `minimo`, `mediana` e `maximo`, ao lado de `atual`.
- **Posição na faixa:** todo indicador com valor e faixa traz `posicao`, porque a
  página não calcula. `percentil` é a parcela da amostra com valor menor.
- **Intervalo de uma média** traz o método, o número de sorteios e a semente. Os três
  são fixos: o mesmo dado dá sempre o mesmo intervalo.
- **`linhas`** traz as linhas fixas: piso, limite, média.
- **Piso na virada do ano:** quando os 30 dias cruzam dois anos, `linhas` traz `piso`, do ano
  do dia da página, e `piso_AAAA`, do ano anterior. Cada dia vale pelo piso do seu ano.
- **Mesma janela na virada do ano:** quando os 30 dias cruzam dois anos, o rótulo traz os dois,
  `2026/27`, em `cmo-na-mesma-janela` e na `descricao` da faixa dos indicadores de Preço. Fora
  disso, é o ano só.
- **`dia`** é o último dia em que todos os conjuntos da página estão completos.
- **`metodo`** é o endereço da ficha, `/metodo/<nome>/`, ou `null` se ela não
  existir.
- **Nomes** em português, minúsculas, sem acento. Os textos (`rotulo`, `recorte`,
  `descricao`, `motivo`) têm acento e podem ir para a tela.

O JSON Schema não expressa quatro regras, conferidas em `testes/test_esquemas.py`:
as fontes de `licencas` são as de `situacao`; cada série tem um valor por item do eixo; cada linha de tabela tem uma célula por
coluna; o período não termina antes de começar, e a faixa vai do mínimo ao máximo.

## Exemplos

[`exemplos/`](exemplos/) tem um arquivo por página, para a página ser montada antes
de o cálculo existir. Os valores são de 23/12/2026, o último dia com todas as séries
completas em 26/12/2026; em Valores mais recentes, os de 26/12. Saíram do cálculo do
site atual sobre os dados `1f04902`, menos cinco: o PLD médio de 26/12 e a carga média
de 24/12, que são a média das 24 horas da série; a rampa de 3 horas, calculada pelos
dois autores, cada um por um caminho; e a razão de captura por mês, sobre o PLD, e a
afluência de 30 dias, sobre a MLT do período, que saem de `indicadores/` sobre os
mesmos dados. Todos foram refeitos, com diferença máxima de
0,000005. O de Distribuição foi refeito em 29/12, com a versão 1.1, por `indicadores/`
sobre os dados `a924a29`. O que ainda não é calculado está como `null`, com o motivo. Não são
atualizados e não servem de fonte.

## Mudar o formato

O arquivo comum e os blocos de Preço, Hidrologia, Valores mais recentes e SIN no
dia são de Higor Cazuza; os de Operação e rede e de Distribuição, de Janaína
Cazuza. Toda mudança é aprovada pelos dois. `versao_do_esquema` passa a `1.1`
quando só acrescenta e a `2.0` quando quebra.
