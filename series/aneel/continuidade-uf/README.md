# DEC e FEC por estado, apurados e limites, ponderados por consumidores

Arquivos: `AAAA.csv`, um por ano, sem Parquet.

O CSV traz no topo, em linhas que começam com `#`, a licença, a atribuição e
o método. Esta ficha é gerada desse cabeçalho.

## Fonte

- ANEEL, Indicadores coletivos de continuidade (https://dadosabertos.aneel.gov.br/dataset/indicadores-coletivos-de-continuidade-dec-e-fec)

## Licença

Open Database License (ODbL) 1.0, conforme o portal de dados abertos da ANEEL; esta base derivada é publicada sob a mesma licença.

Atribuição: Fonte: ANEEL, Dados Abertos (dadosabertos.aneel.gov.br); agregação: Asymptora, asymptora/dados

## Colunas

| Coluna | Descrição |
|---|---|
| `periodo` | `AAAA-MM` (mês), `AAAA` (ano civil) ou `AAAA-MM/AAAA-MM` (12 meses mais recentes) |
| `uf` | Sigla do estado |
| `regiao` | Região do estado: Norte, Nordeste, Centro-Oeste, Sudeste ou Sul |
| `meses` | Quantos meses entraram no período |
| `consumidores` | Consumidores do estado no mês; no ano e nos 12 meses, a média mensal |
| `dec_horas` | DEC apurado, em horas por consumidor |
| `fec_interrupcoes` | FEC apurado, em interrupções por consumidor |
| `dec_limite_horas` | Limite anual de DEC da ANEEL ponderado por consumidores; vazio no mês |
| `fec_limite_interrupcoes` | Limite anual de FEC da ANEEL ponderado por consumidores; vazio no mês |
| `consumidores_acima_dec` | Consumidores em conjuntos acima do limite anual de DEC; só no ano civil completo |
| `consumidores_acima_fec` | Consumidores em conjuntos acima do limite anual de FEC; só no ano civil completo |
| `qualidade` | completo, parcial ou suspeito; um período recebe a pior marca dos meses dele |

- Unidades: DEC em horas por consumidor; FEC em interrupções por consumidor.

## Método

- periodo AAAA-MM: DEC e FEC mensais apurados de cada conjunto, ponderados pelo número de consumidores (NumCon) do conjunto no mês; consumidores, o número publicado.
- quando o número de consumidores de um conjunto fica mais de 5 vezes acima, ou mais de 5 vezes abaixo, da mediana dos meses de cada lado (até 3 de cada), o peso do mês é a mediana dos vizinhos (no mês em que o conjunto nasce ou acaba, só quando fica acima), e a média de consumidores do período usa o peso.
- nesses meses, o DEC e o FEC do conjunto são os publicados ou os refeitos com o peso (publicado x consumidores publicados / peso), os que estiverem mais perto, em razão, das medianas dos vizinhos.
- periodo AAAA e AAAA-MM/AAAA-MM (12 meses mais recentes): soma de cada mês vezes os consumidores dele, dividida pela média mensal de consumidores (Prodist, Módulo 8, item 204); consumidores, a média mensal; meses, quantos entraram.
- limites anuais da ANEEL ponderados pela média de consumidores dos conjuntos do ano do último mês do período (a ANEEL redesenha os conjuntos a cada ano).
- consumidores_acima_*: consumidores em conjuntos cujo valor do ano civil completo, pela mesma conta (item 202) e com duas casas, passou do limite anual; vazio nos demais períodos.
- o estado de cada conjunto é o dos municípios dele (https://dadosabertos.aneel.gov.br/dataset/indqual-municipio). Com municípios em mais de um estado, vale o que tem mais deles; no empate, ou sem município na base, o da distribuidora: o estado com mais empreendimentos de geração distribuída dela (EBO: PB; ENF: RJ).
- meses finais incompletos (algum estado sem dados ou menos de 95% dos consumidores dos 12 meses anteriores) ficam de fora até a ANEEL recebê-los.

## Revisões

Valores sujeitos a revisão pela fonte. O histórico de cada valor é o histórico do git deste
repositório.
