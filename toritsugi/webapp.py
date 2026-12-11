from __future__ import annotations

import base64
import json
import logging
import mimetypes
import os
import re
import secrets
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import agenda, connect, google, mcp, notify, release, worker
from .connect import OAuthError
from .stack import Stack, StackError
from .auth import AuthError
from .state import LANGUAGES, SYNC_INTERVALS, SYNC_WINDOWS, account, log, next_color, now_iso, public_view
from .store import update
from .sync import mirror_id

mimetypes.add_type("application/manifest+json", ".webmanifest")

LOG = logging.getLogger(__name__)
SESSION, REFRESH, CHALLENGE, OAUTH = "tm_session", "tm_refresh", "tm_challenge", "tm_oauth"
REFRESH_SECONDS = 30 * 24 * 3600
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; "
       "form-action 'self'; object-src 'none'")
SECURITY = {"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()", "Strict-Transport-Security": "max-age=31536000"}
TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
OPEN = ("/oauth/token", "/oauth/register", "/oauth/revoke", "/mcp")
SHARED = OPEN + ("/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource",
                 "/.well-known/oauth-protected-resource/mcp")
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "WWW-Authenticate, Mcp-Session-Id"}
PREFLIGHT = {**CORS, "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
             "Access-Control-Allow-Headers": "Authorization, Content-Type, Mcp-Protocol-Version, Mcp-Session-Id",
             "Access-Control-Max-Age": "86400"}


class Request:
    def __init__(self, method, path, query=None, headers=None, cookies=None, body=b""):
        self.method, self.path = method.upper(), path
        self.query = query or {}
        self.headers = {k.lower(): v for k, v in (headers or {}).items()}
        self.cookies, self.body = cookies or {}, body or b""

    def form(self):
        if "json" in self.headers.get("content-type", ""):
            return {k: v for k, v in self.json().items() if isinstance(v, str)}
        text = self.body.decode("utf-8", "replace")
        return {k: v[-1] for k, v in urllib.parse.parse_qs(text).items()}

    def json(self):
        try:
            data = json.loads(self.body or b"{}")
        except ValueError:
            raise HttpError(400, "invalid_json") from None
        if not isinstance(data, dict):
            raise HttpError(400, "invalid_json")
        return data

    @property
    def base_url(self):
        configured = os.environ.get("BASE_URL")
        if configured:
            return configured.rstrip("/")
        scheme = self.headers.get("x-forwarded-proto", "https")
        return f"{scheme}://{self.headers.get('host', 'localhost')}"


class Response:
    def __init__(self, status=200, body=b"", content_type="application/json", headers=None, cookies=None):
        self.status, self.content_type = status, content_type
        self.body = body if isinstance(body, bytes) else body.encode()
        self.headers, self.cookies = dict(headers or {}), list(cookies or [])

    @classmethod
    def json(cls, data, status=200, cookies=None):
        return cls(status, json.dumps(data, ensure_ascii=False), cookies=cookies, headers={"Cache-Control": "no-store"})

    @classmethod
    def redirect(cls, location, cookies=None):
        return cls(303, b"", "text/plain", {"Location": location, "Cache-Control": "no-store"}, cookies)


class HttpError(Exception):
    def __init__(self, status, code, message=""):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message or code


def oauth_error(exc):
    return Response.json({"error": exc.code, "error_description": exc.description}, exc.status)


def cookie(name, value, max_age, path="/", same_site="Strict"):
    return f"{name}={value}; Path={path}; Max-Age={max_age}; HttpOnly; Secure; SameSite={same_site}"


def session_cookies(tokens):
    jar = [cookie(SESSION, tokens["access"], tokens["expires_in"])]
    if tokens.get("refresh"):
        jar.append(cookie(REFRESH, tokens["refresh"], REFRESH_SECONDS))
    return jar + [cookie(CHALLENGE, "", 0, "/api/auth")]


def cleared():
    return [cookie(SESSION, "", 0), cookie(REFRESH, "", 0), cookie(CHALLENGE, "", 0, "/api/auth")]


def field(data, name, kind=str, required=True):
    value = data.get(name)
    if value is None and not required:
        return None
    if not isinstance(value, kind) or (kind is str and not value.strip()):
        raise HttpError(400, "invalid_" + name)
    return value


class App:
    def __init__(self, store, auth, static_dir=None, dev=False, invoke_worker=None, stack=None):
        self.store, self.auth, self.dev = store, auth, dev
        self.stack = stack
        self.static_dir = Path(static_dir) if static_dir else None
        self.invoke_worker = invoke_worker
        self.routes = [
            ("GET", r"/api/me", self.me),
            ("POST", r"/api/auth/sign-in", self.sign_in),
            ("POST", r"/api/auth/new-password", self.new_password),
            ("POST", r"/api/auth/passkey/options", self.passkey_options),
            ("POST", r"/api/auth/passkey/verify", self.passkey_verify),
            ("POST", r"/api/auth/forgot", self.forgot),
            ("POST", r"/api/auth/forgot/confirm", self.confirm_forgot),
            ("POST", r"/api/auth/sign-out", self.sign_out),
            ("POST", r"/api/auth/password", self.change_password),
            ("GET", r"/api/auth/passkeys", self.passkeys),
            ("POST", r"/api/auth/passkeys/options", self.passkey_registration),
            ("POST", r"/api/auth/passkeys", self.add_passkey),
            ("DELETE", r"/api/auth/passkeys/(?P<id>[^/]+)", self.delete_passkey),
            ("GET", r"/api/state", self.state),
            ("PUT", r"/api/settings", self.settings),
            ("PUT", r"/api/google-client", self.google_client),
            ("POST", r"/api/google-client/check", self.check_client),
            ("POST", r"/api/sync", self.sync_now),
            ("POST", r"/api/google/connect", self.connect),
            ("GET", r"/oauth/callback", self.callback),
            ("PATCH", r"/api/accounts/(?P<id>[^/]+)", self.rename),
            ("DELETE", r"/api/accounts/(?P<id>[^/]+)", self.disconnect),
            ("POST", r"/api/webhooks", self.add_webhook),
            ("PATCH", r"/api/webhooks/(?P<id>[^/]+)", self.edit_webhook),
            ("DELETE", r"/api/webhooks/(?P<id>[^/]+)", self.delete_webhook),
            ("POST", r"/api/webhooks/(?P<id>[^/]+)/test", self.test_webhook),
            ("GET", r"/api/agenda/preview", self.preview),
            ("POST", r"/api/setup/complete", self.complete_setup),
            ("GET", r"/api/update", self.update_status),
            ("POST", r"/api/update", self.start_update),
            ("POST", r"/api/release/check", self.check_release),
            ("GET", r"/.well-known/oauth-authorization-server", self.server_metadata),
            ("GET", r"/.well-known/oauth-protected-resource(?:/mcp)?", self.resource_metadata),
            ("POST", r"/oauth/register", self.oauth_register),
            ("GET", r"/oauth/authorize", self.oauth_authorize),
            ("POST", r"/oauth/token", self.oauth_token),
            ("POST", r"/oauth/revoke", self.oauth_revoke),
            ("GET", r"/api/connect/client", self.connect_client),
            ("POST", r"/api/connect/approve", self.connect_approve),
            ("POST", r"/api/connect/deny", self.connect_deny),
            ("DELETE", r"/api/connect/apps/(?P<id>[^/]+)", self.disconnect_app),
            ("POST", r"/mcp", self.mcp),
            ("GET", r"/mcp", self.mcp_other),
            ("DELETE", r"/mcp", self.mcp_other),
        ]

    def handle(self, request):
        try:
            response = self.dispatch(request)
        except HttpError as exc:
            response = Response.json({"error": exc.code, "message": exc.message}, exc.status)
        except AuthError as exc:
            response = Response.json({"error": exc.code, "message": exc.message}, exc.status)
        except Exception:
            LOG.exception("Unhandled error on %s %s", request.method, request.path)
            response = Response.json({"error": "internal"}, 500)
        shared = CORS if request.path in SHARED else {}
        response.headers = {**SECURITY, **shared, **response.headers}
        return response

    def dispatch(self, request):
        if request.method == "OPTIONS" and request.path in SHARED:
            return Response(204, b"", "text/plain", PREFLIGHT)
        if not (request.path.startswith(("/api/", "/oauth/", "/.well-known/")) or request.path == "/mcp"):
            if request.method not in ("GET", "HEAD"):
                raise HttpError(405, "method_not_allowed")
            return self.static(request.path)
        if request.method not in ("GET", "HEAD") and request.path not in OPEN and request.headers.get("x-toritsugi") != "1":
            raise HttpError(403, "missing_header")
        for method, pattern, view in self.routes:
            match = re.fullmatch(pattern, request.path)
            if match and method == request.method:
                params = {k: urllib.parse.unquote(v) for k, v in match.groupdict().items()}
                return view(request, **params)
        raise HttpError(404, "not_found")

    def static(self, path):
        if self.static_dir is None:
            raise HttpError(404, "not_found")
        name = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (self.static_dir / name).resolve()
        if self.static_dir.resolve() not in target.parents or not target.is_file():
            raise HttpError(404, "not_found")
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind in ("application/javascript", "image/svg+xml", "application/json"):
            kind += "; charset=utf-8"
        cache = "public, max-age=31536000, immutable" if name.startswith("assets/") else "no-cache"
        return Response(200, target.read_bytes(), kind, {"Cache-Control": cache})

    def user(self, request):
        if self.dev:
            return self.auth.owner, []
        access = request.cookies.get(SESSION)
        if access:
            try:
                return self.auth.user(access), []
            except AuthError as exc:
                if exc.status != 401:
                    raise
        refresh = request.cookies.get(REFRESH)
        if not refresh:
            raise HttpError(401, "signed_out")
        try:
            fresh = self.auth.refresh(refresh)
        except AuthError:
            raise HttpError(401, "signed_out") from None
        request.cookies[SESSION] = fresh["access"]
        return self.auth.user(fresh["access"]), [cookie(SESSION, fresh["access"], fresh["expires_in"])]

    def authed(self, request):
        email, jar = self.user(request)
        return email, request.cookies.get(SESSION, ""), jar

    def signed_in(self, result):
        if "tokens" in result:
            return Response.json({"ok": True}, cookies=session_cookies(result["tokens"]))
        if result["challenge"] == "NEW_PASSWORD_REQUIRED":
            return Response.json({"challenge": "new_password"},
                                 cookies=[cookie(CHALLENGE, result["session"], 300, "/api/auth")])
        raise HttpError(400, "unsupported_challenge", result["challenge"])

    def me(self, request):
        email, _, jar = self.authed(request)
        return Response.json({"email": email}, cookies=jar)

    def sign_in(self, request):
        data = request.json()
        return self.signed_in(self.auth.sign_in(field(data, "email").strip(), field(data, "password")))

    def new_password(self, request):
        session = request.cookies.get(CHALLENGE)
        if not session:
            raise HttpError(400, "expired_challenge")
        return self.signed_in(self.auth.new_password(session, field(request.json(), "password")))

    def passkey_options(self, request):
        session, options = self.auth.passkey_options()
        return Response.json({"options": options}, cookies=[cookie(CHALLENGE, session, 180, "/api/auth")])

    def passkey_verify(self, request):
        session = request.cookies.get(CHALLENGE)
        if not session:
            raise HttpError(400, "expired_challenge")
        return self.signed_in(self.auth.passkey_verify(session, field(request.json(), "credential", dict)))

    def forgot(self, request):
        self.auth.forgot(field(request.json(), "email").strip())
        return Response.json({"ok": True})

    def confirm_forgot(self, request):
        data = request.json()
        self.auth.confirm_forgot(field(data, "email").strip(), field(data, "code").strip(), field(data, "password"))
        return Response.json({"ok": True})

    def sign_out(self, request):
        access = request.cookies.get(SESSION)
        if access and not self.dev:
            try:
                self.auth.sign_out(access)
            except AuthError:
                pass
        return Response.json({"ok": True}, cookies=cleared())

    def change_password(self, request):
        _, access, jar = self.authed(request)
        data = request.json()
        self.auth.change_password(access, field(data, "current"), field(data, "password"))
        return Response.json({"ok": True}, cookies=jar)

    def passkeys(self, request):
        _, access, jar = self.authed(request)
        return Response.json({"passkeys": [] if self.dev else self.auth.passkeys(access)}, cookies=jar)

    def passkey_registration(self, request):
        _, access, jar = self.authed(request)
        return Response.json({"options": self.auth.start_registration(access)}, cookies=jar)

    def add_passkey(self, request):
        _, access, jar = self.authed(request)
        self.auth.complete_registration(access, field(request.json(), "credential", dict))
        return Response.json({"ok": True}, cookies=jar)

    def delete_passkey(self, request, id):
        _, access, jar = self.authed(request)
        self.auth.delete_passkey(access, id)
        return Response.json({"ok": True}, cookies=jar)

    def view(self, request, state, jar=()):
        return Response.json({**public_view(state), "version": {**release.view(state), "can_update": self.stack is not None}, "owner": self.auth.owner,
                              "redirect_uri": request.base_url + "/oauth/callback",
                              "mcp_url": request.base_url + "/mcp"}, cookies=list(jar))

    def state(self, request):
        _, _, jar = self.authed(request)
        state, _ = self.store.get()
        return self.view(request, state, jar)

    def change(self, request, apply):
        _, _, jar = self.authed(request)
        holder = {}

        def run(state):
            apply(state)
            holder["state"] = state
        update(self.store, run)
        return self.view(request, holder["state"], jar)

    def settings(self, request):
        data = request.json()

        def apply(state):
            settings = state["settings"]
            ids = {a["calendar_id"] for a in state["accounts"]}
            if "language" in data:
                if data["language"] not in LANGUAGES:
                    raise HttpError(400, "invalid_language")
                settings["language"] = data["language"]
            if "timezone" in data:
                if agenda.zone(str(data["timezone"])) is timezone.utc and data["timezone"] not in ("UTC", "Etc/UTC"):
                    raise HttpError(400, "invalid_timezone")
                settings["timezone"] = data["timezone"]
            if "sync_every" in data:
                if data["sync_every"] not in SYNC_INTERVALS:
                    raise HttpError(400, "invalid_sync_every")
                settings["sync_every"] = data["sync_every"]
            if "sync_days" in data:
                if data["sync_days"] not in SYNC_WINDOWS:
                    raise HttpError(400, "invalid_sync_days")
                settings["sync_days"] = data["sync_days"]
            if "master" in data:
                if data["master"] not in ids and data["master"] is not None:
                    raise HttpError(400, "invalid_master")
                settings["master"] = data["master"]
            if "private_sources" in data:
                chosen = data["private_sources"]
                if not isinstance(chosen, list) or not set(chosen) <= ids:
                    raise HttpError(400, "invalid_private_sources")
                settings["private_sources"] = sorted(set(chosen))
        return self.change(request, apply)

    def google_client(self, request):
        try:
            client = google.parse_client(field(request.json(), "json"))
        except google.ClientError as exc:
            raise HttpError(400, exc.code) from None

        def apply(state):
            previous = state.get("google_client") or {}
            if previous.get("client_id") and previous["client_id"] != client["client_id"]:
                for existing in state["accounts"]:
                    existing.update(status="expired", error="client_changed")
            state["google_client"] = client
        return self.change(request, apply)

    def check_client(self, request):
        self.authed(request)
        state, _ = self.store.get()
        if not state.get("google_client"):
            raise HttpError(400, "no_google_client")
        return Response.json({"checks": google.check_client(state["google_client"], request.base_url + "/oauth/callback")})

    def connect(self, request):
        self.authed(request)
        state, _ = self.store.get()
        if not state.get("google_client"):
            raise HttpError(400, "no_google_client")
        url, oauth_state, verifier = google.authorization(state["google_client"], request.base_url + "/oauth/callback")
        expires = now_iso(datetime.now(timezone.utc) + timedelta(minutes=10))

        def remember(fresh):
            fresh["oauth_flow"] = {"state": oauth_state, "verifier": verifier, "expires": expires}
        update(self.store, remember)
        return Response.json({"url": url}, cookies=[cookie(OAUTH, oauth_state, 600, "/oauth", "Lax")])

    def callback(self, request):
        done = [cookie(OAUTH, "", 0, "/oauth", "Lax")]
        given = request.query.get("state", "")
        flow = {}

        def take(fresh):
            pending = fresh.get("oauth_flow") or {}
            if (given and pending.get("state")
                    and secrets.compare_digest(pending["state"], given)
                    and secrets.compare_digest(request.cookies.get(OAUTH, ""), given)
                    and datetime.fromisoformat(pending["expires"]) > datetime.now(timezone.utc)):
                flow.update(pending)
                del fresh["oauth_flow"]
        update(self.store, take)
        if not flow:
            return Response.redirect("/#accounts?error=expired", done)
        state, _ = self.store.get()
        page = "setup" if not state["setup_complete"] else "accounts"
        if "error" in request.query:
            return Response.redirect(f"/#{page}?error=" + urllib.parse.quote(request.query["error"]), done)
        client = state.get("google_client")
        if not client:
            return Response.redirect("/#setup?error=no_google_client", done)
        try:
            token = google.exchange_code(client, request.query.get("code", ""), flow["verifier"], request.base_url + "/oauth/callback")
            calendar_id = google.primary_calendar_id(token["access_token"])
        except google.ApiError as exc:
            return Response.redirect(f"/#{page}?error=" + google.connect_error(exc), done)
        except ValueError:
            return Response.redirect(f"/#{page}?error=no_refresh_token", done)
        outcome = {}

        def apply(fresh):
            existing = account(fresh, calendar_id)
            if existing:
                existing.update(refresh_token=token["refresh_token"], status="ok", error=None)
                outcome["kind"] = "reconnected"
            else:
                fresh["accounts"].append({"calendar_id": calendar_id, "refresh_token": token["refresh_token"],
                                          "label": "", "color": next_color(fresh), "status": "ok", "error": None,
                                          "connected_at": now_iso()})
                outcome["kind"] = "connected"
            log(fresh, outcome["kind"], calendar_id=calendar_id)
        update(self.store, apply)
        if state["setup_complete"]:
            self.kick()
        return Response.redirect(f"/#{page}?{outcome['kind']}=" + urllib.parse.quote(calendar_id), done)

    def rename(self, request, id):
        label = request.json().get("label", "")
        if not isinstance(label, str) or len(label) > 40:
            raise HttpError(400, "invalid_label")

        def apply(state):
            found = account(state, id)
            if not found:
                raise HttpError(404, "no_account")
            found["label"] = label.strip()
        return self.change(request, apply)

    def disconnect(self, request, id):
        def apply(state):
            found = account(state, id)
            if not found:
                raise HttpError(404, "no_account")
            blocks = []
            for key in list(state["mirrors"]):
                source_id, event_id, target_id = json.loads(key)
                if target_id == id:
                    blocks.append(mirror_id(source_id, event_id, target_id))
                    del state["mirrors"][key]
            state["accounts"].remove(found)
            state["cleanup"].append({"calendar_id": id, "refresh_token": found["refresh_token"], "blocks": blocks})
            settings = state["settings"]
            if settings.get("master") == id:
                settings["master"] = None
            settings["private_sources"] = [s for s in settings.get("private_sources", []) if s != id]
            log(state, "disconnected", calendar_id=id)
        response = self.change(request, apply)
        self.kick()
        return response

    def add_webhook(self, request):
        data = request.json()
        url, name = field(data, "url").strip(), field(data, "name").strip()[:60]
        service = notify.service_of(url)
        if not service:
            raise HttpError(400, "invalid_webhook_url")

        def apply(state):
            state["webhooks"].append({"id": secrets.token_hex(4), "service": service, "name": name, "url": url,
                                      "format": "detailed", "time": "21:00", "enabled": True, "last_sent": now_iso()})
        return self.change(request, apply)

    def edit_webhook(self, request, id):
        data = request.json()

        def apply(state):
            hook = next((w for w in state["webhooks"] if w["id"] == id), None)
            if not hook:
                raise HttpError(404, "no_webhook")
            if "enabled" in data:
                hook["enabled"] = bool(data["enabled"])
            if "format" in data:
                if data["format"] not in ("detailed", "list"):
                    raise HttpError(400, "invalid_format")
                hook["format"] = data["format"]
            if "time" in data:
                if not isinstance(data["time"], str) or not TIME.match(data["time"]):
                    raise HttpError(400, "invalid_time")
                hook["time"] = data["time"]
                hook["last_sent"] = now_iso()
            if "name" in data:
                hook["name"] = field(data, "name").strip()[:60]
        return self.change(request, apply)

    def delete_webhook(self, request, id):
        def apply(state):
            before = len(state["webhooks"])
            state["webhooks"] = [w for w in state["webhooks"] if w["id"] != id]
            if len(state["webhooks"]) == before:
                raise HttpError(404, "no_webhook")
        return self.change(request, apply)

    def calendars(self, state):
        if not state.get("google_client") or not state["accounts"]:
            raise HttpError(400, "no_accounts")
        return worker.connect_all(state)

    def test_webhook(self, request, id):
        _, _, jar = self.authed(request)
        state, _ = self.store.get()
        hook = next((w for w in state["webhooks"] if w["id"] == id), None)
        if not hook:
            raise HttpError(404, "no_webhook")
        try:
            calendars, broken = self.calendars(state)
            worker.send(state, calendars, hook, datetime.now(timezone.utc), broken=broken)
        except HttpError:
            raise
        except Exception as exc:
            raise HttpError(502, "send_failed", str(exc)[:200]) from None
        return Response.json({"ok": True}, cookies=jar)

    def preview(self, request):
        _, _, jar = self.authed(request)
        state, _ = self.store.get()
        calendars, broken = self.calendars(state)
        fmt = "list" if request.query.get("format") == "list" else "detailed"
        day = worker.day_for(state, calendars, fmt, datetime.now(timezone.utc), broken)
        return Response.json({"format": request.query.get("format", "detailed"), "day": day}, cookies=jar)

    def complete_setup(self, request):
        def apply(state):
            if len(state["accounts"]) < 2:
                raise HttpError(400, "need_two_accounts")
            if not state["setup_complete"]:
                state["setup_complete"] = True
                log(state, "setup_complete")
        response = self.change(request, apply)
        self.kick()
        return response

    def update_status(self, request):
        _, _, jar = self.authed(request)
        if self.stack is None:
            raise HttpError(404, "update_unavailable")
        try:
            return Response.json(self.stack.status(), cookies=jar)
        except StackError as exc:
            raise HttpError(502, exc.code, exc.message) from None

    def check_release(self, request):
        answers = []

        def fetch():
            if not answers:
                answers.append(release.fetch_latest())
            return answers[0]

        def apply(state):
            if not release.check(state, datetime.now(timezone.utc), fetch=fetch):
                raise HttpError(502, "release_check_failed")
        return self.change(request, apply)

    def server_metadata(self, request):
        return Response.json(connect.server_metadata(request.base_url))

    def resource_metadata(self, request):
        return Response.json(connect.resource_metadata(request.base_url))

    def connect_key(self):
        state, _ = self.store.get()
        if state["connect"].get("key"):
            return state["connect"]["key"]
        holder = {}
        update(self.store, lambda fresh: holder.update(key=connect.ensure_key(fresh)))
        return holder["key"]

    def oauth_register(self, request):
        try:
            return Response.json(connect.register(self.connect_key(), request.json()), 201)
        except OAuthError as exc:
            return oauth_error(exc)

    def oauth_authorize(self, request):
        try:
            wanted, refused = connect.authorization(self.connect_key(), request.query, request.base_url)
        except OAuthError as exc:
            return Response(400, f"This app cannot connect to Toritsugi Master: {exc.description}.",
                            "text/plain; charset=utf-8", {"Cache-Control": "no-store"})
        if refused:
            return Response.redirect(refused)
        keep = {k: v for k, v in wanted.items() if k != "client_name" and v}
        return Response.redirect("/#connect?" + urllib.parse.urlencode(keep))

    def oauth_token(self, request):
        form, holder = request.form(), {}

        def apply(state):
            try:
                holder["tokens"] = connect.exchange(state, form, datetime.now(timezone.utc))
            except OAuthError as exc:
                holder["error"] = exc
        update(self.store, apply)
        if "error" in holder:
            return oauth_error(holder["error"])
        return Response.json(holder["tokens"])

    def oauth_revoke(self, request):
        token = request.form().get("token")
        if token:
            update(self.store, lambda state: connect.revoke(state, token))
        return Response.json({})

    def connect_request(self, data):
        return {k: data.get(k) if isinstance(data.get(k), str) else None
                for k in ("client_id", "redirect_uri", "code_challenge", "state", "scope", "resource")}

    def connect_client(self, request):
        _, _, jar = self.authed(request)
        state, _ = self.store.get()
        try:
            found = connect.describe(state["connect"].get("key"), request.query.get("client_id"),
                                     request.query.get("redirect_uri"))
        except OAuthError as exc:
            raise HttpError(400, "invalid_connect_request", exc.description) from None
        return Response.json(found, cookies=jar)

    def connect_approve(self, request):
        _, _, jar = self.authed(request)
        wanted, holder = self.connect_request(request.json()), {}

        def apply(state):
            holder["redirect"] = connect.issue_code(state, wanted, datetime.now(timezone.utc), request.base_url)
        try:
            update(self.store, apply)
        except OAuthError as exc:
            raise HttpError(400, "invalid_connect_request", exc.description) from None
        return Response.json({"redirect": holder["redirect"]}, cookies=jar)

    def connect_deny(self, request):
        _, _, jar = self.authed(request)
        state, _ = self.store.get()
        try:
            redirect = connect.denied(state, self.connect_request(request.json()), request.base_url)
        except OAuthError as exc:
            raise HttpError(400, "invalid_connect_request", exc.description) from None
        return Response.json({"redirect": redirect}, cookies=jar)

    def disconnect_app(self, request, id):
        def apply(state):
            if not connect.remove(state, id):
                raise HttpError(404, "not_found")
        return self.change(request, apply)

    def mcp(self, request):
        now = datetime.now(timezone.utc)
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        state, _ = self.store.get()
        grant = connect.bearer(state, token.strip(), now) if scheme.lower() == "bearer" else None
        if grant is None:
            metadata = request.base_url + "/.well-known/oauth-protected-resource"
            return Response(401, json.dumps({"error": "invalid_token"}), headers={
                "WWW-Authenticate": f'Bearer resource_metadata="{metadata}", scope="{connect.SCOPE}", error="invalid_token"',
                "Cache-Control": "no-store"})
        try:
            message = json.loads(request.body or b"null")
        except ValueError:
            return Response.json(mcp.error(None, -32700, "Parse error"), 400)
        if connect.needs_touch(grant, now):
            def touch(fresh):
                for found in fresh["connect"]["grants"]:
                    if found["id"] == grant["id"]:
                        found["last_used"] = now_iso(now)
            update(self.store, touch)
        reply = mcp.handle(message, mcp.Context(state, now, google.Calendar))
        if reply is None:
            return Response(202, b"", "application/json", {"Cache-Control": "no-store"})
        return Response.json(reply)

    def mcp_other(self, request):
        return Response(405, b"", "text/plain", {"Allow": "POST"})

    def start_update(self, request):
        _, _, jar = self.authed(request)
        if self.stack is None:
            raise HttpError(404, "update_unavailable")
        state, _ = self.store.get()
        version = release.view(state)
        if not version["update_available"]:
            raise HttpError(409, "up_to_date")
        try:
            status = self.stack.update(version["latest"])
        except StackError as exc:
            raise HttpError(409, exc.code, exc.message) from None
        update(self.store, lambda fresh: log(fresh, "update_started", version=version["latest"]))
        return Response.json({**status, "version": version["latest"]}, cookies=jar)

    def sync_now(self, request):
        self.authed(request)
        state, _ = self.store.get()
        if not state["setup_complete"] or len(state["accounts"]) < 2:
            raise HttpError(400, "need_two_accounts")
        busy = state["sync"].get("busy_until")
        queued = bool(busy and datetime.fromisoformat(busy) > datetime.now(timezone.utc))

        def request_run(fresh):
            fresh["sync"]["rerun_at"] = now_iso()
        update(self.store, request_run)
        if self.invoke_worker:
            self.kick()
        elif self.dev:
            from . import worker
            worker.run(self.store)
        return Response.json({"queued": queued, "last_run": state["sync"]["last_run"]})

    def kick(self):
        if self.invoke_worker:
            try:
                self.invoke_worker()
            except Exception:
                LOG.exception("Could not start the worker")


def from_lambda(event):
    http = event.get("requestContext", {}).get("http", {})
    body = event.get("body") or ""
    body = base64.b64decode(body) if event.get("isBase64Encoded") else body.encode()
    jar = {}
    for raw in event.get("cookies") or []:
        name, _, value = raw.partition("=")
        jar[name.strip()] = value.strip()
    query = {k: v[-1] for k, v in urllib.parse.parse_qs(event.get("rawQueryString", "")).items()}
    return Request(http.get("method", "GET"), event.get("rawPath", "/"), query, event.get("headers"), jar, body)


def to_lambda(response):
    textual = response.content_type.startswith(("text/", "application/json", "application/javascript", "image/svg+xml"))
    return {"statusCode": response.status,
            "headers": {"Content-Type": response.content_type, **response.headers},
            "cookies": response.cookies,
            "body": response.body.decode() if textual else base64.b64encode(response.body).decode(),
            "isBase64Encoded": not textual}


_app = None


def lambda_app():
    from .auth import CognitoAuth
    from .store import S3Store

    def invoke():
        import boto3
        boto3.client("lambda").invoke(FunctionName=os.environ["WORKER_FUNCTION"], InvocationType="Event",
                                      Payload=json.dumps({"action": "sync"}).encode())
    client_id = os.environ.get("USER_POOL_CLIENT_ID")
    if not client_id:
        import boto3
        config = json.loads(boto3.client("ssm").get_parameter(Name=os.environ["CONFIG_PARAMETER"])["Parameter"]["Value"])
        client_id = config["client_id"]
        if config.get("base_url"):
            os.environ.setdefault("BASE_URL", config["base_url"])
    return App(S3Store(os.environ["STATE_BUCKET"], os.environ.get("STATE_KEY", "state.json")),
               CognitoAuth(client_id, os.environ["OWNER_EMAIL"]),
               static_dir=Path(__file__).resolve().parent.parent / "static",
               invoke_worker=invoke if os.environ.get("WORKER_FUNCTION") else None,
               stack=Stack(os.environ["STACK_ID"], os.environ["DEPLOY_ROLE"], os.environ["TEMPLATES_URL"])
               if os.environ.get("DEPLOY_ROLE") else None)


def handler(event, context):
    global _app
    logging.getLogger().setLevel(logging.INFO)
    if _app is None:
        _app = lambda_app()
    request = from_lambda(event)
    secret = os.environ.get("ORIGIN_SECRET")
    if secret and not secrets.compare_digest(request.headers.get("x-toritsugi-origin", ""), secret):
        return to_lambda(Response(403, b"Open Toritsugi Master through its own address.", "text/plain; charset=utf-8"))
    return to_lambda(_app.handle(request))
