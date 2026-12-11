# Pedro Assistente · Community Demo

Uma edição pública e independente para testar fluxos de atendimento e sorteios em um servidor de demonstração. O projeto usa `discord.py`, comandos slash, formulários modais e views persistentes.

Esta edição não depende da configuração do seu servidor de produção. Não inclui token, IDs privados, links de convite do servidor, pagamentos, verificação de membros nem rastreamento de convites. Rode em um servidor de testes e use um bot de teste criado no Discord Developer Portal.

## Recursos de demonstração

- `/ping`, `/sobre` e `/info-servidor`.
- `/setup-demo canal equipe`: cria categorias de tickets e arquivados com acesso privado, e publica o painel no canal escolhido.
- O botão do painel abre um modal com assunto e detalhes; o bot cria um canal privado para o membro e a equipe.
- A equipe pode assumir o atendimento; o solicitante ou a equipe pode fechar e arquivar o canal.
- `/sorteio premio duracao_minutos ganhadores`: publica um sorteio com botões de entrar e sair, contagem de participantes e sorteio automático ao encerrar.
- Os painéis ativos de sorteio e ticket continuam interativos depois de reiniciar o processo.
- Os dados de sorteio são salvos em JSON com escrita atômica. O arquivo local `data.json` não é incluído no Git.

O requisito opcional do sorteio é somente uma observação visível para os participantes. Esta edição demo não valida convites ou cargos. Tickets também não incluem transcrição ou avaliação, para manter este exemplo separado e enxuto.

## Instalação local

Requer Python 3.10 ou superior.

```bash
python -m venv .venv
```

No Windows:

```powershell
.venv\Scripts\Activate.ps1
```

No macOS/Linux:

```bash
source .venv/bin/activate
```

Instale dependências e configure o token:

```bash
pip install -r requirements.txt
```

Copie `.env.example` para `.env`, preencha `DISCORD_TOKEN` e, opcionalmente, `TEST_GUILD_ID`. Execute:

```bash
python main.py
```

Com `TEST_GUILD_ID`, os comandos são sincronizados imediatamente apenas no servidor de testes. Sem esse valor, são sincronizados globalmente e podem demorar para aparecer.

## Criar e convidar o bot de teste

1. Crie uma aplicação no Discord Developer Portal e adicione um bot.
2. Copie o token para `.env`; nunca publique o token nem envie-o em mensagens.
3. Gere o convite com os escopos `bot` e `applications.commands`.
4. Conceda **Gerenciar canais**, **Gerenciar cargos**, **Ver canais**, **Enviar mensagens**, **Incorporar links** e **Ver histórico de mensagens**. O cargo do bot deve ficar acima do cargo usado como equipe.
5. Convide somente para um servidor de testes e preencha `TEST_GUILD_ID` para experimentar os comandos.

O bot não precisa do intent privilegiado de conteúdo de mensagens nem do intent de membros. O token é a única variável obrigatória.

## Arquivos

```text
main.py
cogs/
  general.py
  tickets.py
  giveaways.py
core/
  storage.py
requirements.txt
.env.example
discloud.config
```

## Publicar no GitHub

Crie um repositório separado para esta pasta e envie os arquivos. `.env` e `data.json` são ignorados pelo Git. Nunca envie o token real. Para testar localmente, siga as instruções acima; para usar outra hospedagem, configure `DISCORD_TOKEN` como variável secreta do serviço.
