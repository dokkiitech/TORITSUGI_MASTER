from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import urllib.parse
from datetime import datetime, timedelta

from .state import log, now_iso

SCOPE = "calendar.read"
CODE_TTL = timedelta(minutes=10)
ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=90)
USED_EVERY = timedelta(hours=1)
MAX_GRANTS = 20
MAX_REDIRECTS = 5


class OAuthError(Exception):
    def __init__(self, code, description="", status=400):
        super().__init__(code)
        self.code, self.description, self.status = code, description or code, status


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def ensure_key(state):
    connect = state["connect"]
    if not connect.get("key"):
        connect["key"] = secrets.token_hex(32)
    return connect["key"]


def sign(key, payload):
    return b64(hmac.new(bytes.fromhex(key), payload.encode(), hashlib.sha256).digest()[:18])


def check_redirect(uri):
    if not isinstance(uri, str) or len(uri) > 500:
        return False
    parts = urllib.parse.urlsplit(uri)
    if parts.fragment or not parts.netloc:
        return False
    if parts.scheme == "https":
        return True
    return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")


def register(key, data):
    uris = data.get("redirect_uris")
    if not isinstance(uris, list) or not uris or len(uris) > MAX_REDIRECTS or not all(map(check_redirect, uris)):
        raise OAuthError("invalid_redirect_uri", "redirect_uris must be https (or http on localhost)")
    method = data.get("token_endpoint_auth_method", "none")
    if method != "none":
        raise OAuthError("invalid_client_metadata", "Only public clients (token_endpoint_auth_method none) are supported")
    name = data.get("client_name")
    name = " ".join(name.split())[:60] if isinstance(name, str) and name.strip() else urllib.parse.urlsplit(uris[0]).netloc
    payload = b64(json.dumps({"n": name, "r": uris}, separators=(",", ":"), ensure_ascii=False).encode())
    return {
        "client_id": f"{payload}.{sign(key, payload)}",
        "client_name": name,
        "redirect_uris": uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "scope": SCOPE,
    }


def client(key, client_id, redirect_uri=None):
    payload, _, mac = (client_id or "").rpartition(".")
    if not key or not payload or not hmac.compare_digest(sign(key, payload), mac):
        raise OAuthError("invalid_client", "Unknown client")
    try:
        data = json.loads(unb64(payload))
    except ValueError:
        raise OAuthError("invalid_client", "Unknown client") from None
    if redirect_uri is not None and redirect_uri not in data["r"]:
        raise OAuthError("invalid_redirect_uri", "redirect_uri is not registered for this client")
    return {"client_id": client_id, "name": data["n"], "redirect_uris": data["r"]}


def describe(key, client_id, redirect_uri):
    found = client(key, client_id, redirect_uri)
    return {"client_name": found["name"], "redirect_host": urllib.parse.urlsplit(redirect_uri).netloc}


def with_query(uri, **params):
    parts = urllib.parse.urlsplit(uri)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    query += [(k, v) for k, v in params.items() if v is not None]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def authorization(key, query, issuer):
    found = client(key, query.get("client_id"), query.get("redirect_uri"))
    request = {name: query.get(name) for name in ("client_id", "redirect_uri", "code_challenge", "state", "scope", "resource")}
    if query.get("response_type") != "code":
        return None, with_query(request["redirect_uri"], error="unsupported_response_type", state=request["state"], iss=issuer)
    if query.get("code_challenge_method") != "S256" or not request["code_challenge"]:
        return None, with_query(request["redirect_uri"], error="invalid_request",
                                error_description="PKCE with S256 is required", state=request["state"], iss=issuer)
    return {**request, "client_name": found["name"]}, None


def prune(state, now):
    connect = state["connect"]
    connect["codes"] = [c for c in connect["codes"] if datetime.fromisoformat(c["expires"]) > now]
    connect["grants"] = [g for g in connect["grants"] if datetime.fromisoformat(g["refresh_expires"]) > now]


def issue_code(state, request, now, issuer):
    client(state["connect"].get("key"), request.get("client_id"), request.get("redirect_uri"))
    if not request.get("code_challenge"):
        raise OAuthError("invalid_request", "code_challenge is required")
    prune(state, now)
    code = secrets.token_urlsafe(32)
    state["connect"]["codes"].append({
        "hash": digest(code), "client_id": request["client_id"], "redirect_uri": request["redirect_uri"],
        "challenge": request["code_challenge"], "resource": request.get("resource"),
        "expires": now_iso(now + CODE_TTL),
    })
    return with_query(request["redirect_uri"], code=code, state=request.get("state"), iss=issuer)


def denied(state, request, issuer):
    client(state["connect"].get("key"), request.get("client_id"), request.get("redirect_uri"))
    return with_query(request["redirect_uri"], error="access_denied", state=request.get("state"), iss=issuer)


def tokens(grant, now):
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    grant.update(access=digest(access), access_expires=now_iso(now + ACCESS_TTL),
                 refresh=digest(refresh), refresh_expires=now_iso(now + REFRESH_TTL))
    return {"access_token": access, "token_type": "Bearer", "expires_in": int(ACCESS_TTL.total_seconds()),
            "refresh_token": refresh, "scope": SCOPE}


def exchange(state, form, now):
    grant_type = form.get("grant_type")
    connect = state["connect"]
    prune(state, now)
    if grant_type == "authorization_code":
        code = connect_code(connect, form.get("code"))
        if code is None:
            raise OAuthError("invalid_grant", "The code is invalid or expired")
        connect["codes"].remove(code)
        if form.get("client_id") != code["client_id"] or form.get("redirect_uri") != code["redirect_uri"]:
            raise OAuthError("invalid_grant", "client_id or redirect_uri does not match")
        verifier = form.get("code_verifier") or ""
        if not hmac.compare_digest(b64(hashlib.sha256(verifier.encode()).digest()), code["challenge"]):
            raise OAuthError("invalid_grant", "code_verifier does not match")
        found = client(connect.get("key"), code["client_id"])
        grant = {"id": secrets.token_hex(8), "client_id": code["client_id"], "client_name": found["name"],
                 "redirect_host": urllib.parse.urlsplit(code["redirect_uri"]).netloc,
                 "created_at": now_iso(now), "last_used": None}
        result = tokens(grant, now)
        connect["grants"].append(grant)
        connect["grants"].sort(key=lambda g: g.get("last_used") or g["created_at"], reverse=True)
        del connect["grants"][MAX_GRANTS:]
        log(state, "app_connected", now, app=found["name"])
        return result
    if grant_type == "refresh_token":
        grant = find(connect, "refresh", form.get("refresh_token"))
        if grant is None or (form.get("client_id") and form.get("client_id") != grant["client_id"]):
            raise OAuthError("invalid_grant", "The refresh token is invalid or expired")
        return tokens(grant, now)
    raise OAuthError("unsupported_grant_type")


def connect_code(connect, code):
    if not code:
        return None
    hashed = digest(code)
    return next((c for c in connect["codes"] if hmac.compare_digest(c["hash"], hashed)), None)


def find(connect, kind, token):
    if not token:
        return None
    hashed = digest(token)
    return next((g for g in connect["grants"] if hmac.compare_digest(g.get(kind) or "", hashed)), None)


def bearer(state, token, now):
    grant = find(state["connect"], "access", token)
    if grant is None or datetime.fromisoformat(grant["access_expires"]) <= now:
        return None
    return grant


def needs_touch(grant, now):
    used = grant.get("last_used")
    return not used or datetime.fromisoformat(used) <= now - USED_EVERY


def revoke(state, token):
    connect = state["connect"]
    grant = find(connect, "refresh", token) or find(connect, "access", token)
    if grant:
        connect["grants"].remove(grant)
        log(state, "app_disconnected", app=grant["client_name"])
    return grant is not None


def remove(state, grant_id):
    connect = state["connect"]
    grant = next((g for g in connect["grants"] if g["id"] == grant_id), None)
    if grant is None:
        return False
    connect["grants"].remove(grant)
    log(state, "app_disconnected", app=grant["client_name"])
    return True


def server_metadata(base):
    return {
        "issuer": base,
        "authorization_endpoint": base + "/oauth/authorize",
        "token_endpoint": base + "/oauth/token",
        "registration_endpoint": base + "/oauth/register",
        "revocation_endpoint": base + "/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": [SCOPE],
        "authorization_response_iss_parameter_supported": True,
    }


def resource_metadata(base):
    return {
        "resource": base + "/mcp",
        "authorization_servers": [base],
        "bearer_methods_supported": ["header"],
        "scopes_supported": [SCOPE],
        "resource_name": "Toritsugi Master",
    }

