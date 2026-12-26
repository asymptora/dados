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
- **Etiqueta:** `publicado`, `preliminar`, `estimado` ou `calculado`.
- **Unidade separada do nome.** Potência em GW, energia em GWh, preço em R$/MWh.
- **Até seis casas decimais.** Quem arredonda para o leitor é a página.
- **Um gráfico por quadro.** Quatro submercados são quatro gráficos, com o mesmo
  começo de nome: `armazenamento-se-co`, `armazenamento-s`, `armazenamento-ne` e
  `armazenamento-n`. A escala comum é da página.
- **Faixa:** as séries `minimo`, `mediana` e `maximo`, ao lado de `atual`.
- **`linhas`** traz as linhas fixas: piso, limite, média.
- **`metodo`** é o endereço da ficha, `/metodo/<nome>/`, ou `null` se ela não
  existir.
- **Nomes** em português, minúsculas, sem acento. Os textos (`rotulo`, `recorte`,
  `descricao`, `motivo`) têm acento e podem ir para a tela.

## Mudar o formato

O arquivo comum e os blocos de Preço, Hidrologia, Valores mais recentes e SIN no
dia são de Higor Cazuza; os de Operação e rede e de Distribuição, de Janaína
Cazuza. Toda mudança é aprovada pelos dois. `versao_do_esquema` passa a `1.1`
quando só acrescenta e a `2.0` quando quebra.
