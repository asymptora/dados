# Geração distribuída por estado e fonte

Arquivos: `AAAA.csv`, um por ano, sem Parquet.

O CSV traz no topo, em linhas que começam com `#`, a licença, a atribuição e
o método. Esta ficha é gerada desse cabeçalho.

## Fonte

- ANEEL, Relação de empreendimentos de geração distribuída (https://dadosabertos.aneel.gov.br/dataset/relacao-de-empreendimentos-de-geracao-distribuida)

## Licença

Open Database License (ODbL) 1.0, conforme o portal de dados abertos da ANEEL; esta base derivada é publicada sob a mesma licença.

Atribuição: Fonte: ANEEL, Dados Abertos (dadosabertos.aneel.gov.br); agregação: Asymptora, asymptora/dados

## Colunas

| Coluna | Descrição |
|---|---|
| `periodo` | Mês de referência do arquivo da ANEEL, `AAAA-MM` |
| `uf` | Sigla do estado |
| `regiao` | Região do estado: Norte, Nordeste, Centro-Oeste, Sudeste ou Sul |
| `fonte` | solar, eolica, termica, hidraulica ou outras (os demais tipos de geração) |
| `empreendimentos` | Número de empreendimentos ativos |
| `potencia_kw` | Potência instalada, em kW |
| `ucs_recebem_credito` | Unidades consumidoras que recebem os créditos |

- Unidades: potência em kW; ucs_recebem_credito: unidades consumidoras que recebem os créditos.

## Método

- soma dos empreendimentos ativos no arquivo do mês de referência (periodo), por estado (SigUF) e fonte (SigTipoGeracao: UFV solar, EOL eolica, UTE termica, CGH hidraulica).

## Revisões

Valores sujeitos a revisão pela fonte. O histórico de cada valor é o histórico do git deste
repositório.
