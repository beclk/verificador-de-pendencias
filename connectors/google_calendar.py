
"""Conector do Google Calendar via "Endereço secreto no formato iCal".

Por que iCal e não OAuth: o app roda local, sem domínio/redirect próprio;
o endereço secreto dá leitura do calendário sem precisar criar projeto no
Google Cloud. A URL é um segredo (quem tem, lê a agenda) e por isso é
guardada criptografada, igual ao token do Jira.

Onde achar: Google Calendar > Configurações > (sua agenda) >
"Integrar agenda" > "Endereço secreto no formato iCal".
"""

from datetime import date, datetime, time, timedelta
from urllib.parse import urlparse

import icalendar
import recurring_ical_events
import requests


def normalize_ical_url(value):
    """Aceita webcal:// (formato que alguns apps copiam) como https://."""
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if value.lower().startswith("webcal://"):
        value = "https://" + value[len("webcal://"):]
    elif value.lower().startswith("calendar.google.com/"):
        value = "https://" + value
    return value


def wrong_google_link_hint(value):
    """Links do Google Calendar que não são iCal: diz qual endereço copiar."""
    parsed = urlparse(value)
    if not (parsed.hostname or "").endswith("calendar.google.com"):
        return None
    if parsed.path.endswith(".ics"):
        return None
    if "/embed" in parsed.path:
        what = "o link de INCORPORAR (embed)"
    elif "cid=" in parsed.query:
        what = "o link de COMPARTILHAR a agenda"
    else:
        what = "o endereço da página do Google Calendar"
    return (
        f"Você colou {what}. Em Configurações → sua agenda → Integrar agenda, "
        "copie o \"Endereço secreto no formato iCal\" (termina em basic.ics)."
    )


def is_public_google_url(value):
    parsed = urlparse(value)
    return (
        (parsed.hostname or "").endswith("google.com")
        and "/public/" in parsed.path
    )


def is_valid_ical_url(value):
    if not isinstance(value, str):
        return False

    parsed = urlparse(value.strip())
    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and not parsed.username
        and not parsed.password
    )


def _fetch_calendar(ical_url):
    hint = wrong_google_link_hint(ical_url)
    if hint:
        raise RuntimeError(hint)

    try:
        response = requests.get(ical_url, timeout=20)
    except requests.Timeout:
        raise RuntimeError("O Google Calendar demorou demais para responder.")
    except requests.RequestException:
        raise RuntimeError("Não foi possível comunicar com o Google Calendar.")

    if response.status_code in (401, 403, 404):
        if is_public_google_url(ical_url):
            raise RuntimeError(
                "Você colou o endereço PÚBLICO, e sua agenda não é pública. "
                "Use o \"Endereço secreto no formato iCal\" (contém /private-)."
            )
        raise RuntimeError(
            "Endereço iCal recusado pelo Google. Ele pode ter sido "
            "redefinido; copie o endereço secreto de novo."
        )

    if b"BEGIN:VCALENDAR" not in response.content[:200]:
        raise RuntimeError(
            "O link abriu uma página, não uma agenda. Confira se copiou o "
            "endereço iCal (termina em .ics)."
        )

    if not response.ok:
        raise RuntimeError(f"Google Calendar respondeu HTTP {response.status_code}.")

    try:
        return icalendar.Calendar.from_ical(response.content)
    except ValueError:
        raise RuntimeError("O endereço não retornou um calendário iCal válido.")


def test_connection(ical_url, tz=None, day=None):
    try:
        calendar = _fetch_calendar(ical_url)
    except RuntimeError as error:
        return {"success": False, "message": str(error)}

    name = str(calendar.get("X-WR-CALNAME", "Google Calendar"))
    message = f"Agenda \"{name}\" conectada."

    # Diz o que o feed traz hoje: ajuda a ver se um evento novo já chegou
    # (o iCal do Google pode levar horas para incluir eventos recém-criados).
    if tz is not None:
        day = day or datetime.now(tz).date()
        events = _events_from_calendar(calendar, day, tz)
        if events:
            titles = ", ".join(e["title"] for e in events[:3])
            more = f" e mais {len(events) - 3}" if len(events) > 3 else ""
            message += f" {len(events)} evento(s) hoje: {titles}{more}."
        else:
            message += (
                " Nenhum evento hoje no feed. Evento criado agora? O Google "
                "pode levar algumas horas para incluí-lo no endereço iCal."
            )

    return {"success": True, "message": message, "display_name": name}


def _to_aware(value, tz):
    """Converte DTSTART/DTEND em datetime com fuso; date pura vira all-day."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=tz), False
        return value.astimezone(tz), False

    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=tz), True

    return None, False


def get_events_for_day(ical_url, day, tz):
    """Eventos (inclusive recorrentes) que tocam `day` no fuso `tz`."""
    return _events_from_calendar(_fetch_calendar(ical_url), day, tz)


def _events_from_calendar(calendar, day, tz):

    start = datetime.combine(day, time.min, tzinfo=tz)
    end = start + timedelta(days=1)

    events = []

    for event in recurring_ical_events.of(calendar).between(start, end):
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue

        dtstart = event.get("DTSTART")
        if dtstart is None:
            continue

        starts_at, all_day = _to_aware(dtstart.dt, tz)

        dtend = event.get("DTEND")
        if dtend is not None:
            ends_at, _ = _to_aware(dtend.dt, tz)
        elif all_day:
            ends_at = starts_at + timedelta(days=1)
        else:
            ends_at = starts_at

        events.append({
            "key": None,
            "uid": str(event.get("UID", "")) or None,
            "title": str(event.get("SUMMARY", "Sem título")),
            "location": str(event.get("LOCATION", "")) or None,
            "url": str(event.get("URL", "")) or None,
            "all_day": all_day,
            "starts_at": starts_at,
            "ends_at": ends_at,
        })

    return events
