from __future__ import annotations

import copy
from datetime import datetime, timezone

SYNC_INTERVALS = (5, 10, 15, 30)
SYNC_WINDOWS = (30, 60, 90, 180)
LANGUAGES = ("en", "ja")
ACTIVITY_LIMIT = 30
COLORS = ("#2f5bd3", "#e8553d", "#1f9d6b", "#a855f7", "#d97706", "#0891b2", "#db2777", "#4b5563")

DEFAULT_SETTINGS = {
    "language": "en",
    "timezone": "UTC",
    "sync_every": 5,
    "sync_days": 90,
    "master": None,
    "private_sources": [],
}


def new_state(language="en", timezone_name="UTC"):
    return {
        "version": 1,
        "settings": {**DEFAULT_SETTINGS, "language": language, "timezone": timezone_name},
        "google_client": None,
        "accounts": [],
        "webhooks": [],
        "mirrors": {},
        "cleanup": [],
        "sync": {"last_run": None, "last_result": None, "last_error": None, "busy_until": None, "rerun_at": None},
        "activity": [],
        "release": {"latest": None, "checked_at": None},
        "connect": {"key": None, "grants": [], "codes": []},
        "setup_complete": False,
    }


def normalize(state):
    base = new_state()
    for key, value in base.items():
        state.setdefault(key, copy.deepcopy(value))
    for key, value in DEFAULT_SETTINGS.items():
        state["settings"].setdefault(key, copy.deepcopy(value))
    for key, value in base["sync"].items():
        state["sync"].setdefault(key, value)
    for key, value in base["connect"].items():
        state["connect"].setdefault(key, copy.deepcopy(value))
    return state


def now_iso(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")


def log(state, kind, now=None, **details):
    state["activity"].insert(0, {"at": now_iso(now), "kind": kind, **details})
    del state["activity"][ACTIVITY_LIMIT:]


def account(state, calendar_id):
    return next((a for a in state["accounts"] if a["calendar_id"] == calendar_id), None)


def next_color(state):
    used = {a.get("color") for a in state["accounts"]}
    return next((c for c in COLORS if c not in used), COLORS[len(state["accounts"]) % len(COLORS)])


def public_view(state):
    settings = state["settings"]
    return {
        "settings": settings,
        "google_client": {"client_id": state["google_client"]["client_id"]} if state.get("google_client") else None,
        "accounts": [
            {key: a.get(key) for key in ("calendar_id", "label", "color", "status", "error", "connected_at")}
            | {"blocks": sum(1 for key in state["mirrors"] if key.endswith(',"' + a["calendar_id"] + '"]'))}
            for a in state["accounts"]
        ],
        "webhooks": [
            {key: w.get(key) for key in ("id", "service", "name", "format", "time", "enabled", "last_sent")}
            | {"url": mask_url(w["url"])}
            for w in state["webhooks"]
        ],
        "sync": state["sync"],
        "blocks": len(state["mirrors"]),
        "activity": state["activity"],
        "apps": [{key: g.get(key) for key in ("id", "client_name", "redirect_host", "created_at", "last_used")}
                 for g in state["connect"]["grants"]],
        "setup_complete": state["setup_complete"],
    }


def mask_url(url):
    head, _, tail = url.rpartition("/")
    return head + "/" + (tail[:4] + "…" if len(tail) > 4 else tail)
