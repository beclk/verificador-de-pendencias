"""Junta todas as fontes numa agenda única e classifica cada item.

Estados possíveis (campo `state`):
  overdue   - tarefa aberta cujo prazo já passou (dia anterior OU hora de hoje)
  today     - vence hoje e ainda está no prazo
  soon      - tarefa que vence nos próximos dias (janela configurável)
  now       - evento acontecendo agora
  upcoming  - evento que ainda vai começar hoje
  past      - evento de hoje que já terminou (não é "atraso": evento não se fecha)

As fontes são consultadas em paralelo e o resultado de cada uma fica em cache
por alguns minutos (services/cache.py), para a tela e o notificador não
martelarem o Jira/Google a cada atualização.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from connectors import google_calendar, jira
from services import cache

SOURCE_JIRA = "Jira"
SOURCE_GCAL = "Google Calendar"
SOURCE_TYPES = (SOURCE_JIRA, SOURCE_GCAL)

PRIORITY_RANK = {"highest": 0, "high": 1, "medium": 2, "low": 3, "lowest": 4}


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
        if due_at.date() < now.date():
            return "overdue"
        return "today" if due_at.date() == now.date() else "soon"

    if due_at <= now:
        return "overdue"
    return "today" if due_at.date() == now.date() else "soon"


def classify_event(starts_at, ends_at, all_day, now):
    if all_day:
        return "today"
    if ends_at <= now:
        return "past"
    if starts_at <= now:
        return "now"
    return "upcoming"


def _jira_items(credentials, tz, now, lookahead_days=0):
    items = []
    for task in jira.get_open_tasks_due_until(
        credentials["site_url"], credentials["email"], credentials["token"],
        lookahead_days,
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
            "priority": task.get("priority"),
            "meta": " · ".join(filter(None, [task["project"], task["issue_type"]])),
            "all_day": True,
            "due_at": due_at,
            "state": classify_task(due_at, True, now),
        })
    return items


def _gcal_items(credentials, tz, now, lookahead_days=0):
    items = []
    for event in google_calendar.get_events_for_day(
        credentials["token"], now.date(), tz
    ):
        items.append({
            "kind": "event",
            "key": None,
            "uid": event.get("uid"),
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


def _fetch_source(source, get_credentials, tz, now, lookahead_days, use_cache):
    fetcher = FETCHERS[source["source_type"]]
    credentials = get_credentials(source["id"])
    if credentials is None:
        return []

    cache_key = (source["id"], str(tz), now.date().isoformat(), lookahead_days)

    def load():
        return fetcher(credentials, tz, now, lookahead_days)

    raw = cache.get_or_load(cache_key, load) if use_cache else cache.put(cache_key, load())

    # O estado depende do relógio: reclassifica sempre, mesmo vindo do cache.
    items = []
    for item in raw:
        item = dict(item)
        if item["kind"] == "task":
            item["state"] = classify_task(item["due_at"], item["all_day"], now)
        else:
            item["state"] = classify_event(
                item["due_at"], item["ends_at"], item["all_day"], now
            )
        item["source_id"] = source["id"]
        item["source_type"] = source["source_type"]
        items.append(item)
    return items


def _sort_key(item, far):
    rank = PRIORITY_RANK.get((item.get("priority") or "").lower(), 2)
    return (not item["all_day"], item["due_at"] or far, rank)


def build_agenda(sources, get_credentials, tz_name, now=None, logger=None,
                 lookahead_days=0, use_cache=True):
    tz = resolve_timezone(tz_name)
    now = (now or datetime.now(tz)).astimezone(tz)

    active = [
        s for s in sources
        if s["active"] and s["source_type"] in FETCHERS
    ]

    items, errors = [], []

    with ThreadPoolExecutor(max_workers=max(1, min(8, len(active)))) as pool:
        futures = [
            (source, pool.submit(
                _fetch_source, source, get_credentials, tz, now,
                lookahead_days, use_cache,
            ))
            for source in active
        ]
        for source, future in futures:
            try:
                items.extend(future.result())
            except RuntimeError as error:
                if logger:
                    logger.warning("Falha ao consultar a fonte %s: %s", source["id"], error)
                errors.append({
                    "source_id": source["id"],
                    "source_type": source["source_type"],
                    "message": str(error),
                })

    far = datetime.max.replace(tzinfo=tz)
    items.sort(key=lambda i: _sort_key(i, far))

    return {
        "now": now.isoformat(),
        "timezone": str(tz),
        "lookahead_days": lookahead_days,
        "overdue": [_serialize(i) for i in items if i["state"] == "overdue"],
        "today": [_serialize(i) for i in items if i["state"] not in ("overdue", "soon")],
        "soon": [_serialize(i) for i in items if i["state"] == "soon"],
        "errors": errors,
    }
