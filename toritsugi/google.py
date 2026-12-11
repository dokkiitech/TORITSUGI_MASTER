from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://www.googleapis.com/calendar/v3"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPES = "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/calendar.readonly"
USER_AGENT = "Toritsugi Master (https://github.com/dokkiitech/TORITSUGI_MASTER)"


CLIENT_REJECTED = ("invalid_client", "deleted_client", "unauthorized_client", "disabled_client")


class ApiError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.body = message
        self.reason = reason_of(message) or f"HTTP {status}"
        super().__init__(self.reason)


def reason_of(message):
    try:
        body = json.loads(message)
    except ValueError:
        return None
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return error.get("status") or error.get("message")
    return error


def request_json(url, method="GET", data=None, headers=None, form=None, retries=3):
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
    else:
        body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                content = response.read()
                return json.loads(content) if content else {}
        except urllib.error.HTTPError as exc:
            message = exc.read().decode(errors="replace")[:500]
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 ** attempt)
                continue
            raise ApiError(exc.code, message) from exc
    raise AssertionError("unreachable")


def refresh_access_token(client, refresh_token):
    return request_json(TOKEN_URL, "POST", form={
        "client_id": client["client_id"], "client_secret": client["client_secret"],
        "refresh_token": refresh_token, "grant_type": "refresh_token"}, retries=1)["access_token"]


class ClientError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def parse_client(text):
    try:
        data = json.loads(text)
    except ValueError:
        raise ClientError("not_json") from None
    if not isinstance(data, dict):
        raise ClientError("not_json")
    if "installed" in data:
        raise ClientError("desktop_client")
    web = data.get("web", data)
    if not isinstance(web, dict) or not web.get("client_id") or not web.get("client_secret"):
        raise ClientError("missing_fields")
    return {"client_id": web["client_id"], "client_secret": web["client_secret"]}


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def probe_authorization(client, redirect_uri):
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client["client_id"], "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPES})
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.build_opener(_Stay).open(req, timeout=10) as response:
            return response.headers.get("Location", "")
    except urllib.error.HTTPError as exc:
        return exc.headers.get("Location", "")


def auth_error(location):
    raw = (urllib.parse.parse_qs(urllib.parse.urlparse(location).query).get("authError") or [""])[0]
    if not raw:
        return None
    try:
        blob = base64.b64decode(raw.replace("-", "+").replace("_", "/") + "=" * (-len(raw) % 4))
    except ValueError:
        return "unknown"
    if len(blob) > 2 and blob[0] == 0x0A and blob[1] < 0x80:
        return blob[2:2 + blob[1]].decode(errors="replace")
    return "unknown"


def check_client(client, redirect_uri):
    try:
        location = probe_authorization(client, redirect_uri)
        error = auth_error(location) if location.startswith("https://accounts.google.com/") else "unknown"
    except OSError:
        error = "unreachable"
    if error is None:
        id_check, redirect_check = ("ok", None), ("ok", None)
    elif error in CLIENT_REJECTED:
        id_check, redirect_check = ("fail", error), ("unknown", None)
    elif error == "redirect_uri_mismatch":
        id_check, redirect_check = ("ok", None), ("fail", error)
    else:
        id_check, redirect_check = ("unknown", error), ("unknown", error)
    if id_check[0] == "fail":
        secret_check = ("unknown", None)
    else:
        try:
            request_json(TOKEN_URL, "POST", form={**client, "code": "toritsugi-check", "redirect_uri": redirect_uri,
                                                  "grant_type": "authorization_code"}, retries=0)
            secret_check = ("unknown", "accepted")
        except ApiError as exc:
            if exc.reason == "invalid_grant":
                secret_check = ("ok", None)
            elif exc.reason in CLIENT_REJECTED:
                secret_check = ("fail", exc.reason)
            else:
                secret_check = ("unknown", exc.reason)
        except OSError:
            secret_check = ("unknown", "unreachable")
    if secret_check == ("fail", "deleted_client"):
        id_check, secret_check = ("fail", "deleted_client"), ("unknown", None)
    return [{"id": name, "status": status, "code": code}
            for name, (status, code) in (("client", id_check), ("redirect", redirect_check), ("secret", secret_check))]


def connect_error(exc):
    body = getattr(exc, "body", "") or ""
    if "accessNotConfigured" in body or "SERVICE_DISABLED" in body:
        return "calendar_api_disabled"
    if getattr(exc, "reason", None) in CLIENT_REJECTED:
        return "client_rejected"
    return "google_failed"


def authorization(client, redirect_uri):
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client["client_id"], "redirect_uri": redirect_uri, "response_type": "code",
        "scope": SCOPES, "state": state, "access_type": "offline", "prompt": "consent select_account",
        "code_challenge": challenge, "code_challenge_method": "S256"})
    return url, state, verifier


def exchange_code(client, code, verifier, redirect_uri):
    token = request_json(TOKEN_URL, "POST", form={**client, "code": code, "code_verifier": verifier,
                                                  "redirect_uri": redirect_uri, "grant_type": "authorization_code"},
                         retries=1)
    if "refresh_token" not in token:
        raise ValueError("Google returned no refresh token; try connecting again")
    return token


def primary_calendar_id(access_token):
    return request_json(API + "/calendars/primary", headers={"Authorization": "Bearer " + access_token})["id"]


def revoke(refresh_token):
    try:
        request_json(REVOKE_URL, "POST", form={"token": refresh_token}, retries=1)
    except (ApiError, OSError):
        pass


class Calendar:
    def __init__(self, client, account, token=None):
        self.id = account["calendar_id"]
        self.token = token or refresh_access_token(client, account["refresh_token"])

    def call(self, method, path, params=None, data=None):
        url = API + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return request_json(url, method, data, {"Authorization": "Bearer " + self.token})

    def _path(self, suffix=""):
        return "/calendars/" + urllib.parse.quote(self.id, safe="") + "/events" + suffix

    def events(self, start, end):
        params = {"singleEvents": "true", "showDeleted": "false", "maxResults": 2500, "timeMin": start, "timeMax": end}
        result = []
        while True:
            page = self.call("GET", self._path(), params)
            result.extend(page.get("items", []))
            token = page.get("nextPageToken")
            if not token:
                return result
            params["pageToken"] = token

    def upsert(self, event_id, body):
        try:
            self.call("PUT", self._path("/" + event_id), data={"id": event_id, **body})
        except ApiError as exc:
            if exc.status != 404:
                raise
            try:
                self.call("POST", self._path(), data={"id": event_id, **body})
            except ApiError as insert_exc:
                if insert_exc.status != 409:
                    raise
                self.call("PUT", self._path("/" + event_id), data={"id": event_id, **body})

    def delete(self, event_id):
        try:
            self.call("DELETE", self._path("/" + event_id))
        except ApiError as exc:
            if exc.status not in (404, 410):
                raise
