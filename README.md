# Verificador de Pendências

Junta numa tela só: tarefas do **Jira** (atrasadas, hoje e próximos dias) e eventos de hoje do **Google Calendar**, com aviso diário "Cheque suas mensagens" e lembrete antes de cada reunião.

## Novidades

- **Próximos dias**: tarefas do Jira que vencem nos próximos N dias (padrão 3, ajustável em *Notificação diária*).
- **Lembrete de reunião**: notificação do Windows X minutos antes de cada evento da agenda (padrão 10; 0 desliga).
- **Copiar resumo** (botão ou tecla `C`): copia em Markdown atrasadas / hoje / próximos — pronto pra colar na daily.
- **Filtro** (`/`): busca por título, chave, projeto ou status. `R` atualiza, `Esc` limpa.
- **Pausar fonte**: liga/desliga uma fonte sem apagar as credenciais.
- **Prioridade do Jira**: itens do mesmo dia ordenados por prioridade; Highest/High ganham destaque.
- **Contador na aba** do navegador: `(3) Pendências` quando há atrasadas.
- **Mais rápido**: fontes consultadas em paralelo e com cache de 3 min (`CACHE_TTL_SECONDS`); o botão de atualizar ignora o cache.
- **Segurança**: servidor escuta só em `127.0.0.1`, debug desligado por padrão (`APP_DEBUG=1` para ligar), bloqueio de acesso por host não-local (DNS rebinding) e de escrita vinda de outra origem (CSRF), cabeçalhos de segurança.
- `GET /health` para checar se o app está no ar; `python -m scripts.testar_jira <id>` lista as tarefas de uma fonte no terminal.

## Rodar

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
# o .env com a chave é criado sozinho na primeira execução
python app.py
python -m unittest discover -s tests -t .
```

## Fontes
- **Jira**: endereço-base, e-mail e API token.
- **Google Calendar**: Configurações → sua agenda → Integrar agenda → *Endereço secreto no formato iCal*. A URL é um segredo e fica criptografada no banco.

## Regras
- **Atrasada** = tarefa aberta com prazo antes de agora. O `duedate` do Jira não tem hora, então vira atrasada no dia seguinte.
- Eventos da agenda não ficam "atrasados": mostram Em breve / Agora / Encerrado.
- Notificação: horário salvo no servidor (padrão 08:00). Fuso automático (do aparelho) ou manual; sem detecção, UTC. Quem dispara é o servidor (`services/notifier.py`), com notificação nativa do Windows, uma vez por dia — não precisa do navegador aberto, só do app rodando.

## Ligar junto com o Windows

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar_inicializacao.ps1
```

Cria um atalho em `shell:startup` que roda `iniciar.pyw` sem janela (log em `instance/app.log`). Para desfazer, apague `Pendencias.lnk` dessa pasta.

