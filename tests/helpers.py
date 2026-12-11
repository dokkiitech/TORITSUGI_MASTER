import copy
import logging

from toritsugi.state import new_state

logging.disable(logging.CRITICAL)


def event(identifier, start="2026-10-02T10:00:00+09:00", end="2026-10-02T11:00:00+09:00", **extra):
    start = start if isinstance(start, dict) else {"dateTime": start}
    end = end if isinstance(end, dict) else {"dateTime": end}
    return {"id": identifier, "status": "confirmed", "transparency": "opaque", "start": start, "end": end, **extra}


class FakeCalendar:
    def __init__(self, identifier, events, fail=None):
        self.id = identifier
        self.items = events
        self.fail = fail
        self.writes = []
        self.deletes = []

    def events(self, start, end):
        if self.fail:
            raise self.fail
        return copy.deepcopy(self.items)

    def upsert(self, identifier, body):
        self.writes.append((identifier, body))

    def delete(self, identifier):
        self.deletes.append(identifier)


def make_state(*calendar_ids, language="ja", **settings):
    state = new_state(language=language, timezone_name="Asia/Tokyo")
    state["settings"].update(settings)
    state["google_client"] = {"client_id": "id", "client_secret": "secret"}
    state["accounts"] = [{"calendar_id": cid, "refresh_token": "r-" + cid, "label": "", "color": "#000"}
                         for cid in calendar_ids]
    state["setup_complete"] = True
    return state


class MemoryStore:
    def __init__(self, state):
        self.state = copy.deepcopy(state)
        self.version = 0
        self.puts = 0
        self.before_put = None

    def get(self):
        return copy.deepcopy(self.state), str(self.version)

    def put(self, state, etag):
        from toritsugi.store import Conflict
        if self.before_put:
            hook, self.before_put = self.before_put, None
            hook(self)
        if etag != str(self.version):
            raise Conflict("changed")
        self.state = copy.deepcopy(state)
        self.version += 1
        self.puts += 1
        return str(self.version)
