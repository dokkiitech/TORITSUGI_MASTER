import json
import unittest
from datetime import datetime, timezone

from toritsugi import mcp
from toritsugi.sync import MARKER

from helpers import FakeCalendar, event, make_state

NOW = datetime(2026, 10, 1, 0, 0, tzinfo=timezone.utc)
A, B = "a@example.com", "b@example.com"


def block(identifier, start, end, source=A):
    return event(identifier, start, end, extendedProperties={"private": {MARKER: source + ":x"}})


class McpToolTests(unittest.TestCase):
    def setUp(self):
        self.state = make_state(A, B)
        self.state["accounts"][0]["label"] = "Work"
        self.state["accounts"][1]["label"] = "Home"
        self.items = {A: [], B: []}
        self.fail = {}

    def call(self, name, **arguments):
        opened = lambda client, account: FakeCalendar(account["calendar_id"], self.items[account["calendar_id"]],
                                                       self.fail.get(account["calendar_id"]))
        ctx = mcp.Context(self.state, NOW, opened)
        reply = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                            "params": {"name": name, "arguments": arguments}}, ctx)["result"]
        if reply["isError"]:
            return reply["content"][0]["text"]
        self.assertEqual(json.loads(reply["content"][0]["text"]), reply["structuredContent"])
        return reply["structuredContent"]

    def test_list_events_merges_accounts_and_skips_blocks(self):
        self.items[A] = [
            event("e1", "2026-10-02T10:00:00+09:00", "2026-10-02T11:00:00+09:00", summary="Standup", iCalUID="u1",
                  location="Room 3", hangoutLink="https://meet.google.com/x",
                  attendees=[{"self": True, "responseStatus": "accepted"}]),
            event("e2", {"date": "2026-10-02"}, {"date": "2026-10-03"}, summary="Holiday", transparency="transparent"),
            event("e3", "2026-10-02T15:00:00+09:00", "2026-10-02T16:00:00+09:00", summary="Skipped",
                  attendees=[{"self": True, "responseStatus": "declined"}]),
            event("e4", "2026-10-05T10:00:00+09:00", "2026-10-05T11:00:00+09:00", summary="Next week"),
        ]
        self.items[B] = [
            event("f1", "2026-10-02T01:00:00Z", "2026-10-02T02:00:00Z", summary="Standup", iCalUID="u1"),
            block("f2", "2026-10-02T12:00:00+09:00", "2026-10-02T13:00:00+09:00"),
            event("f3", "2026-10-02T18:00:00+09:00", "2026-10-02T19:00:00+09:00", summary="Dinner", status="tentative"),
        ]
        result = self.call("list_events", start="2026-10-02")
        self.assertEqual(result["start"], "2026-10-02T00:00:00+09:00")
        self.assertEqual(result["end"], "2026-10-03T00:00:00+09:00")
        self.assertEqual([e.get("title") for e in result["events"]], ["Holiday", "Standup", "Dinner"])
        holiday, standup, dinner = result["events"]
        self.assertEqual((holiday["all_day"], holiday["start"], holiday["busy"]), (True, "2026-10-02", False))
        self.assertEqual(standup["start"], "2026-10-02T10:00:00+09:00")
        self.assertEqual((standup["calendar"], standup["also_on"], standup["my_response"]), ("Work", ["Home"], "accepted"))
        self.assertEqual((standup["location"], standup["meet"]), ("Room 3", "https://meet.google.com/x"))
        self.assertTrue(dinner["tentative"])
        self.assertEqual(result["errors"], [])

    def test_list_events_filters(self):
        self.items[A] = [event("e1", summary="Dentist")]
        self.items[B] = [event("f1", summary="Lunch", description="with dentist friend")]
        found = self.call("list_events", start="2026-10-02", query="DENTIST")
        self.assertEqual(len(found["events"]), 2)
        found = self.call("list_events", start="2026-10-02", calendars=["home"])
        self.assertEqual([e["title"] for e in found["events"]], ["Lunch"])
        self.assertIn("Connected calendars: Work, Home", self.call("list_events", calendars=["Club"]))
        self.assertIn("at most 31 days", self.call("list_events", start="2026-10-01", end="2026-11-15"))
        self.assertIn("end must be after start", self.call("list_events", start="2026-10-05", end="2026-10-01T00:00"))
        self.assertIn("Expected a date", self.call("list_events", start="tomorrow"))

    def test_private_sources_show_only_the_time(self):
        self.state["settings"]["private_sources"] = [B]
        self.items[B] = [event("f1", summary="Doctor", visibility="private"), event("f2", "2026-10-02T13:00:00+09:00",
                                                                                     "2026-10-02T14:00:00+09:00", summary="Open")]
        found = self.call("list_events", start="2026-10-02")["events"]
        self.assertEqual(found[0], {"calendar_id": B, "calendar": "Home", "start": "2026-10-02T10:00:00+09:00",
                                    "end": "2026-10-02T11:00:00+09:00", "all_day": False, "busy": True, "private": True})
        self.assertEqual(found[1]["title"], "Open")
        self.assertEqual(self.call("list_events", start="2026-10-02", query="doctor")["events"], [])

    def test_unreachable_calendars_are_reported(self):
        self.fail[B] = RuntimeError("invalid_grant")
        self.items[A] = [event("e1", summary="Standup")]
        found = self.call("list_events", start="2026-10-02")
        self.assertEqual(len(found["events"]), 1)
        self.assertEqual(found["errors"], [{"calendar_id": B, "calendar": "Home", "error": "invalid_grant"}])
        free = self.call("find_free_time", start="2026-10-02")
        self.assertEqual(free["errors"][0]["calendar_id"], B)
        self.assertIsNotNone(free["note"])

    def test_find_free_time(self):
        self.items[A] = [
            event("e1", "2026-10-02T10:00:00+09:00", "2026-10-02T11:00:00+09:00"),
            event("e2", "2026-10-02T13:00:00+09:00", "2026-10-02T14:00:00+09:00", transparency="transparent"),
            event("e3", "2026-10-02T15:00:00+09:00", "2026-10-02T16:00:00+09:00",
                  attendees=[{"self": True, "responseStatus": "declined"}]),
        ]
        self.items[B] = [
            event("f1", "2026-10-02T10:30:00+09:00", "2026-10-02T12:00:00+09:00"),
            block("f2", "2026-10-02T16:00:00+09:00", "2026-10-02T17:40:00+09:00"),
        ]
        free = self.call("find_free_time", start="2026-10-02", end="2026-10-02", day_start="09:00", day_end="18:00")
        self.assertEqual([(s["start"][11:16], s["end"][11:16], s["minutes"]) for s in free["slots"]],
                         [("09:00", "10:00", 60), ("12:00", "16:00", 240)])
        free = self.call("find_free_time", start="2026-10-02", end="2026-10-02", day_start="09:00", day_end="18:00",
                         min_minutes=90)
        self.assertEqual(len(free["slots"]), 1)
        weekend = self.call("find_free_time", start="2026-10-03", end="2026-10-04", weekdays_only=True)
        self.assertEqual(weekend["slots"], [])
        whole = self.call("find_free_time", start="2026-10-03", end="2026-10-03")
        self.assertEqual(whole["slots"], [{"start": "2026-10-03T00:00:00+09:00", "end": "2026-10-04T00:00:00+09:00", "minutes": 1440}])
        self.assertIn("day_start must look like", self.call("find_free_time", day_start="9am"))
        self.assertIn("min_minutes", self.call("find_free_time", min_minutes=2))

    def test_free_time_starts_now_and_counts_all_day_busy_events(self):
        self.items[A] = [event("e1", {"date": "2026-10-02"}, {"date": "2026-10-03"}, summary="Trip")]
        free = self.call("find_free_time", end="2026-10-02")
        self.assertEqual(free["start"], "2026-10-01T09:00:00+09:00")
        self.assertEqual(free["slots"], [{"start": "2026-10-01T09:00:00+09:00", "end": "2026-10-02T00:00:00+09:00", "minutes": 900}])

    def test_sync_status(self):
        self.state["accounts"][0].update(status="ok", error=None)
        self.state["accounts"][1].update(status="expired", error="invalid_grant")
        self.state["settings"].update(master=A, private_sources=[B])
        self.state["mirrors"] = {json.dumps([A, "e1", B], separators=(",", ":")): ["d", "2026-10-02T02:00:00+00:00"],
                                 json.dumps([B, "f1", A], separators=(",", ":")): ["d", "2026-10-02T02:00:00+00:00"],
                                 json.dumps([A, "e2", B], separators=(",", ":")): ["d", "2026-10-02T02:00:00+00:00"]}
        self.state["sync"].update(last_run="2026-10-01T00:00:05+00:00",
                                  last_result={"source_events": 4, "mirrors": 3, "written": 1, "deleted": 0, "pending": 0})
        status = self.call("get_sync_status")
        self.assertEqual(status["last_sync"], "2026-10-01T09:00:05+09:00")
        self.assertEqual(status["last_result"]["source_events"], 4)
        self.assertEqual(status["accounts"][0], {"calendar_id": A, "label": "Work", "status": "ok", "error": None,
                                                 "blocks": 1, "master": True, "private_source": False})
        self.assertEqual((status["accounts"][1]["status"], status["accounts"][1]["blocks"]), ("expired", 2))


if __name__ == "__main__":
    unittest.main()
