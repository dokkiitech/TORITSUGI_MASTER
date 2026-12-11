import unittest
from datetime import datetime, timezone

from toritsugi import agenda, notify

from helpers import FakeCalendar, event

TOKYO = agenda.zone("Asia/Tokyo")
NOW = datetime(2026, 10, 8, 12, tzinfo=timezone.utc)


def day_event(identifier, start, end, **extra):
    return event(identifier, f"2026-10-09T{start}:00+09:00", f"2026-10-09T{end}:00+09:00", **extra)


class AgendaTests(unittest.TestCase):
    def test_tomorrow_in_the_configured_time_zone(self):
        self.assertEqual(agenda.agenda_day(datetime(2026, 10, 8, 16, tzinfo=timezone.utc), TOKYO).date().isoformat(), "2026-10-10")
        self.assertEqual(agenda.agenda_day(NOW, TOKYO).date().isoformat(), "2026-10-09")

    def test_per_account_marks_and_masks(self):
        a = FakeCalendar("a@example.com", [
            day_event("t", "09:00", "10:00", summary="Draft", status="tentative"),
            day_event("u", "11:00", "12:00", summary="Invite", attendees=[{"self": True, "responseStatus": "needsAction"}]),
            day_event("p", "13:00", "14:00", summary="Doctor", visibility="private"),
            day_event("w", "08:00", "09:00", eventType="workingLocation"),
            event("night", "2026-10-08T23:00:00+09:00", "2026-10-09T01:00:00+09:00", summary="Late"),
        ])
        day = agenda.per_account([a], {"a@example.com": "Personal"}, NOW, TOKYO, masked={"a@example.com"})
        events = day["sections"][0]["events"]
        self.assertEqual(day["sections"][0]["name"], "Personal")
        self.assertEqual([(e["start"], e["end"]) for e in events], [(None, "01:00"), ("09:00", "10:00"), ("11:00", "12:00"), ("13:00", "14:00")])
        self.assertTrue(events[1]["tentative"] and events[2]["unanswered"] and events[3]["private"])
        self.assertNotIn("title", events[3])

    def test_a_failing_calendar_does_not_hide_the_others(self):
        broken = FakeCalendar("x@example.com", [], fail=RuntimeError("boom"))
        ok = FakeCalendar("a@example.com", [day_event("e", "09:00", "10:00", summary="Ok")])
        day = agenda.per_account([broken, ok], {}, NOW, TOKYO)
        self.assertEqual(day["sections"][0]["error"], "boom")
        self.assertEqual(day["total"], 1)

    def test_merged_list_drops_private_and_duplicates(self):
        a = FakeCalendar("a@example.com", [day_event("1", "09:00", "10:00", summary="Shared", iCalUID="x"),
                                           day_event("2", "12:00", "13:00", summary="Secret", visibility="private")])
        b = FakeCalendar("b@example.com", [event("3", "2026-10-09T00:00:00Z", "2026-10-09T01:00:00Z", summary="Shared", iCalUID="x")])
        day = agenda.merged([a, b], NOW, TOKYO)
        self.assertEqual([e["title"] for e in day["events"]], ["Shared"])


class NotifyTests(unittest.TestCase):
    def setUp(self):
        a = FakeCalendar("a@example.com", [day_event("e", "09:30", "10:30", summary="*Review*", location="Room 1")])
        self.day = agenda.per_account([a], {"a@example.com": "Work"}, NOW, TOKYO)
        self.list = agenda.merged([a], NOW, TOKYO)

    def test_service_detection(self):
        self.assertEqual(notify.service_of("https://discord.com/api/webhooks/1/x"), "discord")
        self.assertEqual(notify.service_of("https://hooks.slack.com/services/T/B/x"), "slack")
        self.assertIsNone(notify.service_of("http://discord.com/api/webhooks/1/x"))
        self.assertIsNone(notify.service_of("https://example.com/hook"))

    def test_discord_detailed_in_japanese(self):
        (message,) = notify.render("discord", "detailed", self.day, "ja")
        embed = message["embeds"][0]
        self.assertEqual(embed["title"], "📅 10/9（金）の予定")
        self.assertEqual(embed["fields"][0]["name"], "Work (1)")
        self.assertIn("`09:30–10:30` \\*Review\\*", embed["fields"][0]["value"])
        self.assertIn("📍 Room 1", embed["fields"][0]["value"])

    def test_slack_list_in_english(self):
        (message,) = notify.render("slack", "list", self.list, "en")
        self.assertEqual(message["text"], "📅 Fri, 10/9")
        self.assertIn("`09:30–10:30` *Review*", message["blocks"][1]["text"]["text"])

    def test_long_days_are_truncated(self):
        many = FakeCalendar("a@example.com", [day_event(str(i), "09:00", "10:00", summary="x" * 60) for i in range(60)])
        day = agenda.per_account([many], {}, NOW, TOKYO)
        value = notify.render("discord", "detailed", day, "en")[0]["embeds"][0]["fields"][0]["value"]
        self.assertLessEqual(len(value), notify.FIELD_LIMIT)
        self.assertIn("more", value)


if __name__ == "__main__":
    unittest.main()
