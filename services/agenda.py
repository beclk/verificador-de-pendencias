
"""Junta todas as fontes numa agenda única e classifica cada item.

Estados possíveis (campo `state`):
  overdue   - tarefa aberta cujo prazo já passou (dia anterior OU hora de hoje)
  today     - vence hoje e ainda está no prazo
  now       - evento acontecendo agora
  upcoming  - evento que ainda vai começar hoje
  past      - evento de hoje que já terminou (não é "atraso": evento não se fecha)
"""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from connectors import google_calendar, jira

SOURCE_JIRA = "Jira"
SOURCE_GCAL = "Google Calendar"
SOURCE_TYPES = (SOURCE_JIRA, SOURCE_GCAL)


def resolve_timezone(name):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def classify_task(due_at, all_day, now):
    """Tarefa (não evento). all_day => prazo é o fim do dia."""
    if due_at is None:
        return "today"

    if all_day:
        return "overdue" if due_at.date() < now.date() else "today"

    return "overdue" if due_at <= now else "today"


def classify_event(starts_at, ends_at, all_day, now):
    if all_day:
        return "today"
    if ends_at <= now:
        return "past"
    if starts_at <= now:
        return "now"
    return "upcoming"


def _jira_items(credentials, tz, now):
    items = []
    for task in jira.get_open_tasks_due_until_today(
        credentials["site_url"], credentials["email"], credentials["token"]
    ):
        due_at = None
        if task.get("due_date"):
            due_at = datetime.combine(
                date.fromisoformat(task["due_date"]), time.min, tzinfo=tz
            )

        items.append({
            "kind": "task",
            "key": task["key"],
            "title": task["title"],
            "url": task["url"],
            "status": task["status"],
            "meta": " · ".join(filter(None, [task["project"], task["issue_type"]])),
            "all_day": True,
            "due_at": due_at,
            "state": classify_task(due_at, True, now),
        })
    return items


def _gcal_items(credentials, tz, now):
    items = []
    for event in google_calendar.get_events_for_day(
        credentials["token"], now.date(), tz
    ):
        items.append({
            "kind": "event",
            "key": None,
            "title": event["title"],
            "url": event["url"],
            "status": None,
            "meta": event["location"] or "",
            "all_day": event["all_day"],
            "due_at": event["starts_at"],
            "ends_at": event["ends_at"],
            "state": classify_event(
                event["starts_at"], event["ends_at"], event["all_day"], now
            ),
        })
    return items


FETCHERS = {
    SOURCE_JIRA: _jira_items,
    SOURCE_GCAL: _gcal_items,
}


def _serialize(item):
    out = dict(item)
    for field in ("due_at", "ends_at"):
        if isinstance(out.get(field), datetime):
            out[field] = out[field].isoformat()
    return out


def build_agenda(sources, get_credentials, tz_name, now=None, logger=None):
    tz = resolve_timezone(tz_name)
    now = (now or datetime.now(tz)).astimezone(tz)

    items, errors = [], []

    for source in sources:
        fetcher = FETCHERS.get(source["source_type"])
        if not source["active"] or fetcher is None:
            continue

        try:
            credentials = get_credentials(source["id"])
            if credentials is None:
                continue
            for item in fetcher(credentials, tz, now):
                item["source_id"] = source["id"]
                item["source_type"] = source["source_type"]
                items.append(item)
        except RuntimeError as error:
            if logger:
                logger.exception("Falha ao consultar a fonte %s.", source["id"])
            errors.append({
                "source_id": source["id"],
                "source_type": source["source_type"],
                "message": str(error),
            })

    far = datetime.max.replace(tzinfo=tz)
    items.sort(key=lambda i: (not i["all_day"], i["due_at"] or far))

    return {
        "now": now.isoformat(),
        "timezone": str(tz),
        "overdue": [_serialize(i) for i in items if i["state"] == "overdue"],
        "today": [_serialize(i) for i in items if i["state"] != "overdue"],
        "errors": errors,
    }
