# PLD horário por submercado

Arquivos: `AAAA/AAAA-MM.csv`, um por mês, sem Parquet.

O CSV traz no topo, em linhas que começam com `#`, a licença, a atribuição e
o método. Esta ficha é gerada desse cabeçalho.

## Fonte

- CCEE, PLD horário (https://dadosabertos.ccee.org.br/dataset/pld_horario)

Estado da coleta: estado/ccee.json (arquivo da fonte, URL, SHA-256 e data e hora da coleta).

## Licença

Creative Commons Atribuição 4.0 Internacional (CC BY 4.0), conforme o portal de dados abertos da CCEE.

Atribuição: Fonte: CCEE, Dados Abertos (dadosabertos.ccee.org.br)

## Colunas

| Coluna | Descrição |
|---|---|
| `instante` | Início da hora, em horário de Brasília (UTC-03:00) |
| `submercado` | SE (Sudeste/Centro-Oeste), S (Sul), NE (Nordeste) ou N (Norte) |
| `pld_rs_mwh` | PLD horário, em R$/MWh |
| `qualidade` | completo, parcial ou suspeito; o motivo está em `qualidade/AAAA.csv` |

- Horário: Brasília (UTC-03:00); cada instante marca o início da hora.

## Método

- valores da fonte, sem transformação: um PLD por hora e submercado (SUDESTE = SE, que inclui o Centro-Oeste; SUL = S; NORDESTE = NE; NORTE = N).
- o PLD é calculado pela CCEE a partir do CMO e limitado pelo piso e pelos tetos definidos pela ANEEL para cada ano.

## Revisões

Valores sujeitos a revisão pela fonte. O histórico de cada valor é o histórico do git deste
repositório.
