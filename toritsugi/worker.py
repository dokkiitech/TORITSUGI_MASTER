from __future__ import annotations

import copy
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone

from . import agenda, notify, release
from .google import ApiError, Calendar, revoke
from .state import log, now_iso
from .store import Conflict, update
from .sync import is_mirror, mirror_id, reconcile, zulu

LOG = logging.getLogger(__name__)


class Unreachable:
    def __init__(self, calendar_id, error):
        self.id, self.error = calendar_id, error

    def events(self, start, end):
        raise RuntimeError(self.error)


def connect_all(state):
    calendars, broken = [], {}
    for account in state["accounts"]:
        try:
            calendars.append(Calendar(state["google_client"], account))
            account.update(status="ok", error=None)
        except (ApiError, OSError) as exc:
            LOG.warning("Could not refresh the token of %s: %s", account["calendar_id"], exc)
            broken[account["calendar_id"]] = str(exc)[:200]
            account.update(status="expired" if getattr(exc, "status", None) in (400, 401) else "error",
                           error=str(exc)[:200])
    return calendars, broken


LEASE = timedelta(seconds=330)


def slot_start(state, now):
    local = now.astimezone(agenda.zone(state["settings"]["timezone"])).replace(second=0, microsecond=0)
    return local - timedelta(minutes=(local.hour * 60 + local.minute) % state["settings"]["sync_every"])


def sync_due(state, now):
    last = state["sync"].get("last_run")
    return not last or datetime.fromisoformat(last) < slot_start(state, now)


def due_webhooks(state, now):
    tz = agenda.zone(state["settings"]["timezone"])
    local = now.astimezone(tz)
    result = []
    for hook in state["webhooks"]:
        if not hook.get("enabled", True):
            continue
        hour, minute = map(int, hook["time"].split(":"))
        target = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if local < target:
            continue
        sent = hook.get("last_sent")
        if sent and datetime.fromisoformat(sent).astimezone(tz) >= target:
            continue
        result.append(hook)
    return result


def names_of(state):
    return {a["calendar_id"]: a.get("label") or a["calendar_id"] for a in state["accounts"]}


def ordered(state, calendars):
    position = {a["calendar_id"]: i for i, a in enumerate(state["accounts"])}
    return sorted(calendars, key=lambda c: position.get(c.id, len(position)))


def day_for(state, calendars, fmt, now, broken=None):
    settings = state["settings"]
    tz = agenda.zone(settings["timezone"])
    everyone = ordered(state, [*calendars, *(Unreachable(cid, error) for cid, error in (broken or {}).items())])
    if fmt == "list":
        return agenda.merged(everyone, now, tz)
    masked = {settings["master"]} if settings.get("master") else set()
    return agenda.per_account(everyone, names_of(state), now, tz, masked)


def send(state, calendars, hook, now, post=notify.post, broken=None):
    day = day_for(state, calendars, hook["format"], now, broken)
    for payload in notify.render(hook["service"], hook["format"], day, state["settings"]["language"]):
        post(hook["url"], payload)


def out_of_time(deadline):
    return deadline is not None and time.monotonic() >= deadline


def clean_up(state, now, deadline=None):
    finished = 0
    for job in list(state["cleanup"]):
        try:
            calendar = Calendar(state["google_client"], job)
        except (ApiError, OSError):
            state["cleanup"].remove(job)
            continue
        while job["blocks"] and not out_of_time(deadline):
            calendar.delete(job["blocks"][0])
            job["blocks"].pop(0)
        if job["blocks"] or out_of_time(deadline):
            continue
        start, end = zulu(now - timedelta(days=1)), zulu(now + timedelta(days=state["settings"]["sync_days"] + 7))
        for event in calendar.events(start, end):
            if is_mirror(event):
                calendar.delete(event["id"])
        revoke(job["refresh_token"])
        state["cleanup"].remove(job)
        finished += 1
    return finished


def tick(state, now=None, deadline=None, force_sync=False, post=notify.post):
    now = now or datetime.now(timezone.utc)
    requested = state["sync"].get("rerun_at")
    force_sync = force_sync or bool(requested)
    report = {"synced": False, "sent": [], "cleaned": 0}
    if release.due(state, now):
        release.check(state, now)
    if state["cleanup"] and state.get("google_client"):
        try:
            report["cleaned"] = clean_up(state, now, deadline)
        except Exception:
            LOG.exception("Cleanup stopped")
    ready = state["setup_complete"] and state.get("google_client") and len(state["accounts"]) >= 2
    hooks = due_webhooks(state, now) if state.get("google_client") and state["accounts"] else []
    if not ((ready and (force_sync or sync_due(state, now))) or hooks):
        return report
    calendars, broken = connect_all(state)
    if ready and (force_sync or sync_due(state, now)):
        state["sync"]["last_run"] = now_iso(now)
        state["sync"]["rerun_at"] = None
        report["consumed"] = requested
        try:
            if len(calendars) < 2:
                raise ValueError("Fewer than two calendars are reachable")
            result = reconcile(calendars, state, now=now, deadline=deadline, frozen=set(broken))
            state["sync"].update(last_result=result, last_error=None)
            if result["written"] or result["deleted"]:
                log(state, "sync", now, written=result["written"], deleted=result["deleted"],
                    calendars=len(calendars))
            report["synced"] = True
        except Exception as exc:
            LOG.exception("Sync failed")
            if state["sync"].get("last_error") != str(exc)[:300]:
                log(state, "sync_failed", now, error=str(exc)[:300])
            state["sync"]["last_error"] = str(exc)[:300]
        for calendar_id, error in broken.items():
            log(state, "account_error", now, calendar_id=calendar_id, error=error)
    for hook in hooks:
        try:
            send(state, calendars, hook, now, post, broken)
            hook["last_sent"] = now_iso(now)
            log(state, "sent", now, webhook=hook["name"], service=hook["service"])
            report["sent"].append(hook["id"])
        except Exception as exc:
            LOG.exception("Could not send %s", hook["name"])
            hook["last_sent"] = now_iso(now)
            log(state, "send_failed", now, webhook=hook["name"], error=str(exc)[:200])
    return report


def has_work(state, now, force_sync=False):
    if (state["cleanup"] and state.get("google_client")) or release.due(state, now):
        return True
    ready = state["setup_complete"] and state.get("google_client") and len(state["accounts"]) >= 2
    if ready and (force_sync or state["sync"].get("rerun_at") or sync_due(state, now)):
        return True
    return bool(state.get("google_client") and state["accounts"] and due_webhooks(state, now))


def outcome(state, synced, finished=(), consumed=None):
    return {
        "finished": list(finished),
        "consumed": consumed,
        "sync": {k: copy.deepcopy(v) for k, v in state["sync"].items() if k != "rerun_at"},
        "accounts": {a["calendar_id"]: (a.get("status"), a.get("error")) for a in state["accounts"]},
        "sent": {h["id"]: h.get("last_sent") for h in state["webhooks"]},
        "activity": copy.deepcopy(state["activity"]),
        "mirrors": copy.deepcopy(state["mirrors"]) if synced else None,
        "release": copy.deepcopy(state["release"]),
    }


def apply_outcome(state, done):
    state["sync"].update(done["sync"])
    state["release"].update(done["release"])
    if done.get("consumed") and state["sync"].get("rerun_at") == done["consumed"]:
        state["sync"]["rerun_at"] = None
    for account in state["accounts"]:
        if account["calendar_id"] in done["accounts"]:
            account["status"], account["error"] = done["accounts"][account["calendar_id"]]
    for hook in state["webhooks"]:
        if done["sent"].get(hook["id"]):
            hook["last_sent"] = done["sent"][hook["id"]]
    known = {json.dumps(a, sort_keys=True) for a in state["activity"]}
    fresh = [a for a in done["activity"] if json.dumps(a, sort_keys=True) not in known]
    state["activity"] = sorted(fresh + state["activity"], key=lambda a: a["at"], reverse=True)[:30]
    state["cleanup"] = [job for job in state["cleanup"] if job["calendar_id"] not in done.get("finished", [])]
    if done.get("mirrors") is not None:
        live = {a["calendar_id"] for a in state["accounts"]}
        leaving = {job["calendar_id"]: job for job in state["cleanup"]}
        kept = {}
        for key, value in done["mirrors"].items():
            source_id, event_id, target_id = json.loads(key)
            if target_id in live:
                kept[key] = value
            elif target_id in leaving:
                block = mirror_id(source_id, event_id, target_id)
                if block not in leaving[target_id]["blocks"]:
                    leaving[target_id]["blocks"].append(block)
        state["mirrors"] = kept


def run(store, now=None, deadline=None, force_sync=False, post=notify.post):
    report = run_once(store, now, deadline, force_sync, post)
    if report["saved"] and (deadline is None or time.monotonic() < deadline - 120):
        state, _ = store.get()
        if state["sync"].get("rerun_at"):
            report = {**run_once(store, now, deadline, False, post), "again": True}
    return report


def run_once(store, now=None, deadline=None, force_sync=False, post=notify.post):
    now = now or datetime.now(timezone.utc)
    idle = {"synced": False, "sent": [], "cleaned": 0, "saved": False}
    for _ in range(3):
        state, etag = store.get()
        if not has_work(state, now, force_sync):
            return idle
        busy = state["sync"].get("busy_until")
        if busy and datetime.fromisoformat(busy) > now:
            return {**idle, "busy": True}
        state["sync"]["busy_until"] = now_iso(now + LEASE)
        try:
            etag = store.put(state, etag)
            break
        except Conflict:
            continue
    else:
        return {**idle, "busy": True}
    leaving = {job["calendar_id"] for job in state["cleanup"]}
    report = tick(state, now, deadline, force_sync, post)
    state["sync"]["busy_until"] = None
    try:
        store.put(state, etag)
        return {**report, "saved": True}
    except Conflict:
        LOG.warning("state.json changed during the run; saving only this run's outcome")
        done = outcome(state, report["synced"], leaving - {job["calendar_id"] for job in state["cleanup"]}, report.get("consumed"))
        update(store, lambda fresh: apply_outcome(fresh, done))
        return {**report, "saved": "outcome"}


def handler(event, context):
    from .store import S3Store
    logging.getLogger().setLevel(logging.INFO)
    store = S3Store(os.environ["STATE_BUCKET"], os.environ.get("STATE_KEY", "state.json"))
    remaining = context.get_remaining_time_in_millis() / 1000 - 30 if context else None
    deadline = time.monotonic() + remaining if remaining else None
    force = isinstance(event, dict) and event.get("action") == "sync"
    result = run(store, deadline=deadline, force_sync=force)
    LOG.info("Tick: %s", result)
    return result
