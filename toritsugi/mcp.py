from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone

from . import __version__, agenda, sync

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
INSTRUCTIONS = ("Toritsugi Master keeps busy blocks in sync across the owner's Google calendars. "
                "Use these tools to read the owner's calendars across all connected Google accounts: "
                "list_events for what is on, find_free_time for open slots, get_sync_status to check the sync. "
                "Every time is returned in the owner's time zone with its UTC offset.")
MAX_DAYS = 31
MAX_EVENTS = 500
STATUSES = ("ok", "expired", "error", None)


class Context:
    def __init__(self, state, now=None, open_calendar=None):
        self.state, self.now, self.open_calendar = state, now or datetime.now(timezone.utc), open_calendar
        self.tz = agenda.zone(state["settings"]["timezone"])

    def local(self, value):
        if not value:
            return None
        moment = datetime.fromisoformat(value) if isinstance(value, str) else value
        return moment.astimezone(self.tz).isoformat()

    def names(self):
        return {a["calendar_id"]: a.get("label") or a["calendar_id"] for a in self.state["accounts"]}

    def read(self, start, end, wanted=None):
        accounts = [a for a in self.state["accounts"] if not wanted or a["calendar_id"] in wanted]

        def fetch(account):
            try:
                calendar = self.open_calendar(self.state["google_client"], account)
                return account["calendar_id"], calendar.events(start.isoformat(), end.isoformat()), None
            except Exception as exc:
                return account["calendar_id"], [], str(exc)[:200]
        if not accounts:
            return []
        with ThreadPoolExecutor(max_workers=min(8, len(accounts))) as pool:
            return list(pool.map(fetch, accounts))


class Tool:
    def __init__(self, name, title, description, schema, run):
        self.name, self.title, self.description, self.schema, self.run = name, title, description, schema, run

    def listing(self):
        return {"name": self.name, "title": self.title, "description": self.description, "inputSchema": self.schema,
                "annotations": {"readOnlyHint": True, "openWorldHint": False}}


def parse_moment(value, tz, end=False):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected a date (YYYY-MM-DD) or a date and time, got {value!r}")
    try:
        if len(value.strip()) == 10:
            day = datetime.combine(date.fromisoformat(value.strip()), time.min, tz)
            return day + timedelta(days=1) if end else day
        moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"Expected a date (YYYY-MM-DD) or a date and time, got {value!r}") from None
    return moment if moment.tzinfo else moment.replace(tzinfo=tz)


def span(ctx, arguments, default_days):
    today = datetime.combine(ctx.now.astimezone(ctx.tz).date(), time.min, ctx.tz)
    start = parse_moment(arguments["start"], ctx.tz) if arguments.get("start") else today
    end = parse_moment(arguments["end"], ctx.tz, end=True) if arguments.get("end") else start + timedelta(days=default_days)
    if end <= start:
        raise ValueError("end must be after start")
    if end - start > timedelta(days=MAX_DAYS):
        raise ValueError(f"Ask for at most {MAX_DAYS} days at a time")
    return start, end


def choose(ctx, wanted):
    if not wanted:
        return None
    if not isinstance(wanted, list) or not all(isinstance(w, str) for w in wanted):
        raise ValueError("calendars must be a list of calendar IDs or labels")
    found = set()
    for name in wanted:
        match = [a["calendar_id"] for a in ctx.state["accounts"]
                 if name.casefold() in (a["calendar_id"].casefold(), (a.get("label") or "").casefold())]
        if not match:
            known = ", ".join(ctx.names().values())
            raise ValueError(f"No connected calendar is called {name!r}. Connected calendars: {known}")
        found.update(match)
    return found


def bounds(event, tz):
    start, end = event["start"], event["end"]
    if "dateTime" in start:
        return datetime.fromisoformat(start["dateTime"]), datetime.fromisoformat(end["dateTime"]), False
    return (datetime.combine(date.fromisoformat(start["date"]), time.min, tz),
            datetime.combine(date.fromisoformat(end["date"]), time.min, tz), True)


def describe_event(ctx, calendar_id, event, masked):
    begin, finish, all_day = bounds(event, ctx.tz)
    entry = {
        "calendar_id": calendar_id,
        "calendar": ctx.names().get(calendar_id, calendar_id),
        "start": event["start"]["date"] if all_day else ctx.local(begin),
        "end": event["end"]["date"] if all_day else ctx.local(finish),
        "all_day": all_day,
        "busy": event.get("transparency", "opaque") == "opaque",
    }
    if masked:
        return {**entry, "private": True}
    me = next((a for a in event.get("attendees", []) if a.get("self")), None)
    description = (event.get("description") or "").strip()
    return {**entry, "private": False,
            "title": event.get("summary") or "",
            "location": event.get("location") or None,
            "description": description[:500] + "…" if len(description) > 500 else description or None,
            "tentative": event.get("status") == "tentative",
            "my_response": me.get("responseStatus") if me else None,
            "meet": event.get("hangoutLink") or None,
            "also_on": []}


def list_events(ctx, arguments):
    start, end = span(ctx, arguments, 1)
    wanted = choose(ctx, arguments.get("calendars"))
    query = (arguments.get("query") or "").casefold()
    private = set(ctx.state["settings"].get("private_sources") or [])
    events, seen, errors = [], {}, []
    for calendar_id, items, failure in ctx.read(start, end, wanted):
        if failure:
            errors.append({"calendar_id": calendar_id, "calendar": ctx.names().get(calendar_id), "error": failure})
            continue
        for event in agenda.day_events(items):
            begin, finish, _ = bounds(event, ctx.tz)
            if finish <= start or begin >= end:
                continue
            masked = calendar_id in private and agenda.is_hidden(event)
            if query and (masked or query not in " ".join(
                    [event.get("summary") or "", event.get("location") or "", event.get("description") or ""]).casefold()):
                continue
            key = agenda.identity(event)
            if key in seen:
                if "also_on" in seen[key]:
                    seen[key]["also_on"].append(ctx.names().get(calendar_id, calendar_id))
                continue
            entry = describe_event(ctx, calendar_id, event, masked)
            seen[key] = entry
            events.append((begin, entry))
    events.sort(key=lambda pair: (not pair[1]["all_day"], pair[0]))
    return {"timezone": ctx.state["settings"]["timezone"], "start": ctx.local(start), "end": ctx.local(end),
            "events": [e for _, e in events[:MAX_EVENTS]], "truncated": len(events) > MAX_EVENTS, "errors": errors}


def clock(value, name):
    if value is None:
        return None
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        raise ValueError(f"{name} must look like 09:00")
    try:
        return time.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{name} must look like 09:00") from None


def find_free_time(ctx, arguments):
    start, end = span(ctx, arguments, 7)
    start = max(start, ctx.now.astimezone(ctx.tz).replace(second=0, microsecond=0))
    minimum = arguments.get("min_minutes", 30)
    if not isinstance(minimum, int) or isinstance(minimum, bool) or not 5 <= minimum <= 1440:
        raise ValueError("min_minutes must be a whole number from 5 to 1440")
    day_start, day_end = clock(arguments.get("day_start"), "day_start"), clock(arguments.get("day_end"), "day_end")
    if day_start and day_end and day_end <= day_start:
        raise ValueError("day_end must be after day_start")
    weekdays = bool(arguments.get("weekdays_only"))
    busy, errors = [], []
    for calendar_id, items, failure in ctx.read(start, end):
        if failure:
            errors.append({"calendar_id": calendar_id, "calendar": ctx.names().get(calendar_id), "error": failure})
            continue
        for event in items:
            if (event.get("status") not in ("confirmed", "tentative") or not event.get("start") or not event.get("end")
                    or event.get("transparency", "opaque") != "opaque" or sync.declined(event)
                    or event.get("eventType", "default") == "workingLocation"):
                continue
            begin, finish, _ = bounds(event, ctx.tz)
            busy.append((begin, finish))
    busy.sort()
    slots, cursor_day = [], start.astimezone(ctx.tz).date()
    while cursor_day <= end.astimezone(ctx.tz).date():
        day = datetime.combine(cursor_day, time.min, ctx.tz)
        cursor_day += timedelta(days=1)
        if weekdays and day.weekday() >= 5:
            continue
        low = max(start, datetime.combine(day.date(), day_start, ctx.tz) if day_start else day)
        high = min(end, datetime.combine(day.date(), day_end, ctx.tz) if day_end else day + timedelta(days=1))
        cursor = low
        for begin, finish in busy:
            if finish <= cursor or begin >= high:
                continue
            if begin > cursor:
                slots.append((cursor, begin))
            cursor = max(cursor, finish)
        if cursor < high:
            slots.append((cursor, high))
    merged = []
    for begin, finish in slots:
        if merged and merged[-1][1] == begin:
            merged[-1] = (merged[-1][0], finish)
        else:
            merged.append((begin, finish))
    found = [{"start": ctx.local(b), "end": ctx.local(f), "minutes": int((f - b).total_seconds() // 60)}
             for b, f in merged if f - b >= timedelta(minutes=minimum)]
    return {"timezone": ctx.state["settings"]["timezone"], "start": ctx.local(start), "end": ctx.local(end),
            "slots": found[:200], "truncated": len(found) > 200, "errors": errors,
            "note": "Some calendars could not be read, so these slots may not be free on them." if errors else None}


def sync_status(ctx, arguments):
    state = ctx.state
    settings = state["settings"]
    blocks = {}
    for key in state["mirrors"]:
        target = json.loads(key)[2]
        blocks[target] = blocks.get(target, 0) + 1
    result = state["sync"].get("last_result") or {}
    return {
        "accounts": [{"calendar_id": a["calendar_id"], "label": a.get("label") or None, "status": a.get("status"),
                      "error": a.get("error"), "blocks": blocks.get(a["calendar_id"], 0),
                      "master": a["calendar_id"] == settings.get("master"),
                      "private_source": a["calendar_id"] in (settings.get("private_sources") or [])}
                     for a in state["accounts"]],
        "sync_every_minutes": settings["sync_every"],
        "sync_days": settings.get("sync_days"),
        "last_sync": ctx.local(state["sync"].get("last_run")),
        "last_error": state["sync"].get("last_error"),
        "last_result": {k: result.get(k) for k in ("source_events", "mirrors", "written", "deleted", "pending")} if result else None,
        "timezone": settings["timezone"],
    }


WHEN = {
    "start": {"type": "string", "description": "First day (YYYY-MM-DD) or a date and time. Defaults to today. "
                                               "Without a UTC offset it is read in the owner's time zone."},
    "end": {"type": "string", "description": "Last day, included (YYYY-MM-DD), or a date and time, excluded."},
}

TOOLS = [
    Tool("list_events", "List events",
         "Lists the owner's events across every connected Google calendar, in time order, for up to 31 days "
         "(default: the start day only). Each event appears once, with the calendar it comes from; the same "
         "invitation on another account is listed in also_on. Busy blocks that Toritsugi Master copied between "
         "calendars are left out, so every event shown is an original. Private events from calendars the owner "
         "marked as private sources show only their time (private: true). Times are in the owner's time zone; "
         "all-day events give dates, and their end date is excluded. Calendars that could not be read are in errors.",
         {"type": "object", "properties": {
             **WHEN,
             "calendars": {"type": "array", "items": {"type": "string"},
                           "description": "Only these calendars, by calendar ID or label. Default: all."},
             "query": {"type": "string", "description": "Only events whose title, location or description contains this text."},
         }, "additionalProperties": False}, list_events),
    Tool("find_free_time", "Find free time",
         "Finds times when the owner is free on every connected calendar at once, for up to 31 days "
         "(default: from now for 7 days). Events marked as free, declined invitations and working locations do "
         "not count as busy. Times are in the owner's time zone. If a calendar could not be read it is listed "
         "in errors and the slots may not be free there.",
         {"type": "object", "properties": {
             **WHEN,
             "min_minutes": {"type": "integer", "minimum": 5, "maximum": 1440,
                             "description": "Shortest slot to return, in minutes. Default 30."},
             "day_start": {"type": "string", "description": "Only look after this time each day, like 09:00."},
             "day_end": {"type": "string", "description": "Only look before this time each day, like 18:00."},
             "weekdays_only": {"type": "boolean", "description": "Skip Saturdays and Sundays."},
         }, "additionalProperties": False}, find_free_time),
    Tool("get_sync_status", "Sync status",
         "Shows whether Toritsugi Master's sync is working. Every run syncs all calendars together, so last_sync "
         "and last_result apply to all of them; last_result counts the original events read (source_events), the "
         "busy blocks kept (mirrors), and the blocks written, deleted and left for the next run (pending). For each "
         "calendar: status is ok, expired (the Google sign-in expired; reconnect it in the web UI), error (Google "
         "could not be reached; error says why) or null (not checked yet); blocks is how many busy blocks it holds; "
         "master and private_source show the owner's settings. last_sync is in the owner's time zone.",
         {"type": "object", "properties": {}, "additionalProperties": False}, sync_status),
]


def result(ident, value):
    return {"jsonrpc": "2.0", "id": ident, "result": value}


def error(ident, code, message):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def handle(message, ctx, tools=TOOLS):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid request")
    method, ident, params = message["method"], message.get("id"), message.get("params") or {}
    if "id" not in message:
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        return result(ident, {
            "protocolVersion": asked if asked in VERSIONS else VERSIONS[1],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "toritsugi-master", "title": "Toritsugi Master", "version": __version__},
            "instructions": INSTRUCTIONS,
        })
    if method == "ping":
        return result(ident, {})
    if method == "tools/list":
        return result(ident, {"tools": [t.listing() for t in tools]})
    if method == "tools/call":
        tool = next((t for t in tools if t.name == params.get("name")), None)
        if tool is None:
            return error(ident, -32602, f"Unknown tool: {params.get('name')}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return error(ident, -32602, "arguments must be an object")
        try:
            value = tool.run(ctx, arguments)
        except ValueError as exc:
            return result(ident, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
        return result(ident, {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}],
                              "structuredContent": value, "isError": False})
    return error(ident, -32601, f"Method not found: {method}")
