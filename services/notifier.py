
"""Aviso diário "Cheque suas mensagens" disparado pelo próprio servidor.

Roda numa thread enquanto o app.py estiver ligado; não depende do navegador.
No Windows usa a notificação nativa (via PowerShell, sem dependência extra).
Em outros sistemas só registra no log.
Também avisa alguns minutos antes de cada compromisso da agenda.
"""

import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

from database import get_settings, get_source_credentials, list_sources, save_settings
from services.agenda import build_agenda, resolve_timezone

CHECK_EVERY_SECONDS = 30
_lock = threading.Lock()
_reminded = set()  # (uid/título, início) de eventos já avisados nesta execução

# scenario="reminder": a notificação fica na tela até você fechar, em vez de
# sumir em 5s pra central de notificações (onde ninguém vê).
_TOAST_PS = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$esc = { param($t) [System.Security.SecurityElement]::Escape($t) }
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml(@"
<toast scenario="reminder" launch="$($env:TOAST_URL)" activationType="protocol">
  <visual><binding template="ToastGeneric">
    <text>$(& $esc $env:TOAST_TITLE)</text>
    <text>$(& $esc $env:TOAST_BODY)</text>
  </binding></visual>
  <actions>
    <action content="Abrir pendencias" activationType="protocol" arguments="$($env:TOAST_URL)"/>
    <action content="Fechar" activationType="system" arguments="dismiss"/>
  </actions>
</toast>
"@)
$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show([Windows.UI.Notifications.ToastNotification]::new($xml))
"""


def show_toast(title, body):
    if sys.platform != "win32":
        print(f"[notificação] {title} — {body}")
        return False

    url = "http://127.0.0.1:" + os.environ.get("APP_PORT", "5000")
    env = dict(os.environ, TOAST_TITLE=title, TOAST_BODY=body, TOAST_URL=url)
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _TOAST_PS],
        env=env,
        capture_output=True,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return result.returncode == 0


def summary_text(app, tz_name):
    try:
        agenda = build_agenda(
            list_sources(app),
            lambda source_id: get_source_credentials(app, source_id),
            tz_name,
        )
        return (
            f"{len(agenda['overdue'])} atrasada(s) · "
            f"{len(agenda['today'])} item(ns) hoje."
        )
    except Exception:
        app.logger.exception("Falha ao montar o resumo da notificação.")
        return "Hora de olhar as pendências do dia."


def _agenda(app, settings):
    return build_agenda(
        list_sources(app),
        lambda source_id: get_source_credentials(app, source_id),
        settings["timezone"],
        lookahead_days=int(settings.get("lookahead_days") or 0),
    )


def due_reminders(agenda_today, now, minutes):
    """Eventos com hora que começam nos próximos `minutes` e ainda não foram avisados."""
    if minutes <= 0:
        return []
    out = []
    horizon = now + timedelta(minutes=minutes)
    for item in agenda_today:
        if item.get("kind") != "event" or item.get("all_day") or item.get("state") != "upcoming":
            continue
        starts = datetime.fromisoformat(item["due_at"])
        if now < starts <= horizon:
            key = (item.get("uid") or item["title"], item["due_at"])
            if key not in _reminded:
                out.append((key, item, starts))
    return out


def check_event_reminders(app, now_utc=None):
    settings = get_settings(app)
    minutes = int(settings.get("event_reminder_minutes") or 0)
    if settings["notify_enabled"] != "1" or minutes <= 0:
        return 0

    tz = resolve_timezone(settings["timezone"])
    now = (now_utc or datetime.now(tz)).astimezone(tz)
    reminders = due_reminders(_agenda(app, settings)["today"], now, minutes)

    for key, item, starts in reminders:
        _reminded.add(key)
        left = max(1, round((starts - now).total_seconds() / 60))
        where = f" · {item['meta']}" if item.get("meta") else ""
        show_toast(f"Em {left} min: {item['title']}", f"Começa às {starts:%H:%M}{where}")
    return len(reminders)


def notify_now(app):
    settings = get_settings(app)
    return show_toast("Cheque suas mensagens", summary_text(app, settings["timezone"]))


def check_once(app, now_utc=None):
    """Dispara se já passou do horário e ainda não avisou hoje. Retorna bool."""
    with _lock:
        settings = get_settings(app)
        if settings["notify_enabled"] != "1":
            return False

        tz = resolve_timezone(settings["timezone"])
        now = (now_utc or datetime.now(tz)).astimezone(tz)
        today = now.date().isoformat()

        if now.strftime("%H:%M") < settings["notify_time"]:
            return False
        if settings.get("last_notified") == today:
            return False

        # Marca antes de mostrar: falha no toast não vira spam a cada 30s.
        save_settings(app, {"last_notified": today})

    notify_now(app)
    return True


def _loop(app):
    while True:
        try:
            check_once(app)
            check_event_reminders(app)
        except Exception:
            app.logger.exception("Falha no notificador diário.")
        time.sleep(CHECK_EVERY_SECONDS)


def start(app):
    # Com debug=True o Flask sobe 2 processos; só o filho (o que serve) roda.
    if app.debug and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return
    threading.Thread(target=_loop, args=(app,), daemon=True, name="notifier").start()
