from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from .sync import declined, is_mirror

LOG = logging.getLogger(__name__)


def zone(name):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        return timezone.utc


def agenda_day(now, tz):
    local = now.astimezone(tz)
    return datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), tz)


def day_events(events):
    items = [event for event in events
             if event.get("status") in ("confirmed", "tentative") and event.get("start") and event.get("end")
             and event.get("eventType", "default") != "workingLocation"
             and not is_mirror(event) and not declined(event)]
    return items


def starts(event, tz):
    start = event["start"]
    if "dateTime" in start:
        return datetime.fromisoformat(start["dateTime"]).astimezone(tz)
    return datetime.fromisoformat(start["date"]).replace(tzinfo=tz)


def order(event, tz):
    return ("dateTime" in event["start"], starts(event, tz))


def is_hidden(event):
    return event.get("visibility") in ("private", "confidential")


def identity(event):
    start = event["start"]
    when = (datetime.fromisoformat(start["dateTime"]).astimezone(timezone.utc).isoformat()
            if "dateTime" in start else start.get("date"))
    return (event.get("iCalUID") or event["id"], when)


def item(event, day_start, tz, masked=False):
    day_end = day_start + timedelta(days=1)
    all_day = "dateTime" not in event["start"]
    start = end = None
    if not all_day:
        begin = datetime.fromisoformat(event["start"]["dateTime"]).astimezone(tz)
        finish = datetime.fromisoformat(event["end"]["dateTime"]).astimezone(tz)
        start = None if begin < day_start else begin.strftime("%H:%M")
        end = None if finish > day_end else finish.strftime("%H:%M")
    if masked and is_hidden(event):
        return {"start": start, "end": end, "all_day": all_day, "private": True}
    location = (event.get("location") or "").splitlines()[0] if event.get("location") else ""
    return {
        "start": start, "end": end, "all_day": all_day, "private": False,
        "title": event.get("summary") or "",
        "tentative": event.get("status") == "tentative",
        "unanswered": any(a.get("self") and a.get("responseStatus") == "needsAction" for a in event.get("attendees", [])),
        "free": event.get("transparency") == "transparent" and not all_day,
        "location": location[:39] + "…" if len(location) > 40 else location,
        "meet": bool(event.get("hangoutLink")),
    }


def window(now, tz):
    day_start = agenda_day(now, tz)
    return day_start, day_start.isoformat(), (day_start + timedelta(days=1)).isoformat()


def per_account(calendars, names, now, tz, masked=()):
    day_start, start, end = window(now, tz)
    sections = []
    for cal in calendars:
        name = names.get(cal.id) or cal.id
        try:
            events = sorted(day_events(cal.events(start, end)), key=lambda e: order(e, tz))
        except Exception as exc:
            LOG.exception("Could not list events for %s", cal.id)
            sections.append({"calendar_id": cal.id, "name": name, "events": [], "error": str(exc)[:200]})
            continue
        sections.append({"calendar_id": cal.id, "name": name, "error": None,
                         "events": [item(e, day_start, tz, masked=cal.id in masked) for e in events]})
    return {"date": day_start.date().isoformat(), "sections": sections,
            "total": sum(len(s["events"]) for s in sections)}


def merged(calendars, now, tz):
    day_start, start, end = window(now, tz)
    events, seen, failed = [], set(), 0
    for cal in calendars:
        try:
            items = day_events(cal.events(start, end))
        except Exception:
            LOG.exception("Could not list events for %s", cal.id)
            failed += 1
            continue
        for event in items:
            key = identity(event)
            if is_hidden(event) or key in seen:
                continue
            seen.add(key)
            events.append(event)
    events.sort(key=lambda e: order(e, tz))
    return {"date": day_start.date().isoformat(), "events": [item(e, day_start, tz) for e in events],
            "failed": failed, "total": len(events)}
