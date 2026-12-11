import unittest
from datetime import datetime, timezone
from unittest import mock

from toritsugi import worker
from toritsugi.google import ApiError

from helpers import FakeCalendar, MemoryStore, event, make_state

NOW = datetime(2026, 10, 8, 14, 5, tzinfo=timezone.utc)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.calendars = {
            "a@example.com": FakeCalendar("a@example.com", [event("e1")]),
            "b@example.com": FakeCalendar("b@example.com", []),
        }
        self.state = make_state(*self.calendars)
        self.posts = []
        patcher = mock.patch.object(worker, "Calendar", side_effect=self.calendar)
        patcher.start()
        self.addCleanup(patcher.stop)

    def calendar(self, client, account):
        found = self.calendars[account["calendar_id"]]
        if isinstance(found, Exception):
            raise found
        return found

    def run_tick(self, store=None, now=NOW, **kw):
        store = store or MemoryStore(self.state)
        return worker.run(store, now=now, post=lambda url, payload: self.posts.append((url, payload)), **kw), store

    def test_syncs_when_due_and_saves(self):
        result, store = self.run_tick()
        self.assertTrue(result["synced"] and result["saved"])
        self.assertEqual(len(store.state["mirrors"]), 1)
        self.assertEqual(store.state["sync"]["last_run"], "2026-10-08T14:05:00+00:00")

    def test_waits_for_the_interval(self):
        self.state["sync"]["last_run"] = "2026-10-08T14:00:00+00:00"
        self.state["settings"]["sync_every"] = 15
        result, store = self.run_tick()
        self.assertEqual((result["synced"], result["saved"], store.puts), (False, False, 0))

    def test_syncs_on_the_clock(self):
        self.state["settings"]["sync_every"] = 30
        self.state["sync"]["last_run"] = "2026-10-08T14:00:02+00:00"
        at = lambda h, m, s=3: datetime(2026, 10, 8, h, m, s, tzinfo=timezone.utc)
        self.assertFalse(worker.sync_due(self.state, at(14, 25)))
        self.assertTrue(worker.sync_due(self.state, at(14, 30)))
        self.state["sync"]["last_run"] = "2026-10-08T14:17:40+00:00"
        self.assertFalse(worker.sync_due(self.state, at(14, 25)))
        self.assertTrue(worker.sync_due(self.state, at(14, 30)))
        self.state["settings"].update(sync_every=15, timezone="Asia/Kolkata")
        self.state["sync"]["last_run"] = "2026-10-08T14:00:02+00:00"
        self.assertTrue(worker.sync_due(self.state, at(14, 15)))
        self.state["settings"].update(sync_every=30, timezone="Asia/Kathmandu")
        self.assertFalse(worker.sync_due(self.state, at(14, 10)))
        self.assertTrue(worker.sync_due(self.state, at(14, 15)))

    def test_nothing_runs_before_setup_is_complete(self):
        self.state["setup_complete"] = False
        result, store = self.run_tick()
        self.assertEqual((result["synced"], store.puts), (False, 0))

    def test_sends_a_due_notification_once(self):
        self.state["webhooks"] = [{"id": "w", "service": "discord", "name": "Daily", "url": "https://discord.com/api/webhooks/1/x",
                                   "format": "detailed", "time": "23:00", "enabled": True, "last_sent": None}]
        self.state["sync"]["last_run"] = "2026-10-08T14:04:00+00:00"
        result, store = self.run_tick()
        self.assertEqual(result["sent"], ["w"])
        self.assertEqual(len(self.posts), 1)
        result, store = self.run_tick(store, now=datetime(2026, 10, 8, 14, 10, tzinfo=timezone.utc))
        self.assertEqual(result["sent"], [])

    def test_not_before_the_time_and_not_when_disabled(self):
        self.state["webhooks"] = [{"id": "w", "service": "slack", "name": "Morning", "url": "https://hooks.slack.com/services/a",
                                   "format": "list", "time": "23:30", "enabled": True, "last_sent": None},
                                  {"id": "off", "service": "slack", "name": "Off", "url": "https://hooks.slack.com/services/b",
                                   "format": "list", "time": "07:00", "enabled": False, "last_sent": None}]
        self.state["sync"]["last_run"] = "2026-10-08T14:04:00+00:00"
        result, _ = self.run_tick()
        self.assertEqual(result["sent"], [])

    def test_expired_account_is_flagged_and_its_blocks_kept(self):
        self.calendars["c@example.com"] = FakeCalendar("c@example.com", [event("e3")])
        self.state = make_state(*self.calendars)
        result, store = self.run_tick()
        self.calendars["c@example.com"] = ApiError(400, "invalid_grant")
        later = datetime(2026, 10, 8, 14, 15, tzinfo=timezone.utc)
        result, store = self.run_tick(store, now=later)
        account = next(a for a in store.state["accounts"] if a["calendar_id"] == "c@example.com")
        self.assertEqual(account["status"], "expired")
        self.assertEqual(self.calendars["a@example.com"].deletes, [])
        self.assertTrue(any("c@example.com" in k for k in store.state["mirrors"]))

    def test_cleanup_deletes_blocks_then_revokes(self):
        removed = FakeCalendar("gone@example.com", [event("late", extendedProperties={"private": {"toritsugi_origin": "a:x"}}),
                                                    event("own")])
        self.calendars["gone@example.com"] = removed
        self.state["cleanup"] = [{"calendar_id": "gone@example.com", "refresh_token": "r", "blocks": ["b1", "b2"]}]
        self.state["sync"]["last_run"] = "2026-10-08T14:04:00+00:00"
        with mock.patch.object(worker, "revoke") as revoke:
            result, store = self.run_tick()
        self.assertEqual(removed.deletes, ["b1", "b2", "late"])
        revoke.assert_called_once_with("r")
        self.assertEqual((result["cleaned"], store.state["cleanup"]), (1, []))

    def test_agenda_tells_which_calendar_could_not_be_read(self):
        self.calendars["b@example.com"] = ApiError(400, '{"error": "invalid_grant", "error_description": "Token has been expired"}')
        self.state["webhooks"] = [{"id": "w", "service": "discord", "name": "Daily", "url": "https://discord.com/api/webhooks/1/x",
                                   "format": "detailed", "time": "23:00", "enabled": True, "last_sent": None}]
        self.state["sync"]["last_run"] = "2026-10-08T14:04:00+00:00"
        self.run_tick()
        fields = self.posts[0][1]["embeds"][0]["fields"]
        self.assertEqual(fields[1]["value"], "⚠️ 予定を取得できませんでした: invalid_grant")

    def test_conflict_saves_only_the_outcome(self):
        self.state["webhooks"] = [{"id": "w", "service": "discord", "name": "Daily", "url": "https://discord.com/api/webhooks/1/x",
                                   "format": "list", "time": "23:00", "enabled": True, "last_sent": None}]
        store = MemoryStore(self.state)

        def someone_renames(s):
            if s.puts == 0:
                s.before_put = someone_renames
                return
            s.state["accounts"][0]["label"] = "Renamed"
            s.version += 1
        store.before_put = someone_renames
        result, store = self.run_tick(store)
        self.assertEqual(result["saved"], "outcome")
        self.assertEqual(store.state["accounts"][0]["label"], "Renamed")
        self.assertIsNotNone(store.state["webhooks"][0]["last_sent"])
        self.assertIsNotNone(store.state["sync"]["last_run"])
        times = [a["at"] for a in store.state["activity"]]
        self.assertEqual(times, sorted(times, reverse=True))

    def test_only_one_run_at_a_time(self):
        self.state["sync"]["busy_until"] = "2026-10-08T14:08:00+00:00"
        result, store = self.run_tick()
        self.assertEqual((result.get("busy"), result["synced"], store.puts), (True, False, 0))
        self.state["sync"]["busy_until"] = "2026-10-08T14:01:00+00:00"
        result, store = self.run_tick()
        self.assertTrue(result["synced"])
        self.assertIsNone(store.state["sync"]["busy_until"])

    def test_conflict_keeps_the_mirrors_and_finished_cleanup(self):
        removed = FakeCalendar("gone@example.com", [])
        self.calendars["gone@example.com"] = removed
        self.state["cleanup"] = [{"calendar_id": "gone@example.com", "refresh_token": "r", "blocks": []}]
        store = MemoryStore(self.state)

        def someone_renames(s):
            if s.puts == 0:
                s.before_put = someone_renames
                return
            s.state["accounts"][0]["label"] = "Renamed"
            s.version += 1
        store.before_put = someone_renames
        with mock.patch.object(worker, "revoke"):
            result, store = self.run_tick(store)
        self.assertEqual(result["saved"], "outcome")
        self.assertEqual(len(store.state["mirrors"]), 1)
        self.assertEqual(store.state["cleanup"], [])
        self.assertIsNone(store.state["sync"]["busy_until"])

    def test_a_requested_sync_runs_even_when_not_due(self):
        self.state["sync"].update(last_run="2026-10-08T14:04:00+00:00", rerun_at="2026-10-08T14:04:30+00:00")
        result, store = self.run_tick()
        self.assertTrue(result["synced"])
        self.assertIsNone(store.state["sync"]["rerun_at"])

    def test_a_request_made_during_a_run_runs_once_more(self):
        store = MemoryStore(self.state)

        def press_sync_now(s):
            if s.puts == 0:
                s.before_put = press_sync_now
                return
            s.state["sync"]["rerun_at"] = "2026-10-08T14:05:30+00:00"
            s.version += 1
        store.before_put = press_sync_now
        result, store = self.run_tick(store)
        self.assertTrue(result.get("again") and result["synced"])
        self.assertIsNone(store.state["sync"]["rerun_at"])
        self.assertIsNone(store.state["sync"]["busy_until"])


if __name__ == "__main__":
    unittest.main()
