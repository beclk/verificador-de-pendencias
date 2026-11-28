import unittest
from datetime import date, datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

import icalendar

from connectors import google_calendar
from services import agenda

SP = ZoneInfo("America/Sao_Paulo")


class ClassifyTests(unittest.TestCase):
    now = datetime(2026, 11, 12, 10, 0, tzinfo=SP)

    def test_all_day_task_today_is_not_overdue(self):
        due = datetime(2026, 11, 12, tzinfo=SP)
        self.assertEqual(agenda.classify_task(due, True, self.now), "today")

    def test_all_day_task_yesterday_is_overdue(self):
        due = datetime(2026, 11, 11, tzinfo=SP)
        self.assertEqual(agenda.classify_task(due, True, self.now), "overdue")

    def test_timed_task_earlier_today_is_overdue(self):
        due = datetime(2026, 11, 12, 7, 0, tzinfo=SP)
        self.assertEqual(agenda.classify_task(due, False, self.now), "overdue")

    def test_timed_task_later_today_is_today(self):
        due = datetime(2026, 11, 12, 18, 0, tzinfo=SP)
        self.assertEqual(agenda.classify_task(due, False, self.now), "today")

    def test_event_states(self):
        h = lambda x: datetime(2026, 11, 12, x, tzinfo=SP)
        self.assertEqual(agenda.classify_event(h(7), h(8), False, self.now), "past")
        self.assertEqual(agenda.classify_event(h(9), h(11), False, self.now), "now")
        self.assertEqual(agenda.classify_event(h(15), h(16), False, self.now), "upcoming")

    def test_bad_timezone_falls_back_to_utc(self):
        self.assertEqual(str(agenda.resolve_timezone("Marte/Base")), "UTC")


ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
X-WR-CALNAME:Trabalho
BEGIN:VEVENT
UID:1
DTSTART:20261112T100000Z
DTEND:20261112T110000Z
SUMMARY:Daily
RRULE:FREQ=DAILY
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART;VALUE=DATE:20261112
DTEND;VALUE=DATE:20261113
SUMMARY:Feriado
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART:20261113T100000Z
DTEND:20261113T110000Z
SUMMARY:Amanha
END:VEVENT
BEGIN:VEVENT
UID:4
DTSTART:20261112T150000Z
DTEND:20261112T160000Z
SUMMARY:Cancelado
STATUS:CANCELLED
END:VEVENT
END:VCALENDAR
"""


class CalendarTests(unittest.TestCase):
    def test_events_for_day_handles_recurrence_allday_and_cancelled(self):
        cal = icalendar.Calendar.from_ical(ICS)
        with mock.patch.object(google_calendar, "_fetch_calendar", return_value=cal):
            events = google_calendar.get_events_for_day("https://x", date(2026, 11, 12), SP)
        titles = sorted(e["title"] for e in events)
        self.assertEqual(titles, ["Daily", "Feriado"])
        daily = next(e for e in events if e["title"] == "Daily")
        self.assertEqual(daily["starts_at"].hour, 7)  # 10Z = 07h SP
        self.assertTrue(next(e for e in events if e["title"] == "Feriado")["all_day"])

    def test_ical_url_validation(self):
        self.assertTrue(google_calendar.is_valid_ical_url("https://calendar.google.com/a.ics"))
        self.assertFalse(google_calendar.is_valid_ical_url("http://calendar.google.com/a.ics"))


class UrlHelpersTests(unittest.TestCase):
    def test_webcal_becomes_https(self):
        self.assertEqual(google_calendar.normalize_ical_url(" webcal://a.com/x.ics "), "https://a.com/x.ics")

    def test_public_google_url_detected(self):
        self.assertTrue(google_calendar.is_public_google_url(
            "https://calendar.google.com/calendar/ical/a%40b.com/public/basic.ics"))
        self.assertFalse(google_calendar.is_public_google_url(
            "https://calendar.google.com/calendar/ical/a%40b.com/private-abc/basic.ics"))


class BuildAgendaTests(unittest.TestCase):
    def test_splits_overdue_and_reports_errors(self):
        now = datetime(2026, 11, 12, 10, 0, tzinfo=SP)
        jira_tasks = [
            {"key": "A-1", "title": "velha", "due_date": "2026-11-10", "status": "To Do",
             "project": "P", "issue_type": "Task", "url": "u"},
            {"key": "A-2", "title": "hoje", "due_date": "2026-11-12", "status": "To Do",
             "project": "P", "issue_type": "Task", "url": "u"},
        ]
        sources = [
            {"id": 1, "source_type": "Jira", "active": 1},
            {"id": 2, "source_type": "Google Calendar", "active": 1},
        ]
        creds = {"site_url": "s", "email": "e", "token": "t"}
        with mock.patch.object(agenda.jira, "get_open_tasks_due_until_today", return_value=jira_tasks), \
             mock.patch.object(agenda.google_calendar, "get_events_for_day", side_effect=RuntimeError("boom")):
            result = agenda.build_agenda(sources, lambda _id: creds, "America/Sao_Paulo", now=now)
        self.assertEqual([i["key"] for i in result["overdue"]], ["A-1"])
        self.assertEqual([i["key"] for i in result["today"]], ["A-2"])
        self.assertEqual(result["errors"][0]["message"], "boom")


class NotifierTests(unittest.TestCase):
    def setUp(self):
        from services import notifier
        self.notifier = notifier
        self.store = {"notify_enabled": "1", "notify_time": "08:00",
                      "timezone": "America/Sao_Paulo", "last_notified": ""}
        patches = [
            mock.patch.object(notifier, "get_settings", lambda app: dict(self.store)),
            mock.patch.object(notifier, "save_settings", lambda app, v: self.store.update(v)),
            mock.patch.object(notifier, "notify_now", lambda app: True),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def at(self, hour, minute=0, day=12):
        return datetime(2026, 11, day, hour, minute, tzinfo=SP)

    def test_waits_until_time(self):
        self.assertFalse(self.notifier.check_once(None, self.at(7, 59)))

    def test_fires_once_per_day(self):
        self.assertTrue(self.notifier.check_once(None, self.at(8, 0)))
        self.assertFalse(self.notifier.check_once(None, self.at(9, 0)))
        self.assertTrue(self.notifier.check_once(None, self.at(8, 0, day=13)))

    def test_disabled(self):
        self.store["notify_enabled"] = "0"
        self.assertFalse(self.notifier.check_once(None, self.at(10)))


if __name__ == "__main__":
    unittest.main()
