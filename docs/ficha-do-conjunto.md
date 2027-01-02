# Ficha do conjunto de dados

Descreve o conjunto inteiro, para quem vai decidir se ele serve para uma pesquisa. As perguntas são as sete
partes de *Datasheets for Datasets* (Gebru e outros, 2021). As colunas, as unidades e o método de cada série
estão na ficha da série, em [`series/`](../series/).

## 1. Motivação

- **Para que foi criado.** Para que cada número publicado pela Asymptora possa ser refeito por outra pessoa,
  e para registrar o que as fontes mudam depois de publicar.
- **Quem criou.** Higor Cazuza e Janaína Cazuza, autores da Asymptora, uma publicação independente.

## 2. Composição

- **O que é cada linha.** Um valor por hora, dia ou mês, para um subsistema, um estado, uma fonte de geração
  ou uma usina, conforme a série.
- **É uma amostra?** Não. É tudo o que a fonte publica no período, agregado.
- **O que falta.** Dias e horas que a fonte não publicou, ou publicou incompletos, estão em
  [`qualidade/`](../qualidade/). Eles não são preenchidos.
- **Erros conhecidos.** Também em `qualidade/`, com a data em que foram vistos e a data da correção.
- **Dado pessoal.** As séries não têm. O original de geração distribuída da ANEEL tem, e o procedimento de
  retirada está no [README](../README.md#dados-pessoais-e-pedido-de-retirada).

## 3. Coleta

- **Como.** Programas baixam os arquivos públicos de cada portal, com o intervalo que ele pede entre um
  acesso e outro. Nada é digitado.
- **Quando.** As séries do ONS e da CCEE, duas vezes por dia; as da ANEEL, uma vez por semana. Os dias de
  operação são acompanhados desde a primeira publicação a partir de 19/12/2026. O histórico anterior foi
  baixado de uma vez: é o que a fonte mostrava naquele momento, e não o que ela publicou na época.
- **Como o original é identificado.** Endereço, SHA-256 e hora da coleta.

## 4. Tratamento

- **O que muda entre o original e a série.** Soma ou média por área e por hora, nomes de coluna e de código
  padronizados, e a marca de qualidade. A conta de cada série está na ficha dela.
- **O original é guardado?** Sim, em anexo mensal. As exceções estão em [`coleta.md`](coleta.md).
- **O programa está disponível?** Sim, em `coletor/` e `indicadores/`, com os testes.

## 5. Usos

**Serve para:**

- descrever a operação e o preço por hora, dia ou mês;
- comparar datas no mesmo estágio de publicação;
- medir quanto a fonte revisa o que publica;
- refazer os números dos painéis e dos ensaios da Asymptora.

**Não serve para:**

- avaliar uma distribuidora: os dados estão por estado;
- faturamento, liquidação ou contestação de valores: para isso valem os documentos da CCEE e do ONS;
- decisão em tempo real: a carga sai com dois dias de atraso;
- estudar a primeira publicação de valores anteriores a 19/12/2026;
- atribuir causa só pela razão do corte: ela é a classificação do ONS, e rede e sobra de energia podem
  ocorrer na mesma hora.

## 6. Distribuição

- **Onde.** Neste repositório, nos anexos das versões e em depósitos mensais no Zenodo, com DOI.
- **Licença.** Muda com a fonte, e está dentro de cada arquivo. A tabela está no
  [README](../README.md#licenças).

## 7. Manutenção

- **Quem mantém.** Os dois autores. Contato: contact@asymptora.com.
- **Como uma mudança é avisada.** Mudança de endereço, de coluna ou de método, em
  [`CHANGELOG.md`](../CHANGELOG.md). Mudança de valor pela fonte, em [`revisoes/`](../revisoes/).
- **Versões antigas.** Continuam no git e nos depósitos com DOI.
- **Como apontar um erro.** Por [issue](https://github.com/asymptora/dados/issues). Erro nosso é corrigido em
  público, com registro.

## Quanto este conjunto cumpre dos princípios FAIR

Os princípios FAIR (Wilkinson e outros, 2016) pedem que o dado possa ser achado, acessado, combinado e
reusado. A avaliação abaixo é nossa.

| Princípio | Situação | Como |
|---|---|---|
| F1 a F4, achar | Atendido em cada versão com DOI | Depósito no Zenodo, com metadados e busca. Entre versões, o commit identifica os dados |
| A1, acessar | Atendido | HTTPS e git, sem cadastro |
| A2, metadado que fica | Atendido em cada versão com DOI | O registro do Zenodo continua mesmo se o arquivo sair |
| I1, linguagem formal | Atendido | [`metadados/oemetadata.json`](../metadados/oemetadata.json) descreve cada coluna, com tipo, unidade e chave, em formato que um programa lê |
| I2, vocabulário | Atendido com um limite | O glossário é um vocabulário SKOS, em [`metadados/glossario.jsonld`](../metadados/glossario.jsonld), e aponta para a Open Energy Ontology onde há termo próximo. O endereço de cada termo é o deste repositório, e só vira permanente dentro de uma versão com DOI |
| I3, ligações | Atendido | Cada coluna aponta para o termo que a define, e cada série, para a fonte |
| R1.1, licença | Atendido, com uma ressalva da fonte | Dentro de cada arquivo e nos metadados. O portal do ONS diz "Creative Commons Atribuição", sem a versão, e repetimos assim |
| R1.2, origem | Atendido | Manifesto com endereço, SHA-256 e hora |
| R1.3, padrão da área | Atendido | [Open Energy Metadata](https://github.com/OpenEnergyPlatform/oemetadata) 2.0, o padrão aberto da pesquisa em energia. Um teste valida o arquivo contra o esquema oficial |

**O que a ligação com a ontologia não diz.** "É sobre *curtailment*" não quer dizer que a definição seja idêntica. A
do ONS, com as razões e a geração de referência, está na ficha da série. Para carga líquida, DEC, FEC e
afluência, não achamos termo equivalente na versão 2.15.0 da ontologia, e elas apontam só para o nosso glossário.

## Referências

- GEBRU, T.; MORGENSTERN, J.; VECCHIONE, B.; VAUGHAN, J. W.; WALLACH, H.; DAUMÉ III, H.; CRAWFORD, K. Datasheets
  for datasets. *Communications of the ACM*, v. 64, n. 12, p. 86-92, 2021.
  <https://doi.org/10.1145/3458723>
- WILKINSON, M. D. e outros. The FAIR Guiding Principles for scientific data management and stewardship.
  *Scientific Data*, v. 3, 160018, 2016. <https://doi.org/10.1038/sdata.2016.18>
