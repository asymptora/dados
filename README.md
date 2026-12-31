# Asymptora: dados

Dados públicos do setor elétrico brasileiro coletados para o
[www.asymptora.com](https://www.asymptora.com): os coletores, as séries
coletadas e uma ficha de dados por série.

Copyright (c) 2026 Higor Cazuza e Janaína Cazuza.

## Licenças

O código é MIT. Os dados não: cada pasta tem a sua licença, e cada arquivo de
dados traz a licença e a atribuição dentro dele (linhas de comentário no topo
do CSV, metadados chave-valor no Parquet).

| Pasta | Conteúdo | Licença |
|---|---|---|
| `coletor/`, `indicadores/`, `deposito/`, `testes/`, `.github/` | Código dos coletores, dos cálculos, do depósito e da automação | MIT (`LICENSE`) |
| `series/ons/` (exceto `carga-liquida-horaria/`) | Séries do ONS agregadas por subsistema e hora (ou dia) e cortes por usina e dia | A da fonte: Creative Commons Atribuição (CC BY), ONS |
| `series/ons/carga-liquida-horaria/` | Série própria, calculada a partir de dados do ONS | CC BY 4.0, Asymptora, com atribuição ao ONS |
| `series/ccee/pld-horario/` | PLD horário por submercado, sem transformação | A da fonte: CC BY 4.0, CCEE |
| `manifesto/`, `estado/` | Registro dos arquivos da fonte e estado da coleta | CC BY 4.0, Asymptora |
| `referencias/` | Limites do PLD por ano, com o ato da ANEEL, e glossário em português e inglês | CC BY 4.0, Asymptora |
| `revisoes/` | O que a fonte mudou depois de publicado | CC BY 4.0, Asymptora, com atribuição ao ONS |
| `qualidade/` | Dias em que a fonte publicou dado ausente, parcial ou suspeito | CC BY 4.0, Asymptora, com atribuição ao ONS e à CCEE |
| `dias/` | Um arquivo por dia fechado, com versões | CC BY 4.0, Asymptora, com atribuição ao ONS e à CCEE |
| Anexos das releases `dados-AAAA-MM` | Arquivos originais da fonte | A da fonte, em [`docs/LICENCAS-DOS-ORIGINAIS.md`](docs/LICENCAS-DOS-ORIGINAIS.md) |

As séries derivadas de dados da ANEEL (`series/aneel/`) são publicadas sob a
Open Database License (ODbL) 1.0, com atribuição à ANEEL; a licença está no topo
de cada arquivo. Só agregados por estado: nenhuma distribuidora, pessoa ou
empreendimento é identificado.

## Citar

Os autores, o título e a versão estão em [`CITATION.cff`](CITATION.cff), que o GitHub lê em
"Cite this repository". Cada versão (`AAAA.MM`) é um depósito no Zenodo, na comunidade
[Asymptora](https://zenodo.org/communities/asymptora), com DOI próprio; as publicadas estão em
[`deposito/versoes.json`](deposito/versoes.json). Cite também a fonte original de cada série.

Entre uma versão e outra, o commit identifica os dados: é ele que as páginas do site e os
[notebooks](https://github.com/asymptora/metodos) declaram.

## Dados pessoais e pedido de retirada

As séries só trazem agregados. Os originais são cópias do que a fonte publicou e
podem conter dado pessoal, como o CPF no nome empresarial de um microempreendedor
individual. Eles são guardados para que cada número possa ser refeito e conferido.

Quem encontrar um dado pessoal seu nesses arquivos pode pedir a retirada pelo
e-mail higor@asymptora.com, dizendo o nome do arquivo e o que quer retirar, sem
enviar documento. Se o pedido proceder, o anexo sai da versão pública, e o
registro guarda o SHA-256 e a data da retirada. As séries não mudam. A correção na
origem precisa ser pedida à própria fonte.

## O que tem aqui

| Pasta | Série | Fonte (ONS) |
|---|---|---|
| [`series/ons/cmo-horario/`](series/ons/cmo-horario/) | CMO horário por subsistema | `cmo-semi-horario` |
| [`series/ons/carga-horaria/`](series/ons/carga-horaria/) | Carga horária por subsistema | `curva-carga` |
| [`series/ons/geracao-horaria/`](series/ons/geracao-horaria/) | Geração horária por subsistema e fonte | `geracao-usina-2` |
| [`series/ons/carga-liquida-horaria/`](series/ons/carga-liquida-horaria/) | Carga líquida e rampa por subsistema e no SIN | `curva-carga`, `geracao-usina-2` |
| [`series/ons/cortes-usina-diario/`](series/ons/cortes-usina-diario/) | Cortes eólicos e solares por usina e dia | `restricao_coff_eolica_usi`, `restricao_coff_fotovoltaica` |
| [`series/ons/cortes-horario/`](series/ons/cortes-horario/) | Cortes por subsistema, hora e razão | os mesmos |
| [`series/ons/geracao-apurada-horaria/`](series/ons/geracao-apurada-horaria/) | Geração verificada das usinas eólicas e solares com apuração de restrição | os mesmos |
| [`series/ons/ear-diario/`](series/ons/ear-diario/) | Energia armazenada diária por subsistema | `ear-diario-por-subsistema` |
| [`series/ons/ena-diario/`](series/ons/ena-diario/) | Energia natural afluente diária por subsistema | `ena-diario-por-subsistema` |
| [`series/ons/intercambio-horario/`](series/ons/intercambio-horario/) | Intercâmbio horário entre subsistemas | `intercambio-nacional` |
| [`series/aneel/continuidade-uf/`](series/aneel/continuidade-uf/) | DEC e FEC por estado, apurados e limites, ponderados por consumidores | ANEEL, indicadores coletivos de continuidade |
| [`series/aneel/gd-uf-fonte/`](series/aneel/gd-uf-fonte/) | Geração distribuída por estado e fonte, por mês de referência | ANEEL, relação de empreendimentos de GD |
| [`series/ccee/pld-horario/`](series/ccee/pld-horario/) | PLD horário por submercado (CCEE, desde 2021) | CCEE, `pld_horario` |

Cada série do ONS e da CCEE tem um CSV por mês, `AAAA/AAAA-MM.csv`; as da ANEEL
têm um por ano, `AAAA.csv`. A ficha de dados (`README.md` da pasta) traz a
fonte, a licença, as colunas e o método. Os horários são de Brasília (UTC-03:00).

A coluna `qualidade` diz se o dia está `completo`, `parcial` ou `suspeito`. O
motivo, e os dias sem dado, estão em [`qualidade/`](qualidade/).

O ano inteiro de cada série do ONS também sai em Parquet, com os mesmos valores,
como anexo da versão
[`series-parquet`](https://github.com/asymptora/dados/releases/tag/series-parquet),
com o nome `<serie>-AAAA.parquet`. Os anexos são trocados a cada coleta com dado
novo.

**Mudança de endereço.** Os arquivos anuais das séries do ONS e da CCEE (`AAAA.csv` e
`AAAA.parquet`) saíram do repositório em 27/12/2026, sem perda de linhas. Ver
[`CHANGELOG.md`](CHANGELOG.md).

Valores sujeitos a revisão pela fonte: o ONS revisa dados já publicados. O
histórico de cada valor é o histórico do git deste repositório.

## Como os dados chegam aqui

- **Agendamento.** A coleta roda nos runners do GitHub nas janelas de 13h e
  de 21h30 de Brasília, às 13h07 e às 21h37. Quem dispara cada tentativa é um
  Worker da Cloudflare, por `workflow_dispatch`, porque o agendamento do
  próprio GitHub não entregou as execuções deste repositório. Se a fonte
  ainda não publicou o dia esperado, tenta de novo uma hora depois, até três
  vezes.
- **Só agregados no git.** Os arquivos por usina do ONS têm dezenas de MB por
  mês; aqui ficam só as séries agregadas. Cada arquivo da fonte é registrado
  no [manifesto](manifesto/ons/) (URL, SHA-256, data e hora da coleta), e o
  original vai como anexo da release mensal `dados-AAAA-MM`, só quando o hash
  muda. Até 26/12/2026, o do ONS era regravado em Parquet (zstd) antes de ir:
  os valores são os mesmos, mas o SHA-256 do manifesto não confere com o anexo.
  Os originais da CCEE e da ANEEL vão para a mesma release, e o nome do anexo e
  o SHA-256 ficam em [`estado/ccee.json`](estado/ccee.json) e
  [`estado/distribuicao.json`](estado/distribuicao.json). O original é
  guardado inteiro, mesmo quando o cálculo usa poucas colunas; os da geração
  distribuída coletados até 20/12/2026 não foram guardados.
- **Dado pessoal no original da ANEEL.** O arquivo de geração distribuída é
  guardado como a ANEEL o publica. Para pessoas físicas, ela oculta o nome e
  parte do CPF e do CEP. Para empresas, publica o nome empresarial e o CNPJ, e o
  nome de parte dos microempreendedores individuais traz o CPF do titular, pelo
  padrão usado até 2022: eram 1.460 de 4,9 milhões de linhas em 26/12/2026. O
  cálculo não lê nome nem documento de titular, e as séries não trazem nenhum
  dos dois.
- **Cortesia com os portais.** Os portais do ONS, da CCEE e da ANEEL proíbem
  `/api/` no robots.txt e pedem 10 segundos entre requisições. Os coletores
  leem os links dos arquivos na página pública de cada conjunto, nunca na API,
  e esperam 10 segundos entre uma página e outra.
- **O que é baixado.** A coleta lista a pasta de cada conjunto no bucket
  público do ONS e compara o ETag de cada arquivo com o do manifesto. Só o
  que é novo ou foi trocado na fonte é baixado, de qualquer ano.
- **Validação.** Cada arquivo da fonte é conferido contra o esquema esperado.
  Também bloqueiam o conjunto: linha repetida, número que não é finito, data
  fora do período do arquivo, menos dias que a versão anterior e menos de 90%
  das linhas dela. O manifesto guarda as linhas e os dias de cada arquivo. Se a
  redução for uma correção da fonte, uma carga inicial do conjunto, pedida à
  mão, aceita a versão menor.
  Se um arquivo não passa, ou se a fonte não responde, o conjunto fica como
  estava, os outros são gravados e abre-se uma issue, que se fecha sozinha
  quando uma coleta volta a passar.
- **Revisões.** Quando a fonte muda um dia já coletado,
  [`revisoes/`](revisoes/) guarda o que mudou: `AAAA.csv` tem uma linha por
  arquivo, série e grandeza, com as somas de antes e de depois;
  `cortes-por-dia.csv` tem cada valor que o corte de um dia já teve, desde
  19/12/2026. Mais de 1% do total de um mês, ou de 0,5 ponto percentual da
  energia armazenada, abre a issue `revisao-fonte`; os últimos sete dias não
  contam, porque o ONS os consolida em toda coleta.
- **Qualidade.** Dado suspeito é publicado e marcado, nunca apagado.
  `qualidade/AAAA.csv` tem uma linha por dia, conjunto, grandeza e motivo, com a
  situação: `ausente` (sem dado), `parcial` (faltam horas ou o valor fica muito
  abaixo dos dias vizinhos) ou `suspeito` (valor inesperado, como geração
  negativa, reservatório acima de 115%, CMO acima de R$ 10.000/MWh ou valor que
  não combina com os dias vizinhos).
  `detectado_em` é quando a coleta viu o caso, e `resolvido_em`, quando a fonte
  o corrigiu; a linha fica.
  Nas séries do ONS e da CCEE, a coluna `qualidade` traz a marca de cada linha.
  Na carga líquida, a hora em que falta a eólica, a solar ou a MMGD fica vazia.
- **Gravação.** Só os workflows de coleta gravam no `main`, com o GitHub App
  `asymptora-dados`, com a mensagem "coleta AAAA-MM-DD 13h" (ou 21h30) e
  ", tentativa N" numa nova tentativa. Toda execução grava, com ou sem dado
  novo: sem dado novo, a mensagem traz o resultado ("coleta ... (fonte sem
  atualização)"). Cada gravação reconstrói o site. O resto entra por pull
  request.
- **Verificação.** As fontes são verificadas duas vezes por dia, às 13h07 e às
  21h37 de Brasília, com até três novas tentativas, uma por hora.
  [`estado/verificacao.json`](estado/verificacao.json) guarda o horário da
  última verificação e o resultado de cada fonte (ONS, CCEE e ANEEL): "dado
  novo", "fonte sem atualização" ou "falha", e quando chegou o último dado novo
  de cada uma. O prazo de cada janela é a última tentativa agendada mais
  1 h: 17h07 para a janela das 13h07 e 1h37 para a das 21h37 (20h07 e 4h37
  UTC). Quando o prazo passa com a janela sem verificação ou com a
  verificação em falha, ou quando o último dado novo passa de 36 horas, abre
  a issue `coleta-atrasada` (uma só), que se fecha sozinha quando normaliza.
- **Situação de cada conjunto.** [`estado/fontes.json`](estado/fontes.json)
  tem uma entrada por conjunto do ONS, da CCEE e da ANEEL, com a situação e o
  motivo: `em_dia`, `aguardando` (ainda há tentativa na janela), `nao_publicou`
  (a fonte respondeu sem o dia esperado), `incompleto` (o último dia veio com
  falta de horas ou de parcelas), `fora_do_ar` (nenhuma tentativa teve
  resposta) ou `falha_nossa` (o processo daqui parou ou recusou o arquivo).
  `esperado_ate` vem do comportamento observado da fonte, não de um prazo dela;
  fica vazio na ANEEL, que publica por mês, sem dia certo. `ultimo_completo` é o
  último dia sem falta de dado.
- **Estado.** [`estado/coleta.json`](estado/coleta.json) diz quando foi a
  última coleta com dados novos (`concluida_em`), quando foi a última
  verificação da fonte (`verificada_em`) e até que dia cada conjunto está
  coberto; o site mostra os dois horários e calcula o frescor no navegador.
- **CCEE.** A cada janela, `python -m coletor ccee` baixa o arquivo do ano do
  conjunto `pld_horario`. O robots.txt do portal proíbe `/api/` e pede 10
  segundos entre pedidos: o coletor lê os links na página pública do conjunto,
  espera 10 segundos entre um pedido e outro e se identifica pelo User-Agent
  `Asymptora-dados/1.0`, com contato. Arquivo igual ao anterior não gera commit. Cada dia precisa ter
  24 horas nos quatro submercados, e cada valor, ficar entre o piso e o teto
  horário do ano ([`referencias/limites-pld.csv`](referencias/limites-pld.csv));
  senão, a série fica como estava e a verificação registra a falha.
- **ANEEL, Distribuição.** Uma vez por semana (`distribuicao.yml`),
  `python -m coletor distribuicao` baixa DEC, FEC, limites e a relação de
  empreendimentos de geração distribuída, pelos links da página pública de
  cada conjunto (o robots.txt do portal proíbe `/api/`), com 10 segundos entre
  pedidos, e grava só agregados por estado.
- **ANEEL.** A cada janela, a coleta também consulta a página pública dos conjuntos
  no portal de dados abertos da ANEEL, de que dependem os coletores do par 2 (#33).
  [`estado/aneel.json`](estado/aneel.json) diz se o portal está no ar e desde
  quando, e só muda quando ele cai ou volta. Com 48 horas fora do ar, abre-se
  uma issue com o rótulo `fonte-aneel` e o erro; ela se fecha quando o portal
  volta a responder. O portal fora do ar nunca interrompe a coleta do ONS.
- **Publicação.** Depois de cada gravação (coleta com novidade ou verificação da janela), o GitHub App
  `asymptora-publicacao` inicia o deploy do site, que publica a partir do
  `main` do site e lê os dados deste repositório. Duas horas depois de cada
  janela, outro workflow confere se o site mostra a última verificação e abre
  uma issue quando não mostra.
- **Credenciais.** Os dois Apps e a troca das chaves estão descritos em
  [`docs/runbooks/github-apps.md`](docs/runbooks/github-apps.md).

## Rodar localmente

```bash
python3.12 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.txt -r requirements-testes.txt
.venv/bin/python -m unittest discover -s testes -t .
.venv/bin/python -m coletor coletar           # o que é novo ou mudou na fonte
.venv/bin/python -m coletor coletar --carga-inicial
.venv/bin/python -m coletor coletar --carga-inicial --somente ear-diario-por-subsistema ena-diario-por-subsistema
.venv/bin/python -m coletor situacao          # a situação de cada conjunto, do que a última coleta deixou em .bruto/
.venv/bin/python -m coletor fichas            # regera as fichas de dados
.venv/bin/python -m coletor parquet           # o Parquet anual, em .bruto/series-parquet/
.venv/bin/python -m coletor qualidade --tudo  # refaz qualidade/ para todos os anos
.venv/bin/python -m coletor conferencia       # dias em que uma fonte do ONS veio incompleta (só lê)
```

No GitHub, o workflow `coleta` tem as mesmas opções nas entradas
`carga_inicial` e `somente` (ids separados por espaço). Um id desconhecido
para o workflow antes da coleta. A carga inicial baixa e confere tudo de novo; a coleta
normal já percebe sozinha quando a fonte republica períodos antigos.

A regra da conferência e o que ela encontrou no histórico estão em
[`docs/notas/conferencia-e-balanco.md`](docs/notas/conferencia-e-balanco.md).

O método da parcela cortada e do volume de cortes, com as alternativas comparadas,
está em [`docs/notas/parcela-cortada.md`](docs/notas/parcela-cortada.md).
As contas de `indicadores/operacao.py` estão em
[`docs/notas/operacao-e-rede.md`](docs/notas/operacao-e-rede.md), e as de
`indicadores/distribuicao.py`, em [`docs/notas/distribuicao.md`](docs/notas/distribuicao.md).
O que as contas de preço e hidrologia fazem com um valor suspeito está em
[`docs/notas/valores-suspeitos.md`](docs/notas/valores-suspeitos.md).

Os cálculos de `indicadores/`, e os testes deles, pedem também
`.venv/bin/pip install --require-hashes -r requirements-indicadores.txt`.

Para gerar os arquivos das páginas, no formato de [`esquemas/`](esquemas/):

```sh
.venv/bin/python -m indicadores montar --destino paginas
```

Hoje são cinco, `preco.json`, `operacao.json`, `hidrologia.json`, `distribuicao.json` e
`recentes.json`. Eles não ficam no git. `--dia AAAA-MM-DD` refaz a página de outro dia, com
as séries atuais; `distribuicao.json` e `recentes.json` são sempre os de hoje.

Os dias fechados são a exceção: ficam em [`dias/`](dias/), com versões, e `montar` só os copia
para `dia/`. `python -m indicadores fechar` fecha os dias prontos e grava as versões devidas. A
regra está em [`docs/notas/dias-fechados.md`](docs/notas/dias-fechados.md).

## Contribuir

As regras de commit, pull request, código, dados e método estão em
[`CONTRIBUTING.md`](CONTRIBUTING.md).
