from __future__ import annotations

from pathlib import Path

LIMIT = 20000
TEMPLATES = {
    "invite": ("invite.html", "You're invited to Toritsugi Master", ("{username}", "{####}")),
    "reset-code": ("reset-code.html", "Your Toritsugi Master code", ("{####}",)),
}


def folder():
    here = Path(__file__).resolve().parent
    for candidate in (here.parent / "emails", here / "emails"):
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("emails/ not found next to the toritsugi package")


def render(name, base_url):
    filename, subject, required = TEMPLATES[name]
    url = base_url.rstrip("/") + "/"
    body = (folder() / filename).read_text(encoding="utf-8").replace("{{url}}", url)
    missing = [p for p in required if p not in body]
    if missing:
        raise ValueError(f"{filename} is missing {', '.join(missing)}")
    if len(body) > LIMIT:
        raise ValueError(f"{filename} is {len(body)} characters; Cognito allows {LIMIT}")
    return subject, body
