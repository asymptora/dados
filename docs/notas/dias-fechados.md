# Dias fechados

Nota de 27/12/2026, atualizada em 01/01/2027. Código em [`indicadores/dia.py`](../../indicadores/dia.py), formato em
[`esquemas/dia.schema.json`](../../esquemas/dia.schema.json).

A página de um dia não muda sozinha. Cada dia tem um arquivo em `dias/AAAA-MM-DD.json`, com
tudo o que a página mostra, inclusive as faixas históricas. Ele só muda com uma versão nova,
que diz o que mudou.

## Quando fecha

Um dia fecha quando carga, geração, cortes, CMO, PLD, reservatório e intercâmbio dele estão
publicados e completos, pela regra de `qualidade/`. Se a fonte não corrige uma falta em sete
dias, contados do próprio dia, ele fecha com a lacuna escrita em `fechamento.lacunas`. Com a
fonte fora do ar, ou com falha na nossa coleta, o dia espera: não se sabe se ela publicou.

## Versões

| Versão | Quando |
|---|---|
| 1 | No fechamento |
| 2 | Em até sete dias depois do fechamento: na data, ou antes, quando o dia é reaberto |
| 3 | 30 dias depois do fechamento |
| 4 em diante | Quando a fonte faz uma revisão relevante que muda a página |

- Os prazos contam dias, e não horas.
- As versões 2 e 3 saem mesmo sem mudança: dizem que o dia foi conferido de novo.
- Quando a página de um dia está errada e a fonte já corrigiu o dado, o dia é reaberto sem esperar
  a data: `python -m indicadores fechar --reabrir AAAA-MM-DD`. Sai a versão seguinte, com a lista do
  que mudou. As outras datas continuam a contar do fechamento: a versão 2 que saiu antes não sai de
  novo aos sete dias, e a 3 sai aos 30. O comando para com erro, sem gravar nada, se o dia ainda não
  fechou ou se ainda falta dado dele. Se nada muda na página, não há versão nova.
- Revisão relevante é a que tem `relevante` igual a `sim` em `revisoes/AAAA.csv`: mais de 1% do
  total de um mês, ou mais de 0,5 ponto percentual da energia armazenada. Vale para o dia e para
  os períodos das faixas dele: 91 dias antes, e a mesma data em dez anos no reservatório.
- `fechamento.anteriores` lista as versões passadas. Em cada uma, `mudou` diz o que mudou depois
  dela, com duas casas. Mudança menor que isso não é escrita.

## O que cada número é

- **Carga média:** a média das 24 horas do SIN, contra os 13 dias iguais da semana anteriores,
  só com dias completos. Feriado conta como o dia da semana que é.
- **Corte eólico e solar:** a energia não gerada final do ONS (GNRaf), contra os 30 dias até a
  data. Os dias da faixa estão em estágios diferentes de revisão, e o arquivo avisa.
- **Energia armazenada:** a do SIN, contra a mesma data nos dez anos anteriores.
- **Quadro de revisões:** a primeira publicação do corte contra o valor na data da versão, nos
  sete dias até o dia. Só entra o dia cuja primeira publicação foi vista com o valor final.

## Os dias de 19 a 26/12/2026

A coleta ainda não fechava os dias. A versão 1 deles foi montada em 27 e 29/12/2026 com os dados da
coleta em que cada dia ficou completo: as séries do commit em `commit_dos_dados` e os originais
dos cortes que aquela coleta guardou na versão `dados-2026-12`. De 24/12 em diante, o corte final já
está nas séries. `gerado_em` diz quando o arquivo
foi montado, e `fechado_em`, a coleta.

| Dia | Coleta que o completou | Commit |
|---|---|---|
| 19, 20 e 21/12 | 23/12, 13h07 | `13b6f82` |
| 22/12 | 23/12, 21h38 | `d15791f` |
| 23/12 | 25/12, 13h07 | `c1be0b1` |
| 25/12 | 28/12, 13h07 | `04bc85c` |
| 24 e 26/12 | 28/12, 21h38 | `449abd0` |

Os dias 19 a 21 já tinham carga e geração antes. Eles fecham em 23/12 porque é a primeira coleta
em que o ONS publicou o corte final. Pelo mesmo motivo, não entram no quadro de revisões: não se
sabe qual foi o primeiro valor final deles.

## Como foi conferido

- Os dias 19 a 23 foram refeitos por outro código, direto das séries de cada commit e dos
  originais dos cortes: 915 comparações, com diferença de até 0,000009. Os dias 24 a 26, em Python
  puro: 570 comparações, com diferença de até 0,000001.
- Com a data simulada em 15/06/2027 e em 02/01/2028, os dias de 2026 continuam lá, com os mesmos
  números. Uma segunda execução seguida não grava nada.

## Limites

- Uma revisão do PLD pela CCEE não entra em `revisoes/`: depois da versão 3, ela não gera uma
  versão nova.
- Entre as versões 1 e 3, uma revisão espera a próxima data do calendário.
