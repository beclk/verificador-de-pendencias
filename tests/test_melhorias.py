import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet

os.environ.setdefault("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())

from services import agenda, cache, notifier  # noqa: E402

SP = ZoneInfo("America/Sao_Paulo")
NOW = datetime(2026, 11, 12, 10, 0, tzinfo=SP)


def task(key, due, priority=None):
    return {"key": key, "title": key, "due_date": due, "status": "To Do",
            "project": "P", "issue_type": "Task", "url": "u", "priority": priority}


class SoonAndCacheTests(unittest.TestCase):
    def setUp(self):
        cache.invalidate()

    def test_soon_tasks_go_to_their_own_list(self):
        tasks = [task("A-1", "2026-11-11"), task("A-2", "2026-11-12"), task("A-3", "2026-11-14")]
        with mock.patch.object(agenda.jira, "get_open_tasks_due_until", return_value=tasks) as m:
            result = agenda.build_agenda([{"id": 1, "source_type": "Jira", "active": 1}],
                                         lambda _: {"site_url": "s", "email": "e", "token": "t"},
                                         "America/Sao_Paulo", now=NOW, lookahead_days=3)
        self.assertEqual(m.call_args.args[3], 3)
        self.assertEqual([i["key"] for i in result["overdue"]], ["A-1"])
        self.assertEqual([i["key"] for i in result["today"]], ["A-2"])
        self.assertEqual([i["key"] for i in result["soon"]], ["A-3"])

    def test_priority_orders_same_day(self):
        tasks = [task("L", "2026-11-12", "Low"), task("H", "2026-11-12", "Highest")]
        with mock.patch.object(agenda.jira, "get_open_tasks_due_until", return_value=tasks):
            result = agenda.build_agenda([{"id": 1, "source_type": "Jira", "active": 1}],
                                         lambda _: {"site_url": "s", "email": "e", "token": "t"},
                                         "America/Sao_Paulo", now=NOW)
        self.assertEqual([i["key"] for i in result["today"]], ["H", "L"])

    def test_cache_avoids_second_call_and_reclassifies(self):
        src = [{"id": 7, "source_type": "Jira", "active": 1}]
        creds = lambda _: {"site_url": "s", "email": "e", "token": "t"}
        with mock.patch.object(agenda.jira, "get_open_tasks_due_until",
                               return_value=[task("A", "2026-11-12")]) as m:
            agenda.build_agenda(src, creds, "America/Sao_Paulo", now=NOW)
            agenda.build_agenda(src, creds, "America/Sao_Paulo", now=NOW)
            self.assertEqual(m.call_count, 1)
            agenda.build_agenda(src, creds, "America/Sao_Paulo", now=NOW, use_cache=False)
            self.assertEqual(m.call_count, 2)

    def test_inactive_source_is_skipped(self):
        with mock.patch.object(agenda.jira, "get_open_tasks_due_until") as m:
            agenda.build_agenda([{"id": 1, "source_type": "Jira", "active": 0}],
                                lambda _: {}, "UTC", now=NOW)
        m.assert_not_called()


class EventReminderTests(unittest.TestCase):
    def setUp(self):
        notifier._reminded.clear()

    def ev(self, minutes, state="upcoming", all_day=False):
        return {"kind": "event", "uid": f"u{minutes}", "title": f"E{minutes}",
                "all_day": all_day, "state": state,
                "due_at": (NOW + timedelta(minutes=minutes)).isoformat()}

    def test_only_events_inside_window(self):
        items = [self.ev(5), self.ev(30), self.ev(5, all_day=True), self.ev(-5, state="now")]
        titles = [i["title"] for _, i, _ in notifier.due_reminders(items, NOW, 10)]
        self.assertEqual(titles, ["E5"])

    def test_zero_minutes_disables(self):
        self.assertEqual(notifier.due_reminders([self.ev(5)], NOW, 0), [])

    def test_does_not_repeat(self):
        store = {"notify_enabled": "1", "event_reminder_minutes": "10",
                 "timezone": "America/Sao_Paulo", "lookahead_days": "0"}
        with mock.patch.object(notifier, "get_settings", lambda app: store), \
             mock.patch.object(notifier, "_agenda", lambda app, s: {"today": [self.ev(5)]}), \
             mock.patch.object(notifier, "show_toast") as toast:
            self.assertEqual(notifier.check_event_reminders(None, NOW), 1)
            self.assertEqual(notifier.check_event_reminders(None, NOW), 0)
        self.assertIn("E5", toast.call_args.args[0])


class EnsureKeyTests(unittest.TestCase):
    def test_missing_key_is_generated_and_saved(self):
        import security
        from dotenv import dotenv_values
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {}, clear=True):
            path = os.path.join(tmp, ".env")
            with open(path, "w", encoding="utf-8") as f:
                f.write("TOKEN_ENCRYPTION_KEY=")  # como vem do .env.example
            key = security.ensure_key(path)
            self.assertEqual(dotenv_values(path)["TOKEN_ENCRYPTION_KEY"], key)
            self.assertEqual(security.ensure_key(path), key)  # não gera outra
            Fernet(key.encode())  # chave válida


class WrongKeyTests(unittest.TestCase):
    def test_token_saved_with_other_key_gives_clear_error(self):
        import security
        other = Fernet(Fernet.generate_key()).encrypt(b"tok").decode()
        with self.assertRaises(RuntimeError) as ctx:
            security.decrypt_token(other)
        self.assertIn("TOKEN_ENCRYPTION_KEY", str(ctx.exception))


class CalendarTestMessageTests(unittest.TestCase):
    def test_reports_todays_events_or_feed_delay(self):
        import icalendar
        from connectors import google_calendar as g
        from tests.test_agenda import ICS
        from datetime import date
        cal = icalendar.Calendar.from_ical(ICS)
        with mock.patch.object(g, "_fetch_calendar", return_value=cal):
            hoje = g.test_connection("https://x", SP, date(2026, 11, 12))
            vazio = g.test_connection("https://x", SP, date(2025, 1, 1))
        self.assertIn("2 evento(s) hoje", hoje["message"])
        self.assertIn("Nenhum evento hoje", vazio["message"])


class GoogleLinkHintTests(unittest.TestCase):
    def test_share_and_embed_links_get_guidance(self):
        from connectors import google_calendar as g
        self.assertIn("COMPARTILHAR", g.wrong_google_link_hint(
            "https://calendar.google.com/calendar/u/0?cid=abc"))
        self.assertIn("INCORPORAR", g.wrong_google_link_hint(
            "https://calendar.google.com/calendar/embed?src=a%40b.com"))
        self.assertIsNone(g.wrong_google_link_hint(
            "https://calendar.google.com/calendar/ical/a%40b.com/private-x/basic.ics"))

    def test_missing_scheme_is_added(self):
        from connectors import google_calendar as g
        self.assertEqual(g.normalize_ical_url("calendar.google.com/calendar/ical/x/basic.ics"),
                         "https://calendar.google.com/calendar/ical/x/basic.ics")


class AppTests(unittest.TestCase):
    def setUp(self):
        import app as app_module
        self.tmp = tempfile.TemporaryDirectory()

        class Cfg:
            SECRET_KEY = "x"
            TESTING = True
            DATABASE = os.path.join(self.tmp.name, "t.db")

        self.app = app_module.create_app(Cfg)
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_rejects_foreign_host(self):
        r = self.client.get("/health", headers={"Host": "evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_rejects_cross_origin_write(self):
        r = self.client.put("/settings/", json={"notify_time": "09:00"},
                            headers={"Host": "127.0.0.1:5000", "Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_local_write_and_new_settings_validation(self):
        h = {"Host": "127.0.0.1:5000", "Origin": "http://127.0.0.1:5000"}
        ok = self.client.put("/settings/", json={"lookahead_days": "5", "event_reminder_minutes": 15}, headers=h)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.get_json()["lookahead_days"], "5")
        bad = self.client.put("/settings/", json={"lookahead_days": "99"}, headers=h)
        self.assertEqual(bad.status_code, 400)

    def test_tasks_route_reads_credentials_inside_worker_threads(self):
        # Regressão: as threads de consulta não têm app context do Flask.
        from database import create_source
        create_source(self.app, "Jira", "https://x.atlassian.net", "e@x", "tok")
        cache.invalidate()
        with mock.patch.object(agenda.jira, "get_open_tasks_due_until",
                               return_value=[task("A-1", "2026-11-12")]):
            r = self.client.get("/tasks?tz=America/Sao_Paulo&force=1",
                                headers={"Host": "127.0.0.1:5000"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["errors"], [])

    def test_toggle_source(self):
        from database import create_source, list_sources
        sid = create_source(self.app, "Jira", "https://x.atlassian.net", "e@x", "tok")
        h = {"Host": "localhost:5000"}
        r = self.client.patch(f"/sources/{sid}", json={"active": False}, headers=h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(list_sources(self.app)[0]["active"], 0)
        self.assertEqual(self.client.patch("/sources/999", json={"active": True}, headers=h).status_code, 404)
        self.assertEqual(self.client.patch(f"/sources/{sid}", json={"active": "x"}, headers=h).status_code, 400)


if __name__ == "__main__":
    unittest.main()
