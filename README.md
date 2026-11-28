# Verificador de Pendências

Junta numa tela só: tarefas do **Jira** (hoje + atrasadas) e eventos de hoje do **Google Calendar**, com aviso diário "Cheque suas mensagens".

## Rodar

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # e preencha TOKEN_ENCRYPTION_KEY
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

