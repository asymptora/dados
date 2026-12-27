# Regras de contribuição

Valem para `asymptora/dados`, `asymptora/site` e `asymptora/metodos`. Cada
repositório pode acrescentar regras próprias; as daqui não mudam de um para o
outro.

## Idioma

Português em mensagens de commit, títulos e descrições de pull request, issues,
nomes de ramo, documentos, ADRs e RFCs novos. Ficam em inglês só as palavras
fixas do Conventional Commits (`feat`, `fix`, `BREAKING CHANGE`) e os termos
técnicos sem tradução de uso corrente. Nomes de variáveis, funções e arquivos de
código seguem o idioma do código em que entram. O que já está publicado em
inglês, no histórico e nas ADRs de 0001 a 0025, não é reescrito, e um documento
antigo recebe atualizações no idioma dele.

## Como uma mudança entra

1. A mudança nasce de uma issue ou de uma RFC. Decisão técnica difícil de
   desfazer vira uma ADR, no `asymptora/site`.
2. Um ramo por tarefa, a partir da `main`: `tipo/assunto-curto`, em minúsculas e
   sem acento. Exemplo: `fix/arredondamento-da-geracao`.
3. Um pull request por tarefa, ou por um grupo pequeno de tarefas ligadas.
4. Entra na `main` com o CI verde e a aprovação de um dos dois autores, por
   commit de merge. Squash e rebase não são usados, porque apagam os commits
   atômicos ou mudam a identidade deles.
5. Só os workflows de coleta gravam direto na `main`.

## Commits

Formato do [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/):

```
tipo(escopo): o que o commit faz, em português

Por que a mudança é necessária e o que ela não resolve.

Refs: #21
```

| Tipo | Quando |
|---|---|
| `feat` | Comportamento novo |
| `fix` | Correção de defeito |
| `data` | Séries, manifesto ou histórico gravados fora da coleta |
| `docs` | Só documentação |
| `test` | Só testes |
| `refactor` | Muda o código sem mudar o resultado |
| `perf` | Muda só o desempenho |
| `ci`, `build`, `chore` | Automação, dependências e manutenção |
| `revert` | Desfaz um commit anterior |

- **Assunto:** verbo no presente, terceira pessoa ("corrige", "lista",
  "registra"), minúscula, sem ponto final. Até 72 caracteres de preferência, e
  100 no máximo.
- **Corpo:** o motivo. O que mudou já está no diff.
- **Mudança incompatível:** quem troca o nome, a coluna ou o endereço de um
  arquivo público usa `!` depois do escopo e a linha `BREAKING CHANGE:`, com o
  que o leitor dos dados precisa fazer.

### Commits atômicos

Um commit é uma mudança só, completa e reversível:

- os testes passam em cada commit, e não só no último;
- a correção e o teste que a comprova entram juntos;
- renomear, formatar e mudar comportamento são commits separados;
- dado gerado entra separado do código que o gera;
- se o assunto precisa de "e" para ligar duas coisas, são dois commits.

Certo:

```
fix(coleta): ignora diferença de arredondamento na geração
data(revisoes): remove os registros só de arredondamento
docs(leiame): explica a tolerância das revisões
```

Errado: `fix: corrige geração, ajusta leiame e atualiza dados`.

A coleta automática usa um formato próprio, "coleta AAAA-MM-DD 13h", descrito no
[`README.md`](README.md). É a única exceção.

## Pull requests

- O título segue o formato dos commits.
- A descrição diz o que muda, por quê, como foi conferido e como desfazer.
- "Como foi conferido" traz o comando ou o número, e não só "testado".
- O que ficou de fora é dito na descrição.

## Código e testes

- **Teste antes da correção.** Todo defeito ganha um teste que falhava antes.
- **Dependências fixas.** Versão exata, com hash. Uma dependência nova precisa
  de motivo na descrição do pull request.
- **Repetível.** O mesmo commit e os mesmos dados dão o mesmo resultado. Data de
  hoje, sorteio e rede entram por parâmetro, para poderem ser fixados no teste.
- **Falha isolada e visível.** O erro de uma fonte não impede as outras, e toda
  falha abre um aviso. Nenhum erro é ignorado em silêncio.
- **Troca de formato em três passos.** Aceitar o antigo e o novo, trocar, e só
  depois remover o antigo.
- **Segredos.** Nunca em arquivo, commit, issue ou log. São cadastrados pelos
  autores, direto no GitHub ou na Cloudflare.

## Dados

- **O valor da fonte não é alterado.** Dado suspeito é marcado e publicado com o
  aviso. Não há preenchimento de lacuna sem etiqueta de estimado.
- **Origem registrada.** Cada arquivo da fonte tem endereço, SHA-256 e hora da
  coleta no manifesto (ONS) ou no estado (CCEE e ANEEL).
- **Original inteiro.** O arquivo da fonte é guardado byte a byte na release do
  mês, com todas as colunas, usadas ou não. O SHA-256 do registro confere com o
  anexo. A fonte pode trocar o arquivo sem guardar o anterior.
- **Revisão registrada.** Quando a fonte muda um dia já coletado, o valor
  anterior continua consultável em `revisoes/` e no histórico do git.
- **Esquema conferido.** Coluna, tipo ou código desconhecido bloqueia o conjunto
  até alguém olhar.
- **Ficha por série.** Fonte, licença, unidade, horário, método e limites. A
  ficha é gerada do código, e o CI confere se está em dia.
- **Unidade e horário explícitos.** A unidade vai no nome da coluna, e os
  instantes trazem o deslocamento de Brasília (UTC-03:00).
- **Licença dentro do arquivo.** Cada fonte mantém a sua. Dado derivado da ANEEL
  é publicado sob a ODbL.
- **Cortesia com a fonte.** O robots.txt é respeitado, com o intervalo pedido
  entre um acesso e outro.
- **Só agregado de pessoa e empreendimento.** Séries, páginas e textos não trazem
  nada que identifique alguém. O original é guardado como a fonte o publica, com
  a ocultação que ela já fez.

## Método

- **Pergunta antes do cálculo.** Todo estudo começa pela pergunta e pelo que
  mudaria a resposta.
- **Exploratório ou confirmatório.** O texto diz qual é. Só é confirmatório o
  teste com hipótese, amostra, método e regra de decisão registrados, com data,
  antes de olhar o dado do teste.
- **Fato, leitura e hipótese separados.** O leitor precisa saber qual frase é
  dado da fonte, qual é interpretação e qual ainda não foi testada.
- **Etiqueta em cada valor.** Publicado, preliminar, estimado ou calculado.
- **Conferência independente.** O número é refeito por outro caminho, a partir
  das séries e sem usar o código conferido. Um autor confere o cálculo do outro
  antes de publicar.
- **Valor de aceite.** Uma mudança de cálculo diz antes que números espera. Se
  um não fecha, a mudança para até a diferença ser explicada.
- **Comparação justa.** Mesma data, mesma janela ou mesmo dia da semana, no mesmo
  estágio de publicação da fonte. Faixa histórica não é intervalo de previsão.
- **Incerteza e limites.** Todo resultado diz o tamanho da amostra, o período, o
  que o dado não mostra e o que poderia mudar a conclusão. Correlação não é
  apresentada como causa.
- **Resultado negativo também é publicado.** O que não confirmou a hipótese fica
  registrado.
- **Fonte lida, explicada e testada.** Limite, regra ou método só entra com três
  coisas: o documento original lido, e não uma notícia ou apresentação sobre ele;
  a explicação do que significa e de por que é assim; e uma conferência nos
  dados. Se o original não estiver disponível, o registro diz o que foi usado no
  lugar, e a conferência fica pendente.
- **Refazer é possível.** O estudo cita o commit dos dados, a versão do código e
  a fonte de cada afirmação externa, de preferência a primária.
- **Correção registrada.** Erro publicado é corrigido no próprio texto, com a
  data e o que mudou, ao fim da página.
