from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta

from . import __version__
from .google import ApiError, request_json
from .state import now_iso

LOG = logging.getLogger(__name__)
CURRENT = __version__
LATEST_URL = "https://api.github.com/repos/dokkiitech/TORITSUGI_MASTER/releases/latest"
CHECK_EVERY = timedelta(hours=24)
TAG = re.compile(r"^v?(\d{8})(?:\.(\d+))?$")


def parse(version):
    match = TAG.match(version or "")
    return (int(match[1]), int(match[2] or 1)) if match else None


def newer(latest, current):
    latest, current = parse(latest), parse(current)
    return bool(latest and current and latest > current)


def due(state, now):
    if parse(CURRENT) is None:
        return False
    checked = state["release"].get("checked_at")
    return not checked or datetime.fromisoformat(checked) <= now - CHECK_EVERY


def fetch_latest():
    tag = request_json(LATEST_URL, headers={"Accept": "application/vnd.github+json"}, retries=0).get("tag_name")
    return tag.removeprefix("v") if isinstance(tag, str) and parse(tag) else None


def check(state, now, fetch=None):
    state["release"]["checked_at"] = now_iso(now)
    try:
        latest = (fetch or fetch_latest)()
    except (ApiError, OSError, ValueError) as exc:
        LOG.warning("Could not check for a new release: %s", exc)
        return False
    if latest:
        state["release"]["latest"] = latest
    return True


def view(state):
    latest = state["release"].get("latest")
    return {"current": CURRENT, "latest": latest, "update_available": newer(latest, CURRENT)}
