# Decisões e motivos

As escolhas que dão forma a este repositório: o que foi decidido, por quê, o que mais foi considerado e o
custo de cada uma. Quem discorda de uma delas encontra aqui o que precisaria mudar.

O registro segue a ideia do *architecture decision record*: uma decisão, o contexto e as consequências,
escritos quando ela é tomada. Os registros completos ficam no repositório do site, que é fechado; este
documento traz o que interessa a quem usa os dados.

## Dados

### 1. O valor da fonte não é corrigido

- **Decisão.** Dado ausente, parcial ou suspeito é publicado como veio e marcado em `qualidade`.
- **Por quê.** Um valor corrigido em silêncio não existe na fonte, e ninguém consegue conferi-lo. A marca
  deixa a escolha com quem usa.
- **Alternativa.** Apagar o dia ou preencher a lacuna. Apagar esconde a falha. Preencher mistura estimativa
  com medição.
- **Custo.** Quem lê a série precisa olhar a coluna `qualidade`. As contas dos painéis trocam o valor
  marcado só dentro do cálculo. A troca, e quanto ela resiste a erros postos de propósito, está em
  [`notas/valores-suspeitos.md`](notas/valores-suspeitos.md).

### 2. Toda coleta compara todos os arquivos, de qualquer ano

- **Decisão.** A coleta lista os arquivos da fonte e baixa cada um que mudou, seja de que ano for.
- **Por quê.** Em 22 e 23/12/2026, o ONS republicou o histórico de cortes, reservatórios e afluência. A
  coleta lia só o mês atual e o anterior, e o site ficou com os valores antigos até 25/12.
- **Alternativa.** Uma carga completa de tempos em tempos. Ela corrige, mas tarde, e pesa mais na fonte.
- **Custo.** Um arquivo antigo trocado faz a série do ano inteiro mudar em um commit. `revisoes/` diz o que
  mudou e quanto.

### 3. O git guarda as séries, e os originais vão em anexo

- **Decisão.** O git tem as séries agregadas. O arquivo original vai para um anexo mensal, e o manifesto
  guarda o endereço, o SHA-256 e a hora da coleta.
- **Por quê.** Os arquivos por usina têm dezenas de MB por mês e são republicados todo dia. No git, o
  repositório cresceria centenas de MB por ano.
- **Alternativa.** Guardar só o endereço da fonte. Não serve: ela troca o arquivo sem guardar o anterior.
- **Custo.** Refazer uma série desde o original exige baixar o anexo.

### 4. Um CSV por mês no git, um Parquet por ano em anexo

- **Decisão.** O CSV mensal é o formato do repositório. O Parquet do ano inteiro tem os mesmos valores.
- **Por quê.** No CSV, o git mostra linha a linha o que mudou, e qualquer programa abre o arquivo. No
  Parquet, a leitura de anos inteiros é mais rápida, mas o git só guarda uma cópia nova de cada versão.
- **Custo.** Quem quer a série toda em CSV junta os meses. O exemplo está no
  [README](../README.md#usar-em-cinco-minutos).

### 5. Só agregados, com a licença dentro de cada arquivo

- **Decisão.** As séries da ANEEL saem por estado. Nenhuma pessoa, empreendimento ou distribuidora é
  identificada nelas. A licença e a atribuição ficam no topo de cada arquivo.
- **Por quê.** O arquivo de geração distribuída tem dado pessoal na origem. E um arquivo copiado sozinho
  perde o README, mas não perde o próprio cabeçalho.
- **Custo.** Quem precisa do detalhe por conjunto vai ao original.

### 6. Os metadados seguem o padrão aberto da área de energia

- **Decisão.** As séries são descritas no Open Energy Metadata 2.0, e o glossário, em SKOS, com ligação para a Open
  Energy Ontology. Os dois arquivos são gerados das fichas e do glossário.
- **Por quê.** A ficha em texto serve a uma pessoa. Para juntar esta base com outra, um programa precisa do tipo, da
  unidade e do assunto de cada coluna, em um formato que outros já usam.
- **Alternativas.** O Frictionless Data Package descreve tabelas de qualquer área. O padrão escolhido parte dele e
  acrescenta o que a pesquisa em energia usa: a unidade, o assunto e os valores de cada coluna, com termos da
  ontologia. O DCAT serve para catálogos, e não detalha as colunas.
- **Custo.** Um esquema de terceiros guardado no repositório, que precisa ser trocado quando o padrão mudar.

## Cálculo

### 7. O corte usa a energia não gerada final do ONS

- **Decisão.** O volume e a parcela cortada usam a energia não gerada final, e não o campo anterior.
- **Por quê.** O campo anterior conta como corte o que a usina não tinha máquina para gerar e o que ela
  deixou de gerar abaixo do limite pedido. Nenhum dos dois é restrição do ONS.
- **Alternativas.** Foram comparadas em [`notas/parcela-cortada.md`](notas/parcela-cortada.md), com a regra
  do ONS refeita linha a linha.
- **Custo.** A regra da fonte mudou em 01/08/2025. Para comparar anos, a Asymptora calcula a regra atual no
  período anterior, em uma coluna separada, com outro nome.

### 8. DEC e FEC são juntados pela regra do Prodist, com uma proteção

- **Decisão.** Os estados e os meses são juntados com o peso dos consumidores, como manda o Prodist, Módulo
  8. Quando o número de consumidores de um conjunto é um erro evidente, o peso vem dos meses vizinhos.
- **Por quê.** Em 03/2026, 120 conjuntos de Santa Catarina e um do Paraná vieram com um consumidor cada. Sem a proteção, o número de Santa
  Catarina passaria a ser o dos poucos conjuntos que sobraram.
- **Alternativas.** Quatro formas de pesar foram testadas com erros postos de propósito, em
  [`notas/continuidade.md`](notas/continuidade.md).
- **Custo.** A proteção é nossa, e não da ANEEL. A linha do mês mantém o número publicado por ela.

### 9. O cálculo fica aqui, e não no site

- **Decisão.** Os indicadores são calculados em Python, neste repositório. O site só formata e desenha.
- **Por quê.** O cálculo estava no código do site, que é fechado. Quem queria conferir um número não achava a
  conta.
- **Custo.** Um arquivo a mais entre o dado e a página. O formato dele é fixado por esquema, em
  [`esquemas/`](../esquemas/), e testado dos dois lados.

### 10. Um dia fechado só muda com versão nova

- **Decisão.** Cada dia completo vira um arquivo em `dias/`, com tudo o que a página mostra. Ele muda no
  sétimo dia, no trigésimo, quando a fonte corrige a carga média em mais de 2% e quando há revisão
  relevante, e diz o que mudou. Um dia errado pode ser reaberto antes da data.
- **Por quê.** Quem cita a página de um dia precisa encontrar depois o que citou.
- **Alternativa.** Montar a página de novo a cada publicação. Era assim, e uma revisão mudava a página de um
  dia antigo sem registro.
- **Custo.** O dia fechado pode ficar atrás da série por alguns dias. A regra está em
  [`notas/dias-fechados.md`](notas/dias-fechados.md).

## Engenharia

### 11. A falha de uma fonte não para as outras

- **Decisão.** Cada conjunto é validado e gravado sozinho. O que não passa fica como estava, e abre-se uma
  issue, que se fecha quando ele volta a passar.
- **Por quê.** As três fontes falham por motivos e em horas diferentes. Uma coleta que só grava com tudo
  certo deixaria o repositório parado por causa de uma delas.
- **Nas páginas, a mesma regra.** A que dá erro no cálculo, ou tem valor impossível, não é gravada: o site
  fica com o último arquivo bom dela, avisa, e as outras saem.
- **Custo.** Em um mesmo dia, as séries podem ir até datas diferentes. `estado/fontes.json` diz até onde vai
  cada uma, e de quem é a falha.

### 12. O agendamento vem de fora do GitHub

- **Decisão.** Um Worker da Cloudflare dispara a coleta às 13h07 e às 21h37, com até três novas tentativas.
- **Por quê.** Em 19/12/2026, o agendamento do GitHub não disparou às 13h, e o das 21h30 saiu cinco horas
  depois.
- **Custo.** Uma peça a mais para manter. Outro workflow, no agendamento do próprio GitHub, vigia o Worker e
  abre uma issue se ele parar.

### 13. Cada automação tem só a permissão de que precisa

- **Decisão.** Dois GitHub Apps, cada um instalado em um repositório e com uma permissão. As chaves geram
  acessos de uma hora. A `main` só aceita pull request com os testes aprovados, salvo os commits da coleta.
- **Por quê.** Uma chave vazada não pode dar acesso ao resto.
- **Custo.** Chaves para trocar, com o procedimento em [`runbooks/github-apps.md`](runbooks/github-apps.md).

### 14. Dependências com versão exata e hash

- **Decisão.** Toda biblioteca é instalada pela versão e pelo hash. A coleta só depende do `pyarrow`; o
  `pandas` entra só nos cálculos.
- **Por quê.** O mesmo código com outra versão de uma biblioteca pode dar outro número. O hash também recusa
  um pacote trocado depois de publicado.
- **Custo.** Cada atualização é uma mudança revisada, com os testes.
