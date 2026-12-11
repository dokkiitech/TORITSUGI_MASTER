import unittest
from datetime import datetime, timezone
from unittest import mock

from toritsugi import release, worker
from toritsugi.google import ApiError
from toritsugi.state import new_state

from helpers import MemoryStore

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=timezone.utc)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(release, "CURRENT", "20261211.2")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.state = new_state()

    def test_compares_date_versions(self):
        self.assertTrue(release.newer("20261211.3", "20261211.2"))
        self.assertTrue(release.newer("20261212", "20261211.9"))
        self.assertTrue(release.newer("20261211.2", "20261211"))
        self.assertFalse(release.newer("20261211", "20261211"))
        self.assertFalse(release.newer("20261210", "20261211"))
        self.assertFalse(release.newer("20261212", "dev"))
        self.assertFalse(release.newer(None, "20261211"))

    def test_checks_once_a_day(self):
        self.assertTrue(release.due(self.state, NOW))
        release.check(self.state, NOW, fetch=lambda: "20261212")
        self.assertEqual(self.state["release"], {"latest": "20261212", "checked_at": "2026-12-12T03:00:00+00:00"})
        self.assertFalse(release.due(self.state, NOW.replace(hour=20)))
        self.assertTrue(release.due(self.state, NOW.replace(day=13)))

    def test_development_builds_never_check(self):
        with mock.patch.object(release, "CURRENT", "dev"):
            self.assertFalse(release.due(self.state, NOW))
            self.assertFalse(release.view(self.state)["update_available"])

    def test_a_failed_check_keeps_the_last_answer(self):
        self.state["release"]["latest"] = "20261212"

        def offline():
            raise ApiError(403, "rate limited")
        release.check(self.state, NOW, fetch=offline)
        self.assertEqual(self.state["release"]["latest"], "20261212")
        self.assertFalse(release.due(self.state, NOW))

    def test_view_says_when_an_update_is_out(self):
        self.assertEqual(release.view(self.state), {"current": "20261211.2", "latest": None, "update_available": False})
        self.state["release"]["latest"] = "20261211.3"
        self.assertTrue(release.view(self.state)["update_available"])

    def test_reads_the_tag_of_the_latest_release(self):
        with mock.patch.object(release, "request_json", return_value={"tag_name": "v20261212.2"}) as fetch:
            self.assertEqual(release.fetch_latest(), "20261212.2")
        self.assertEqual(fetch.call_args.args[0], release.LATEST_URL)
        with mock.patch.object(release, "request_json", return_value={"tag_name": "nightly"}):
            self.assertIsNone(release.fetch_latest())

    def test_worker_checks_even_with_nothing_else_to_do(self):
        store = MemoryStore(self.state)
        with mock.patch.object(release, "fetch_latest", return_value="20261212"):
            result = worker.run(store, now=NOW)
        self.assertTrue(result["saved"])
        self.assertEqual(store.state["release"]["latest"], "20261212")
        with mock.patch.object(release, "fetch_latest") as fetch:
            worker.run(store, now=NOW.replace(hour=4))
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
