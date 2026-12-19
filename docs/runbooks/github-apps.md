# GitHub Apps da coleta

A coleta usa dois GitHub Apps da organização `asymptora`, cada um instalado em
um repositório só e com uma permissão só. Uma permissão de GitHub App vale em
todos os repositórios em que ele está instalado; por isso são dois, e não um.

| App | Instalado em | Permissão | Para quê |
|---|---|---|---|
| `asymptora-dados` | `asymptora/dados` | Contents: read and write | Gravar os commits de dados no `main`. É a única exceção da proteção do `main` deste repositório. |
| `asymptora-publicacao` | `asymptora/site` | Actions: read and write | Iniciar o workflow de deploy do site no `main`. Não altera código nem configuração. |

Metadata: read-only vem junto com qualquer App e não dá acesso a conteúdo.
Nenhum dos dois tem webhook.

## Onde ficam as credenciais

Tudo fica no ambiente `coleta` deste repositório (Settings, Environments,
`coleta`). Esse ambiente só aceita o branch `main`, e só os workflows
`coleta` e `verifica-publicacao` o usam; o CI dos pull requests não vê as
chaves.

| Nome | Tipo | Conteúdo |
|---|---|---|
| `DADOS_APP_CLIENT_ID` | variável | Client ID do `asymptora-dados` |
| `DADOS_APP_PRIVATE_KEY` | secret | Chave privada do `asymptora-dados` (arquivo `.pem`) |
| `PUBLICACAO_APP_CLIENT_ID` | variável | Client ID do `asymptora-publicacao` |
| `PUBLICACAO_APP_PRIVATE_KEY` | secret | Chave privada do `asymptora-publicacao` (arquivo `.pem`) |

Os workflows pedem, a cada uso, um token de instalação que vale uma hora,
restrito a um repositório e a uma permissão, e o revogam no fim do job.
Nenhum token pessoal é usado.

## O que o deploy do site aceita

O `asymptora-publicacao` só consegue iniciar o workflow `deploy` do site. Esse
workflow não recebe entrada nenhuma: nem ref, nem branch, nem caminho. A coleta
o inicia sempre no `main`, e a etapa de build não roda em outro ref. Mesmo que
alguém o inicie num branch com o arquivo alterado, a publicação não acontece:
as credenciais da Cloudflare ficam no ambiente `production` do site, que o
GitHub só libera para o `main`. Os dados vêm sempre do `main` deste
repositório, por um endereço fixo no script de build.

## Criar os Apps

Feito uma vez, por quem administra a organização.

1. Em github.com/organizations/asymptora/settings/apps, **New GitHub App**.
2. Preencher:
   - GitHub App name: `asymptora-dados` (ou `asymptora-publicacao`);
   - Homepage URL: `https://github.com/asymptora/dados` (ou
     `https://www.asymptora.com`);
   - Webhook: desmarcar **Active**;
   - Repository permissions: só **Contents: Read and write** (ou só **Actions:
     Read and write**); o resto em **No access**;
   - Organization e Account permissions: nenhuma;
   - Where can this GitHub App be installed: **Only on this account**.
3. **Create GitHub App**. Na página do App, anotar o **Client ID**.
4. Em **Private keys**, **Generate a private key**: o navegador baixa um
   arquivo `.pem`.
5. Em **Install App**, instalar na organização `asymptora` com **Only select
   repositories**: só `asymptora/dados` (ou só `asymptora/site`).
6. Gravar o Client ID e a chave no ambiente `coleta`, num terminal com o `gh`
   autenticado:

   ```bash
   gh variable set DADOS_APP_CLIENT_ID -R asymptora/dados -e coleta --body "<client id>"
   gh secret set DADOS_APP_PRIVATE_KEY -R asymptora/dados -e coleta < caminho/do/arquivo.pem
   ```

   (Para o outro App, `PUBLICACAO_APP_CLIENT_ID` e `PUBLICACAO_APP_PRIVATE_KEY`.)
7. Apagar o arquivo `.pem` do computador. Ele não deve ficar em lugar nenhum
   além do secret.
8. Depois do `asymptora-dados`: criar ou atualizar a regra de proteção do
   `main` deste repositório (Settings, Rules, Rulesets, `main`), com o App
   como única exceção (Bypass list, **Always allow**).

## Trocar uma chave

Um App aceita mais de uma chave ao mesmo tempo, o que permite trocar sem
interromper a coleta.

1. Na página do App (Settings da organização, GitHub Apps, o App, **Private
   keys**), **Generate a private key**.
2. Gravar a chave nova no secret, como no passo 6 acima.
3. Apagar o arquivo `.pem` do computador.
4. Conferir que a chave nova funciona:
   - `asymptora-publicacao`: rodar o workflow `verifica-publicacao` à mão
     (Actions, `verifica-publicacao`, **Run workflow**); o passo "Reconstruir
     o site" deve passar e o deploy do site deve começar;
   - `asymptora-dados`: esperar a próxima coleta com dados novos (todo dia na
     janela das 13h) e conferir que o passo "Commit dos dados" passou.
5. Só então, na mesma página, **Delete** na chave antiga.

## Se uma chave vazar

1. Na página do App, **Delete** na chave vazada, na hora. A chave deixa de
   valer; os tokens já emitidos com ela expiram em até uma hora.
2. Gerar uma chave nova e gravá-la no secret, como em "Trocar uma chave".
3. Conferir o que foi feito com a chave: o log de auditoria da organização
   (Settings, Logs, Audit log, filtrando pelo nome do App), os commits do
   `main` deste repositório e as execuções do deploy do site.
4. Reverter por pull request qualquer commit de dados que não tenha vindo de
   uma execução do workflow `coleta`.
