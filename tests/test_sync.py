import unittest
from datetime import datetime, timezone
from unittest import mock

from toritsugi import sync
from toritsugi.sync import MARKER, mirror_id, reconcile

from helpers import FakeCalendar, event, make_state


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.a = FakeCalendar("a@example.com", [event("e1", summary="Secret A", description="Private")])
        self.b = FakeCalendar("b@example.com", [event("e2", summary="Secret B")])
        self.state = make_state(self.a.id, self.b.id)
        self.now = datetime(2026, 10, 1, tzinfo=timezone.utc)

    def sync(self, *extra):
        return reconcile([self.a, self.b, *extra], self.state, self.now)

    def test_bidirectional_and_private_and_idempotent(self):
        self.assertEqual(self.sync()["mirrors"], 2)
        identifier, body = self.b.writes[0]
        self.assertEqual(identifier, mirror_id(self.a.id, "e1", self.b.id))
        self.assertEqual((body["summary"], body["visibility"], body["transparency"]), ("予定あり", "private", "opaque"))
        self.assertNotIn("description", body)
        self.assertEqual(body["extendedProperties"]["private"][MARKER], "a@example.com:e1")
        self.sync()
        self.assertEqual((len(self.a.writes), len(self.b.writes)), (1, 1))

    def test_busy_text_follows_the_language(self):
        self.state["settings"]["language"] = "en"
        self.sync()
        self.assertEqual(self.b.writes[0][1]["summary"], "Busy")

    def test_change_and_deletion(self):
        self.sync()
        self.a.items[0]["end"] = {"dateTime": "2026-10-02T12:00:00+09:00"}
        self.sync()
        self.assertEqual(len(self.b.writes), 2)
        self.a.items.clear()
        result = self.sync()
        self.assertEqual(self.b.deletes, [mirror_id(self.a.id, "e1", self.b.id)])
        self.assertEqual(result["deleted"], 1)
        self.assertEqual(list(self.state["mirrors"]), ['["b@example.com","e2","a@example.com"]'])

    def test_out_of_time_keeps_pending_writes_for_the_next_run(self):
        self.a.items.append(event("e3"))
        clock = iter([0, 10, 10])
        with mock.patch.object(sync.time, "monotonic", lambda: next(clock, 10)):
            result = reconcile([self.a, self.b], self.state, self.now, deadline=5)
        self.assertEqual(result["pending"], 2)
        self.assertEqual(len(self.state["mirrors"]), 1)
        self.assertEqual(self.sync()["pending"], 0)
        self.assertEqual(len(self.state["mirrors"]), 3)

    def test_out_of_time_keeps_pending_deletes_listed(self):
        self.sync()
        self.a.items.clear()
        with mock.patch.object(sync.time, "monotonic", lambda: 10):
            result = reconcile([self.a, self.b], self.state, self.now, deadline=5)
        self.assertEqual((result["pending"], self.b.deletes), (1, []))
        self.sync()
        self.assertEqual(self.b.deletes, [mirror_id(self.a.id, "e1", self.b.id)])

    def test_past_event_keeps_mirror_and_leaves_state(self):
        self.sync()
        self.now = datetime(2026, 10, 4, tzinfo=timezone.utc)
        self.a.items.clear()
        self.b.items.clear()
        self.sync()
        self.assertEqual((self.a.deletes, self.b.deletes, self.state["mirrors"]), ([], [], {}))

    def test_ignores_mirrors_free_declined_and_shared_invites(self):
        self.a.items.extend([
            event("mirror", extendedProperties={"private": {MARKER: "x:y"}}),
            event("free", transparency="transparent"),
            event("declined", attendees=[{"self": True, "responseStatus": "declined"}]),
            event("shared", iCalUID="same@example.com"),
        ])
        self.b.items.append(event("other-copy", iCalUID="same@example.com"))
        self.sync()
        self.assertEqual((len(self.a.writes), len(self.b.writes)), (1, 1))

    def test_master_receives_details_with_the_source_nickname(self):
        self.a.items[0].update(location="Office", hangoutLink="https://meet.google.com/x",
                               attendees=[{"email": "guest@example.com"}])
        self.state["accounts"][0]["label"] = "Personal"
        c = FakeCalendar("c@example.com", [event("e3", summary="Secret C")])
        self.state["settings"]["master"] = self.b.id
        self.assertEqual(self.sync(c)["mirrors"], 6)
        details = dict(self.b.writes)[mirror_id(self.a.id, "e1", self.b.id)]
        self.assertEqual((details["summary"], details["location"], details["visibility"]), ("Secret A", "Office", "default"))
        self.assertEqual(details["description"], "Private\n\nGoogle Meet: https://meet.google.com/x\n\n元のカレンダー: Personal")
        self.assertNotIn("attendees", details)
        for calendar in (self.a, c):
            for _, body in calendar.writes:
                self.assertEqual((body["summary"], body["visibility"]), ("予定あり", "private"))

    def test_private_source_stays_private_on_master(self):
        c = FakeCalendar("c@example.com", [event("e3", summary="Family")])
        self.state["settings"].update(master=self.b.id, private_sources=[c.id])
        self.sync(c)
        writes = dict(self.b.writes)
        self.assertEqual(writes[mirror_id(c.id, "e3", self.b.id)]["visibility"], "private")
        self.assertEqual(writes[mirror_id(self.a.id, "e1", self.b.id)]["visibility"], "default")

    def test_free_events_reach_only_the_master(self):
        self.a.items.append(event("free", summary="Lunch", transparency="transparent"))
        c = FakeCalendar("c@example.com", [])
        self.state["settings"]["master"] = self.b.id
        self.sync(c)
        free = dict(self.b.writes)[mirror_id(self.a.id, "free", self.b.id)]
        self.assertEqual((free["transparency"], free["summary"]), ("transparent", "Lunch"))
        self.assertNotIn(mirror_id(self.a.id, "free", c.id), dict(c.writes))

    def test_free_time_on_master_becomes_meeting_slot(self):
        self.b.items.append(event("slot", summary="Focus", transparency="transparent"))
        self.state["settings"]["master"] = self.b.id
        self.sync()
        slot = dict(self.a.writes)[mirror_id(self.b.id, "slot", self.a.id)]
        self.assertEqual((slot["summary"], slot["transparency"]), ("予定あり（MTG可能）", "transparent"))

    def test_changing_master_rewrites_existing_mirrors(self):
        self.sync()
        self.state["settings"]["master"] = self.a.id
        self.sync()
        self.assertEqual(self.a.writes[1][1]["summary"], "Secret B")
        self.assertEqual(len(self.b.writes), 1)

    def test_an_unreachable_account_keeps_its_blocks(self):
        c = FakeCalendar("c@example.com", [event("e3")])
        self.sync(c)
        kept = {k for k in self.state["mirrors"] if "c@example.com" in k}
        result = reconcile([self.a, self.b], self.state, self.now, frozen={c.id})
        self.assertEqual(result["deleted"], 0)
        self.assertTrue(kept <= set(self.state["mirrors"]))
        self.assertEqual(self.a.deletes + self.b.deletes, [])


if __name__ == "__main__":
    unittest.main()
