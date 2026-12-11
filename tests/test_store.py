import tempfile
import unittest
from pathlib import Path

from toritsugi.store import Conflict, FileStore, update


class StoreTests(unittest.TestCase):
    def test_file_store_detects_a_concurrent_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = FileStore(Path(tmp) / "state.json")
            state, etag = store.get()
            self.assertIsNone(etag)
            store.put(state, etag)
            first, etag1 = store.get()
            second, etag2 = store.get()
            store.put(first, etag1)
            first["settings"]["language"] = "ja"
            store.put(first, store.get()[1])
            with self.assertRaises(Conflict):
                store.put(second, etag2)

    def test_update_retries_on_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = FileStore(Path(tmp) / "state.json")
            store.put(store.get()[0], None)
            calls = []

            def change(state):
                calls.append(1)
                if len(calls) == 1:
                    other, etag = store.get()
                    other["settings"]["sync_every"] = 10
                    store.put(other, etag)
                state["settings"]["language"] = "ja"

            update(store, change, sleep=lambda _: None)
            state, _ = store.get()
            self.assertEqual((len(calls), state["settings"]["language"], state["settings"]["sync_every"]), (2, "ja", 10))


if __name__ == "__main__":
    unittest.main()
