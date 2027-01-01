# Depósito mensal no Zenodo

Cada mês, uma versão dos dados (`AAAA.MM`) vira um depósito com DOI na comunidade
[Asymptora](https://zenodo.org/communities/asymptora). A integração do Zenodo com o GitHub fica
desligada neste repositório: ela cria um DOI a cada release, e as releases `dados-AAAA-MM`, com os
originais das fontes, criariam registros indevidos.

## Uma vez

1. No Zenodo, em Applications, criar um token pessoal com `deposit:write` e `deposit:actions`. O segundo
   é pedido para abrir uma versão nova de um depósito que já existe.
2. No GitHub, em Settings, Environments, criar o ambiente `deposito`, só para o branch `main`, e cadastrar
   o token como secret `ZENODO_TOKEN`.

O token também permite publicar e fica só nesse ambiente. A rotina nunca publica, e um teste confere isso.

## A cada mês

1. Escolher o commit. Se houver notebook publicado no mês, usar o commit que ele declara.
2. Atualizar `version` e `date-released` no `CITATION.cff`, por pull request. Se quem usa a versão precisa
   saber de algo, como um erro da anterior, escrever em `deposito/notas.json`: o texto entra na descrição
   dela. O depósito já publicado não muda.
3. Rodar o workflow `deposito`, com o commit. Ele cria o rascunho e mostra o endereço e o DOI reservado.
4. Abrir o rascunho no Zenodo e conferir autores, título, versão, licença, resumo, nota, comunidade e arquivo. Em
   Licenses, acrescentar a ODbL 1.0, que vale para as séries derivadas da ANEEL: a rotina só consegue
   declarar uma licença.
5. Com a aprovação dos dois autores, publicar na tela do Zenodo. **DOI publicado não se apaga.**
6. Acrescentar a versão em `deposito/versoes.json`, por pull request: `versao`, `deposito` (o número no fim
   do endereço), `doi`, `commit` e `publicado_em` (AAAA-MM-DD). Na primeira, preencher também `conjunto`,
   o DOI que leva sempre à versão mais nova.

Se o rascunho sair errado, apagar na tela do Zenodo e rodar de novo.
