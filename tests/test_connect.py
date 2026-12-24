import base64
import hashlib
import json
import tempfile
import unittest
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from toritsugi import connect, mcp
from toritsugi.webapp import App, Request

from helpers import MemoryStore, make_state
from test_webapp import SIGNED_IN, FakeAuth

BASE = "https://abc.lambda-url.ap-northeast-1.on.aws"
REDIRECT = "https://claude.ai/api/mcp/auth_callback"
VERIFIER = "v" * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


def raw(method, path, body=b"", headers=None, cookies=None, query=None):
    return Request(method, path, query or {}, {"host": BASE[8:], **(headers or {})}, dict(cookies or {}), body)


class ConnectTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore(make_state("a@example.com", "b@example.com"))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        (Path(self.tmp.name) / "index.html").write_text("<html>app</html>")
        self.app = App(self.store, FakeAuth(), static_dir=Path(self.tmp.name))

    def send(self, method, path, body=None, **kwargs):
        data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else b""
        response = self.app.handle(raw(method, path, data, **kwargs))
        parsed = json.loads(response.body) if response.content_type == "application/json" and response.body else None
        return response, parsed

    def register(self, redirect=REDIRECT):
        response, body = self.send("POST", "/oauth/register", {"client_name": "Claude", "redirect_uris": [redirect]},
                                   headers={"content-type": "application/json"})
        self.assertEqual(response.status, 201)
        return body["client_id"]

    def approve(self, client_id, state="xyz"):
        wanted = {"client_id": client_id, "redirect_uri": REDIRECT, "code_challenge": CHALLENGE, "state": state}
        response, body = self.send("POST", "/api/connect/approve", wanted, headers={"x-toritsugi": "1"}, cookies=SIGNED_IN)
        self.assertEqual(response.status, 200)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(body["redirect"]).query)
        self.assertEqual((query["state"], query["iss"]), ([state], [BASE]))
        return query["code"][0]

    def token(self, form):
        return self.send("POST", "/oauth/token", urllib.parse.urlencode(form).encode(),
                         headers={"content-type": "application/x-www-form-urlencoded"})

    def connected(self):
        client_id = self.register()
        code = self.approve(client_id)
        response, body = self.token({"grant_type": "authorization_code", "code": code, "client_id": client_id,
                                     "redirect_uri": REDIRECT, "code_verifier": VERIFIER})
        self.assertEqual(response.status, 200)
        return client_id, body

    def rpc(self, access, message):
        return self.send("POST", "/mcp", message, headers={"authorization": f"Bearer {access}",
                                                           "content-type": "application/json"})

    def test_discovery(self):
        response, body = self.send("GET", "/.well-known/oauth-protected-resource")
        self.assertEqual(body["resource"], BASE + "/mcp")
        self.assertEqual(body["authorization_servers"], [BASE])
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")
        _, body = self.send("GET", "/.well-known/oauth-protected-resource/mcp")
        self.assertEqual(body["resource"], BASE + "/mcp")
        _, body = self.send("GET", "/.well-known/oauth-authorization-server")
        self.assertEqual((body["issuer"], body["token_endpoint"]), (BASE, BASE + "/oauth/token"))
        self.assertEqual(body["code_challenge_methods_supported"], ["S256"])
        self.assertTrue(body["authorization_response_iss_parameter_supported"])

    def test_preflight(self):
        response, _ = self.send("OPTIONS", "/mcp")
        self.assertEqual(response.status, 204)
        self.assertIn("Authorization", response.headers["Access-Control-Allow-Headers"])
        response, _ = self.send("OPTIONS", "/api/state")
        self.assertNotEqual(response.status, 204)
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_mcp_without_a_token_points_at_the_metadata(self):
        response, _ = self.send("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(response.status, 401)
        self.assertIn(f'resource_metadata="{BASE}/.well-known/oauth-protected-resource"', response.headers["WWW-Authenticate"])
        self.assertIn('scope="calendar.read"', response.headers["WWW-Authenticate"])
        self.assertEqual(self.rpc("nope", {"jsonrpc": "2.0", "id": 1, "method": "ping"})[0].status, 401)
        self.assertEqual(self.send("GET", "/mcp")[0].status, 405)

    def test_registration_rejects_bad_redirects(self):
        for uri in ("http://evil.example/cb", "https://x.example/cb#frag", "javascript:alert(1)"):
            response, body = self.send("POST", "/oauth/register", {"redirect_uris": [uri]})
            self.assertEqual((response.status, body["error"]), (400, "invalid_redirect_uri"))
        self.register("http://localhost:3334/callback")
        _, body = self.send("POST", "/oauth/register", {"redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"]})
        self.assertEqual(body["client_name"], "chatgpt.com")

    def test_registration_turns_confidential_clients_into_public_ones(self):
        for method in ("client_secret_post", "client_secret_basic"):
            response, body = self.send("POST", "/oauth/register", {"redirect_uris": [REDIRECT], "token_endpoint_auth_method": method})
            self.assertEqual((response.status, body["token_endpoint_auth_method"]), (201, "none"))
            self.assertNotIn("client_secret", body)

    def test_authorize_sends_the_owner_to_the_connect_screen(self):
        client_id = self.register()
        query = {"response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "code_challenge": CHALLENGE,
                 "code_challenge_method": "S256", "state": "s1", "resource": BASE + "/mcp"}
        response, _ = self.send("GET", "/oauth/authorize", query=query)
        self.assertEqual(response.status, 303)
        location = response.headers["Location"]
        self.assertTrue(location.startswith("/#connect?"))
        params = urllib.parse.parse_qs(location.split("?", 1)[1])
        self.assertEqual((params["client_id"], params["state"]), ([client_id], ["s1"]))

        response, _ = self.send("GET", "/oauth/authorize", query={**query, "code_challenge_method": "plain"})
        self.assertTrue(response.headers["Location"].startswith(REDIRECT + "?error=invalid_request"))
        response, _ = self.send("GET", "/oauth/authorize", query={**query, "redirect_uri": "https://evil.example/cb"})
        self.assertEqual(response.status, 400)
        response, _ = self.send("GET", "/oauth/authorize", query={**query, "client_id": client_id[:-2] + "xx"})
        self.assertEqual(response.status, 400)

    def test_connect_screen_needs_the_owner(self):
        client_id = self.register()
        response, _ = self.send("GET", "/api/connect/client", query={"client_id": client_id, "redirect_uri": REDIRECT})
        self.assertEqual(response.status, 401)
        response, body = self.send("GET", "/api/connect/client", query={"client_id": client_id, "redirect_uri": REDIRECT},
                                   cookies=SIGNED_IN)
        self.assertEqual(body, {"client_name": "Claude", "redirect_host": "claude.ai"})
        response, _ = self.send("POST", "/api/connect/approve", {"client_id": client_id}, cookies=SIGNED_IN)
        self.assertEqual(response.status, 403)

    def test_deny(self):
        client_id = self.register()
        _, body = self.send("POST", "/api/connect/deny", {"client_id": client_id, "redirect_uri": REDIRECT, "state": "s"},
                            headers={"x-toritsugi": "1"}, cookies=SIGNED_IN)
        self.assertEqual(body["redirect"], REDIRECT + "?error=access_denied&state=s&iss=" + urllib.parse.quote(BASE, safe=""))

    def test_full_flow_and_mcp(self):
        _, tokens = self.connected()
        self.assertEqual(tokens["token_type"], "Bearer")
        grant = self.store.state["connect"]["grants"][0]
        self.assertNotIn(tokens["access_token"], json.dumps(self.store.state))
        self.assertEqual(self.store.state["activity"][0], {**self.store.state["activity"][0], "kind": "app_connected", "app": "Claude"})

        response, body = self.rpc(tokens["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                                            "params": {"protocolVersion": "2025-06-18"}})
        self.assertEqual(body["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(body["result"]["serverInfo"]["name"], "toritsugi-master")
        self.assertIsNotNone(self.store.state["connect"]["grants"][0]["last_used"])
        response, _ = self.rpc(tokens["access_token"], {"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(response.status, 202)
        _, body = self.rpc(tokens["access_token"], {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual([t["name"] for t in body["result"]["tools"]], ["list_events", "find_free_time", "get_sync_status"])
        _, body = self.rpc(tokens["access_token"], {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                                    "params": {"name": "get_sync_status", "arguments": {}}})
        self.assertFalse(body["result"]["isError"])
        self.assertEqual(len(body["result"]["structuredContent"]["accounts"]), 2)
        response, body = self.send("POST", "/mcp", b"{bad", headers={"authorization": f"Bearer {tokens['access_token']}"})
        self.assertEqual((response.status, body["error"]["code"]), (400, -32700))

        _, view = self.send("GET", "/api/state", cookies=SIGNED_IN)
        self.assertEqual(view["mcp_url"], BASE + "/mcp")
        self.assertEqual(view["apps"][0]["id"], grant["id"])
        self.assertNotIn("access", view["apps"][0])

    def test_codes_are_single_use_and_need_the_verifier(self):
        client_id = self.register()
        code = self.approve(client_id)
        form = {"grant_type": "authorization_code", "code": code, "client_id": client_id, "redirect_uri": REDIRECT,
                "code_verifier": "wrong" * 10}
        response, body = self.token(form)
        self.assertEqual((response.status, body["error"]), (400, "invalid_grant"))
        response, body = self.token({**form, "code_verifier": VERIFIER})
        self.assertEqual((response.status, body["error"]), (400, "invalid_grant"))
        self.assertEqual(self.store.state["connect"]["codes"], [])
        self.assertEqual(self.token({"grant_type": "password"})[1]["error"], "unsupported_grant_type")

    def test_refresh_rotates(self):
        client_id, tokens = self.connected()
        response, fresh = self.token({"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": client_id})
        self.assertEqual(response.status, 200)
        self.assertNotEqual(fresh["access_token"], tokens["access_token"])
        self.assertEqual(self.token({"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]})[1]["error"], "invalid_grant")
        self.assertEqual(self.rpc(tokens["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "ping"})[0].status, 401)
        self.assertEqual(self.rpc(fresh["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "ping"})[0].status, 200)

    def test_revoke_and_disconnect(self):
        _, tokens = self.connected()
        self.send("POST", "/oauth/revoke", urllib.parse.urlencode({"token": tokens["refresh_token"]}).encode())
        self.assertEqual(self.store.state["connect"]["grants"], [])
        self.assertEqual(self.store.state["activity"][0]["kind"], "app_disconnected")
        self.assertEqual(self.rpc(tokens["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "ping"})[0].status, 401)

        _, tokens = self.connected()
        grant_id = self.store.state["connect"]["grants"][0]["id"]
        response, view = self.send("DELETE", f"/api/connect/apps/{grant_id}", headers={"x-toritsugi": "1"}, cookies=SIGNED_IN)
        self.assertEqual((response.status, view["apps"]), (200, []))
        self.assertEqual(self.rpc(tokens["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "ping"})[0].status, 401)
        self.assertEqual(self.send("DELETE", "/api/connect/apps/nope", headers={"x-toritsugi": "1"}, cookies=SIGNED_IN)[0].status, 404)

    def test_access_tokens_expire_and_grants_are_pruned(self):
        _, tokens = self.connected()
        state = self.store.state
        later = datetime.now(timezone.utc) + timedelta(hours=2)
        self.assertIsNone(connect.bearer(state, tokens["access_token"], later))
        connect.prune(state, datetime.now(timezone.utc) + timedelta(days=91))
        self.assertEqual(state["connect"]["grants"], [])


class McpTests(unittest.TestCase):
    def test_protocol(self):
        ctx = mcp.Context(make_state("a@example.com", "b@example.com"))
        self.assertEqual(mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "nope"}, ctx)["error"]["code"], -32601)
        self.assertEqual(mcp.handle([], ctx)["error"]["code"], -32600)
        reply = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}}, ctx)
        self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
        reply = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "missing"}}, ctx)
        self.assertEqual(reply["error"]["code"], -32602)


if __name__ == "__main__":
    unittest.main()
