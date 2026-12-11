from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from .google import USER_AGENT

DISCORD_HOSTS = {"discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com"}
COLOR = 0x2F5BD3
FIELD_LIMIT = 1000
DESCRIPTION_LIMIT = 4000
SLACK_TEXT_LIMIT = 2900

TEXT = {
    "en": {
        "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "title": "📅 {weekday}, {month}/{day}", "more": "and {n} more", "total": "{n} events",
        "none": "No events", "all_day": "All day", "private": "Busy (private)", "untitled": "(No title)",
        "tentative": "tentative", "unanswered": "not answered", "free": "free",
        "error": "⚠️ Could not read this calendar: ", "failed": "⚠️ {n} calendars could not be read",
        "continued": " (continued)", "meet": "Google Meet",
    },
    "ja": {
        "weekdays": ["月", "火", "水", "木", "金", "土", "日"],
        "title": "📅 {month}/{day}（{weekday}）の予定", "more": "…ほか {n} 件", "total": "合計 {n} 件",
        "none": "予定なし", "all_day": "終日", "private": "予定あり（非公開）", "untitled": "(タイトルなし)",
        "tentative": "仮", "unanswered": "未回答", "free": "予定なし",
        "error": "⚠️ 予定を取得できませんでした: ", "failed": "⚠️ {n} 件のカレンダーを取得できませんでした",
        "continued": "（続き）", "meet": "Google Meet",
    },
}

DISCORD_MARKDOWN = re.compile(r"([\\*_~`|\[\]()<>#])")


def text_for(language):
    return TEXT.get(language, TEXT["en"])


def service_of(url):
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme != "https":
        return None
    if parts.hostname in DISCORD_HOSTS and parts.path.startswith("/api/webhooks/"):
        return "discord"
    if parts.hostname == "hooks.slack.com" and parts.path.startswith(("/services/", "/triggers/")):
        return "slack"
    return None


def title(day_iso, t):
    d = date.fromisoformat(day_iso)
    return t["title"].format(weekday=t["weekdays"][d.weekday()], month=d.month, day=d.day)


def escape(value, service):
    if service == "slack":
        return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return DISCORD_MARKDOWN.sub(r"\\\1", value)


def when(entry, t):
    if entry["all_day"]:
        return t["all_day"]
    return f"{entry['start'] or ''}–{entry['end'] or ''}"


def line(entry, t, service, details=True):
    head = f"`{when(entry, t)}` "
    if entry["private"]:
        return head + t["private"]
    text = head + (escape(entry["title"], service) or t["untitled"])
    if not details:
        return text
    notes = [t[key] for key in ("tentative", "unanswered", "free") if entry.get(key)]
    if notes:
        text += " (" + ", ".join(notes) + ")" if t is TEXT["en"] else "（" + "・".join(notes) + "）"
    if entry.get("location"):
        text += "\n　📍 " + escape(entry["location"], service)
    elif entry.get("meet"):
        text += "\n　🎥 " + t["meet"]
    return text


def fit(lines, limit, t, empty):
    value = ""
    for index, entry in enumerate(lines):
        rest = "\n" + t["more"].format(n=len(lines) - index)
        if len(value) + len(entry) + 1 + len(rest) > limit:
            return value + rest
        value += ("\n" if value else "") + entry
    return value or empty


def sections(day, t, service, limit):
    out = []
    for section in day["sections"]:
        if section["error"]:
            out.append((section["name"], t["error"] + section["error"]))
            continue
        lines = [line(e, t, service) for e in section["events"]]
        count = len(section["events"])
        out.append((f"{section['name']} ({count})" if count else section["name"], fit(lines, limit, t, t["none"])))
    return out


def discord_detailed(day, language):
    t = text_for(language)
    head, footer = title(day["date"], t), {"text": t["total"].format(n=day["total"])}
    embeds = [{"title": head, "color": COLOR, "fields": [], "footer": footer}]
    for name, value in sections(day, t, "discord", FIELD_LIMIT):
        current = embeds[-1]["fields"]
        size = sum(len(f["name"]) + len(f["value"]) for f in current)
        if current and (len(current) == 25 or len(head) + size + len(name) + len(value) > 5800):
            embeds.append({"title": head + t["continued"], "color": COLOR, "fields": [], "footer": footer})
        embeds[-1]["fields"].append({"name": name, "value": value})
    return [{"embeds": [embed]} for embed in embeds]


def list_lines(day, t, service):
    lines = [line(e, t, service, details=False) for e in day["events"]]
    if day["failed"]:
        lines.append(t["failed"].format(n=day["failed"]))
    return lines


def discord_list(day, language):
    t = text_for(language)
    return [{"embeds": [{"title": title(day["date"], t), "color": COLOR,
                         "description": fit(list_lines(day, t, "discord"), DESCRIPTION_LIMIT, t, t["none"]),
                         "footer": {"text": t["total"].format(n=day["total"])}}]}]


def slack_detailed(day, language):
    t = text_for(language)
    head = title(day["date"], t)
    blocks = [{"type": "header", "text": {"type": "plain_text", "text": head}}]
    for name, value in sections(day, t, "slack", SLACK_TEXT_LIMIT):
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"*{escape(name, 'slack')}*\n{value}"}})
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": t["total"].format(n=day["total"])}]})
    return [{"text": head, "blocks": blocks[:50]}]


def slack_list(day, language):
    t = text_for(language)
    head = title(day["date"], t)
    body = fit(list_lines(day, t, "slack"), SLACK_TEXT_LIMIT, t, t["none"])
    return [{"text": head, "blocks": [
        {"type": "header", "text": {"type": "plain_text", "text": head}},
        {"type": "section", "text": {"type": "mrkdwn", "text": body}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text": t["total"].format(n=day["total"])}]}]}]


RENDER = {
    ("discord", "detailed"): discord_detailed, ("discord", "list"): discord_list,
    ("slack", "detailed"): slack_detailed, ("slack", "list"): slack_list,
}


def render(service, fmt, day, language):
    return RENDER[(service, fmt)](day, language)


def post(url, payload, sleep=time.sleep):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=15):
                return
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 2:
                raise
            sleep(float(exc.headers.get("Retry-After", "2")))
