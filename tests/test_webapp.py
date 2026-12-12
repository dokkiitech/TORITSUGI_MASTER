import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from toritsugi import webapp
from toritsugi.auth import AuthError
from toritsugi.webapp import App, Request

from helpers import MemoryStore, make_state

OWNER = "owner@example.com"


class FakeAuth:
    owner = OWNER

    def __init__(self):
        self.valid = {"good-access"}
        self.calls = []

    def user(self, access, now=None):
        if access not in self.valid:
            raise AuthError("invalid_credentials", 401)
        return OWNER

    def refresh(self, refresh_token):
        if refresh_token != "good-refresh":
            raise AuthError("invalid_credentials", 401)
        self.valid.add("fresh-access")
        return {"access": "fresh-access", "refresh": None, "expires_in": 3600}

    def sign_in(self, email, password):
        if password == "temporary":
            return {"challenge": "NEW_PASSWORD_REQUIRED", "session": "s1", "parameters": {}}
        if password != "right":
            raise AuthError("invalid_credentials", 401)
        return {"tokens": {"access": "good-access", "refresh": "good-refresh", "expires_in": 3600}}

    def new_password(self, session, password):
        self.calls.append(("new_password", session, password))
        return {"tokens": {"access": "good-access", "refresh": "good-refresh", "expires_in": 3600}}

    def sign_out(self, access):
        self.calls.append(("sign_out", access))


def request(method, path, body=None, cookies=None, header=True, query=None):
    headers = {"host": "abc.lambda-url.ap-northeast-1.on.aws"}
    if header:
        headers["x-toritsugi"] = "1"
    return Request(method, path, query or {}, headers, dict(cookies or {}), json.dumps(body).encode() if body is not None else b"")


SIGNED_IN = {"tm_session": "good-access"}


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore(make_state("a@example.com", "b@example.com"))
        self.auth = FakeAuth()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        static = Path(self.tmp.name)
        (static / "assets").mkdir()
        (static / "index.html").write_text("<html>app</html>")
        (static / "assets" / "app.js").write_text("console.log(1)")
        (static / "manifest.webmanifest").write_text("{}")
        self.app = App(self.store, self.auth, static_dir=static)

    def call(self, *args, **kwargs):
        response = self.app.handle(request(*args, **kwargs))
        return response, json.loads(response.body) if response.content_type == "application/json" else None

    def test_static_files_and_security_headers(self):
        response = self.app.handle(request("GET", "/"))
        self.assertEqual((response.status, response.body), (200, b"<html>app</html>"))
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        self.assertEqual(self.app.handle(request("GET", "/assets/app.js")).headers["Cache-Control"], "public, max-age=31536000, immutable")
        self.assertEqual(self.app.handle(request("GET", "/../secret.txt")).status, 404)

    def test_web_app_manifest(self):
        response = self.app.handle(request("GET", "/manifest.webmanifest"))
        self.assertEqual((response.status, response.content_type), (200, "application/manifest+json"))

    def test_changes_need_the_header(self):
        response, body = self.call("PUT", "/api/settings", {"language": "ja"}, SIGNED_IN, header=False)
        self.assertEqual((response.status, body["error"]), (403, "missing_header"))

    def test_signed_out_and_refresh(self):
        self.assertEqual(self.call("GET", "/api/state")[0].status, 401)
        response, body = self.call("GET", "/api/state", cookies={"tm_session": "old", "tm_refresh": "good-refresh"})
        self.assertEqual(response.status, 200)
        self.assertTrue(any(c.startswith("tm_session=fresh-access;") for c in response.cookies))
        self.assertNotIn("refresh_token", json.dumps(body))
        self.assertEqual(body["redirect_uri"], "https://abc.lambda-url.ap-northeast-1.on.aws/oauth/callback")

    def test_state_says_when_an_update_is_out(self):
        self.store.state["release"]["latest"] = "20261212"
        with mock.patch.object(webapp.release, "CURRENT", "20261211.2"):
            _, body = self.call("GET", "/api/state", cookies=SIGNED_IN)
        self.assertEqual(body["version"], {"current": "20261211.2", "latest": "20261212", "update_available": True, "can_update": False})

    def test_update_needs_the_deploy_role_and_a_newer_release(self):
        response, body = self.call("POST", "/api/update", {}, SIGNED_IN)
        self.assertEqual((response.status, body["error"]), (404, "update_unavailable"))
        stack = mock.Mock()
        stack.update.return_value = {"status": "UPDATE_IN_PROGRESS", "running": True}
        self.app.stack = stack
        with mock.patch.object(webapp.release, "CURRENT", "20261211.2"):
            _, state = self.call("GET", "/api/state", cookies=SIGNED_IN)
            self.assertTrue(state["version"]["can_update"])
            response, body = self.call("POST", "/api/update", {}, SIGNED_IN)
            self.assertEqual((response.status, body["error"]), (409, "up_to_date"))
            self.assertEqual(self.call("POST", "/api/update", {}, SIGNED_IN, header=False)[0].status, 403)
            self.store.state["release"]["latest"] = "20261212"
            response, body = self.call("POST", "/api/update", {}, SIGNED_IN)
        self.assertEqual((response.status, body["version"], body["running"]), (200, "20261212", True))
        stack.update.assert_called_once_with("20261212")
        self.assertEqual(self.store.state["activity"][0]["kind"], "update_started")
        self.assertEqual(self.call("POST", "/api/update", {})[0].status, 401)

    def test_checks_for_a_release_on_request(self):
        from toritsugi.google import ApiError
        with mock.patch.object(webapp.release, "CURRENT", "20261211.2"), \
                mock.patch.object(webapp.release, "fetch_latest", return_value="20261212") as fetch:
            self.assertEqual(self.call("POST", "/api/release/check", {}, SIGNED_IN, header=False)[0].status, 403)
            self.assertEqual(self.call("POST", "/api/release/check", {})[0].status, 401)
            fetch.assert_not_called()
            response, state = self.call("POST", "/api/release/check", {}, SIGNED_IN)
        self.assertEqual(response.status, 200)
        self.assertEqual(state["version"]["latest"], "20261212")
        self.assertTrue(state["version"]["update_available"])
        self.assertIsNotNone(self.store.state["release"]["checked_at"])
        self.store.state["release"]["checked_at"] = None
        with mock.patch.object(webapp.release, "fetch_latest", side_effect=ApiError(403, "rate limited")):
            response, body = self.call("POST", "/api/release/check", {}, SIGNED_IN)
        self.assertEqual((response.status, body["error"]), (502, "release_check_failed"))
        self.assertIsNone(self.store.state["release"]["checked_at"])
        self.assertEqual(self.store.state["release"]["latest"], "20261212")

    def test_update_failures_reach_the_page(self):
        from toritsugi.stack import StackError
        stack = mock.Mock()
        stack.update.side_effect = StackError("update_failed", "User is not authorized")
        self.app.stack = stack
        self.store.state["release"]["latest"] = "20261212"
        with mock.patch.object(webapp.release, "CURRENT", "20261211.2"):
            response, body = self.call("POST", "/api/update", {}, SIGNED_IN)
        self.assertEqual((response.status, body["error"], body["message"]), (409, "update_failed", "User is not authorized"))

    def test_first_sign_in_sets_a_new_password(self):
        response, body = self.call("POST", "/api/auth/sign-in", {"email": OWNER, "password": "temporary"})
        self.assertEqual(body, {"challenge": "new_password"})
        challenge = next(c for c in response.cookies if c.startswith("tm_challenge="))
        self.assertIn("HttpOnly; Secure; SameSite=Strict", challenge)
        response, body = self.call("POST", "/api/auth/new-password", {"password": "N3w!pass"}, {"tm_challenge": "s1"})
        self.assertEqual(body, {"ok": True})
        self.assertEqual(self.auth.calls, [("new_password", "s1", "N3w!pass")])
        self.assertTrue(any(c.startswith("tm_refresh=good-refresh;") for c in response.cookies))

    def test_wrong_password(self):
        response, body = self.call("POST", "/api/auth/sign-in", {"email": OWNER, "password": "wrong"})
        self.assertEqual((response.status, body["error"]), (401, "invalid_credentials"))

    def test_sign_out_clears_cookies(self):
        response, _ = self.call("POST", "/api/auth/sign-out", {}, SIGNED_IN)
        self.assertTrue(all("Max-Age=0" in c for c in response.cookies))
        self.assertEqual(self.auth.calls, [("sign_out", "good-access")])

    def test_settings_are_validated(self):
        self.assertEqual(self.call("PUT", "/api/settings", {"sync_every": 7}, SIGNED_IN)[1]["error"], "invalid_sync_every")
        self.assertEqual(self.call("PUT", "/api/settings", {"master": "x@example.com"}, SIGNED_IN)[1]["error"], "invalid_master")
        self.assertEqual(self.call("PUT", "/api/settings", {"timezone": "Mars/Base"}, SIGNED_IN)[1]["error"], "invalid_timezone")
        _, body = self.call("PUT", "/api/settings", {"sync_every": 15, "master": "b@example.com", "timezone": "Asia/Tokyo",
                                                    "private_sources": ["a@example.com"]}, SIGNED_IN)
        self.assertEqual((body["settings"]["sync_every"], body["settings"]["master"]), (15, "b@example.com"))

    def test_webhooks(self):
        self.assertEqual(self.call("POST", "/api/webhooks", {"url": "https://evil.example/x", "name": "x"}, SIGNED_IN)[1]["error"], "invalid_webhook_url")
        for name in ("", "   "):
            self.assertEqual(self.call("POST", "/api/webhooks", {"url": "https://hooks.slack.com/services/T/B/secret", "name": name}, SIGNED_IN)[1]["error"], "invalid_name")
        _, body = self.call("POST", "/api/webhooks", {"url": "https://hooks.slack.com/services/T/B/secret", "name": "Team"}, SIGNED_IN)
        hook = body["webhooks"][0]
        self.assertEqual((hook["service"], hook["url"]), ("slack", "https://hooks.slack.com/services/T/B/secr…"))
        self.assertEqual(self.call("PATCH", f"/api/webhooks/{hook['id']}", {"time": "25:00"}, SIGNED_IN)[1]["error"], "invalid_time")
        _, body = self.call("PATCH", f"/api/webhooks/{hook['id']}", {"time": "07:30", "format": "list", "enabled": False}, SIGNED_IN)
        self.assertEqual({k: body["webhooks"][0][k] for k in ("time", "format", "enabled")}, {"time": "07:30", "format": "list", "enabled": False})
        _, body = self.call("DELETE", f"/api/webhooks/{hook['id']}", None, SIGNED_IN)
        self.assertEqual(body["webhooks"], [])

    def test_disconnect_queues_the_cleanup(self):
        self.store.state["settings"].update(master="a@example.com", private_sources=["a@example.com"])
        self.store.state["mirrors"] = {'["b@example.com","e1","a@example.com"]': ["d", "2026-10-02T00:00:00+00:00"],
                                       '["a@example.com","e2","b@example.com"]': ["d", "2026-10-02T00:00:00+00:00"]}
        _, body = self.call("DELETE", "/api/accounts/a@example.com", None, SIGNED_IN)
        self.assertEqual([a["calendar_id"] for a in body["accounts"]], ["b@example.com"])
        self.assertEqual((body["settings"]["master"], body["settings"]["private_sources"]), (None, []))
        job = self.store.state["cleanup"][0]
        self.assertEqual((job["calendar_id"], len(job["blocks"])), ("a@example.com", 1))

    def test_rename(self):
        _, body = self.call("PATCH", "/api/accounts/a@example.com", {"label": "  Work "}, SIGNED_IN)
        self.assertEqual(body["accounts"][0]["label"], "Work")
        self.assertEqual(self.call("PATCH", "/api/accounts/a@example.com", {"label": "x" * 41}, SIGNED_IN)[1]["error"], "invalid_label")

    def test_google_connect_and_callback(self):
        _, body = self.call("POST", "/api/google/connect", {}, SIGNED_IN)
        self.assertTrue(body["url"].startswith("https://accounts.google.com/"))
        response = self.app.handle(request("GET", "/oauth/callback", query={"state": "nope", "code": "c"}, cookies={}))
        self.assertEqual(response.headers["Location"], "/#accounts?error=expired")
        flow = self.store.state["oauth_flow"]
        jar = {"tm_oauth": flow["state"]}
        self.app.invoke_worker = mock.Mock()
        with mock.patch.object(webapp.google, "exchange_code", return_value={"access_token": "x", "refresh_token": "r"}), \
                mock.patch.object(webapp.google, "primary_calendar_id", return_value="c@example.com"):
            response = self.app.handle(request("GET", "/oauth/callback", query={"state": flow["state"], "code": "c"}, cookies=jar))
        self.assertEqual(response.headers["Location"], "/#accounts?connected=c%40example.com")
        self.assertNotIn("oauth_flow", self.store.state)
        self.app.invoke_worker.assert_called_once()
        self.assertEqual(self.store.state["accounts"][-1]["calendar_id"], "c@example.com")
        self.call("POST", "/api/google/connect", {}, SIGNED_IN)
        flow = self.store.state["oauth_flow"]
        jar = {"tm_oauth": flow["state"]}
        disabled = webapp.google.ApiError(403, json.dumps({"error": {"status": "PERMISSION_DENIED", "errors": [{"reason": "accessNotConfigured"}]}}))
        with mock.patch.object(webapp.google, "exchange_code", return_value={"access_token": "x", "refresh_token": "r"}), \
                mock.patch.object(webapp.google, "primary_calendar_id", side_effect=disabled):
            response = self.app.handle(request("GET", "/oauth/callback", query={"state": flow["state"], "code": "c"}, cookies=jar))
        self.assertEqual(response.headers["Location"], "/#accounts?error=calendar_api_disabled")

    def test_callback_rejects_a_flow_the_owner_did_not_start(self):
        accounts = len(self.store.state["accounts"])
        forged = {"tm_oauth": "attacker"}
        with mock.patch.object(webapp.google, "exchange_code", return_value={"access_token": "x", "refresh_token": "r"}) as exchange, \
                mock.patch.object(webapp.google, "primary_calendar_id", return_value="attacker@example.com"):
            response = self.app.handle(request("GET", "/oauth/callback", query={"state": "attacker", "code": "c"}, cookies=forged))
            self.assertEqual(response.headers["Location"], "/#accounts?error=expired")
            self.call("POST", "/api/google/connect", {}, SIGNED_IN)
            real = self.store.state["oauth_flow"]["state"]
            response = self.app.handle(request("GET", "/oauth/callback", query={"state": real, "code": "c"}, cookies=forged))
            self.assertEqual(response.headers["Location"], "/#accounts?error=expired")
            self.assertIn("oauth_flow", self.store.state)
            self.store.state["oauth_flow"]["expires"] = "2000-01-01T00:00:00+00:00"
            response = self.app.handle(request("GET", "/oauth/callback", query={"state": real, "code": "c"}, cookies={"tm_oauth": real}))
            self.assertEqual(response.headers["Location"], "/#accounts?error=expired")
        exchange.assert_not_called()
        self.assertEqual(len(self.store.state["accounts"]), accounts)

    def test_google_client_is_parsed_with_specific_errors(self):
        cases = {"{": "not_json", json.dumps({"installed": {"client_id": "a", "client_secret": "b"}}): "desktop_client",
                 json.dumps({"web": {"client_id": "a"}}): "missing_fields"}
        for text, code in cases.items():
            self.assertEqual(self.call("PUT", "/api/google-client", {"json": text}, SIGNED_IN)[1]["error"], code)
        response, _ = self.call("PUT", "/api/google-client", {"json": json.dumps({"web": {"client_id": "a", "client_secret": "b"}})}, SIGNED_IN)
        self.assertEqual(response.status, 200)

    def test_changing_the_client_asks_to_reconnect(self):
        def save(client_id):
            return self.call("PUT", "/api/google-client", {"json": json.dumps({"web": {"client_id": client_id, "client_secret": "s"}})}, SIGNED_IN)
        save("first")
        self.store.state["accounts"][0].update(status="ok", error=None)
        save("first")
        self.assertEqual(self.store.state["accounts"][0]["status"], "ok")
        save("second")
        self.assertEqual((self.store.state["accounts"][0]["status"], self.store.state["accounts"][0]["error"]), ("expired", "client_changed"))

    def test_google_client_check(self):
        checks = [{"id": "client", "status": "ok", "code": None}]
        with mock.patch.object(webapp.google, "check_client", return_value=checks) as check:
            response, body = self.call("POST", "/api/google-client/check", {}, SIGNED_IN)
        self.assertEqual((response.status, body["checks"]), (200, checks))
        self.assertTrue(check.call_args.args[1].endswith("/oauth/callback"))
        self.assertEqual(self.call("POST", "/api/google-client/check", {}, {})[0].status, 401)

    def test_sync_now_starts_the_worker(self):
        self.app.invoke_worker = mock.Mock()
        response, body = self.call("POST", "/api/sync", {}, SIGNED_IN)
        self.assertEqual((response.status, body["queued"]), (200, False))
        self.assertIsNotNone(self.store.state["sync"]["rerun_at"])
        self.app.invoke_worker.assert_called_once()
        self.store.state["sync"]["busy_until"] = "2999-01-01T00:00:00+00:00"
        self.assertTrue(self.call("POST", "/api/sync", {}, SIGNED_IN)[1]["queued"])
        self.assertEqual(self.call("POST", "/api/sync", {}, {})[0].status, 401)
        self.store.state["accounts"] = self.store.state["accounts"][:1]
        self.assertEqual(self.call("POST", "/api/sync", {}, SIGNED_IN)[1]["error"], "need_two_accounts")

    def test_lambda_round_trip(self):
        event = {"rawPath": "/api/state", "rawQueryString": "", "cookies": ["tm_session=good-access"],
                 "headers": {"host": "h.example"}, "requestContext": {"http": {"method": "GET"}}}
        result = webapp.to_lambda(self.app.handle(webapp.from_lambda(event)))
        self.assertEqual(result["statusCode"], 200)
        self.assertEqual(json.loads(result["body"])["owner"], OWNER)


if __name__ == "__main__":
    unittest.main()
