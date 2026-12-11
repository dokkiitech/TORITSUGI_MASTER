from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timedelta, timezone

MARKER = "toritsugi_origin"

TEXT = {
    "en": {"busy": "Busy", "slot": "Busy (open to meetings)", "untitled": "(No title)", "from": "From calendar: "},
    "ja": {"busy": "予定あり", "slot": "予定あり（MTG可能）", "untitled": "(タイトルなし)", "from": "元のカレンダー: "},
}


def mirror_id(source_id, event_id, target_id):
    raw = json.dumps([source_id, event_id, target_id], separators=(",", ":")).encode()
    return "b" + hashlib.sha256(raw).hexdigest()


def is_mirror(event):
    return bool(event.get("extendedProperties", {}).get("private", {}).get(MARKER))


def declined(event):
    return any(a.get("self") and a.get("responseStatus") == "declined" for a in event.get("attendees", []))


def is_free_slot(event):
    return (event.get("transparency") == "transparent" and "dateTime" in event.get("start", {})
            and event.get("eventType", "default") == "default")


def source_events(events):
    return {event["id"]: event for event in events
            if event.get("status") in ("confirmed", "tentative")
            and (event.get("transparency", "opaque") == "opaque" or is_free_slot(event))
            and event.get("start") and event.get("end")
            and not is_mirror(event) and not declined(event)}


def mirror_body(source_id, event, detailed=False, private=False, language="en", source_name=None):
    text = TEXT.get(language, TEXT["en"])
    body = {"summary": text["busy"], "start": event["start"], "end": event["end"],
            "transparency": "opaque", "visibility": "private",
            "reminders": {"useDefault": False, "overrides": []},
            "extendedProperties": {"private": {MARKER: source_id + ":" + event["id"]}}}
    if event.get("transparency") == "transparent":
        body.update(summary=text["slot"], transparency="transparent")
    if detailed:
        body["summary"] = event.get("summary") or text["untitled"]
        body["visibility"] = "private" if private else "default"
        notes = [event.get("description", ""), "Google Meet: " + event["hangoutLink"] if event.get("hangoutLink") else "",
                 text["from"] + (source_name or source_id)]
        body["description"] = "\n\n".join(note for note in notes if note)
        if event.get("location"):
            body["location"] = event["location"]
    return body


def event_end(event):
    end = event["end"]
    if "dateTime" in end:
        return datetime.fromisoformat(end["dateTime"]).astimezone(timezone.utc)
    return datetime.fromisoformat(end["date"]).replace(tzinfo=timezone.utc) - timedelta(hours=14)


def zulu(moment):
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def reconcile(calendars, state, now=None, deadline=None, frozen=()):
    if len(calendars) < 2:
        raise ValueError("At least two accounts must be connected")
    settings = state["settings"]
    now = now or datetime.now(timezone.utc)
    window_start = now - timedelta(days=1)
    start, end = zulu(window_start), zulu(now + timedelta(days=settings.get("sync_days", 90)))
    originals = {cal.id: source_events(cal.events(start, end)) for cal in calendars}
    by_id = {cal.id: cal for cal in calendars}
    names = {a["calendar_id"]: a.get("label") or a["calendar_id"] for a in state.get("accounts", [])}
    private_sources = set(settings.get("private_sources") or [])
    master = settings.get("master")
    language = settings.get("language", "en")
    previous = state.get("mirrors", {})
    desired, pending, written, deleted = {}, 0, 0, 0
    for key, value in previous.items():
        source_id, _, target_id = json.loads(key)
        if source_id in frozen or target_id in frozen:
            desired[key] = value
    for source in calendars:
        for event in originals[source.id].values():
            end_at = event_end(event).isoformat()
            for target in calendars:
                if source.id == target.id:
                    continue
                if event.get("transparency") == "transparent" and master not in (source.id, target.id):
                    continue
                uid = event.get("iCalUID")
                if uid and any(other.get("iCalUID") == uid for other in originals[target.id].values()):
                    continue
                body = mirror_body(source.id, event, detailed=target.id == master,
                                   private=source.id in private_sources, language=language,
                                   source_name=names.get(source.id))
                digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
                key = json.dumps([source.id, event["id"], target.id], separators=(",", ":"))
                if previous.get(key, [None])[0] != digest:
                    if deadline is not None and time.monotonic() >= deadline:
                        pending += 1
                        if key in previous:
                            desired[key] = previous[key]
                        continue
                    target.upsert(mirror_id(source.id, event["id"], target.id), body)
                    written += 1
                desired[key] = [digest, end_at]
    for key in previous.keys() - desired.keys():
        value = previous[key]
        if isinstance(value, list) and datetime.fromisoformat(value[1]) <= window_start:
            continue
        if deadline is not None and time.monotonic() >= deadline:
            pending += 1
            desired[key] = value
            continue
        source_id, event_id, target_id = json.loads(key)
        if target_id in by_id:
            by_id[target_id].delete(mirror_id(source_id, event_id, target_id))
            deleted += 1
    state["mirrors"] = desired
    return {"source_events": sum(map(len, originals.values())), "mirrors": len(desired),
            "written": written, "deleted": deleted, "pending": pending}
