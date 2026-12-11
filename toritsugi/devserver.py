from __future__ import annotations

import argparse
import os
import sys
import urllib.parse
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .auth import DevAuth
from .store import FileStore
from .webapp import App, Request

ROOT = Path(__file__).resolve().parent.parent


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def respond(self):
            url = urllib.parse.urlsplit(self.path)
            query = {k: v[-1] for k, v in urllib.parse.parse_qs(url.query).items()}
            jar = {name: morsel.value for name, morsel in cookies.SimpleCookie(self.headers.get("Cookie", "")).items()}
            length = int(self.headers.get("Content-Length") or 0)
            headers = {k: v for k, v in self.headers.items()} | {"x-forwarded-proto": "http"}
            response = app.handle(Request(self.command, url.path, query, headers, jar, self.rfile.read(length)))
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            for name, value in response.headers.items():
                if name != "Strict-Transport-Security":
                    self.send_header(name, value)
            for value in response.cookies:
                self.send_header("Set-Cookie", value.replace("; Secure", ""))
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = respond

        def log_message(self, fmt, *args):
            sys.stderr.write("%s %s\n" % (self.command, fmt % args))

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Run the Toritsugi Master web UI locally, signed in as a dev user")
    parser.add_argument("--state", type=Path, default=ROOT / ".local" / "state.json")
    parser.add_argument("--static", type=Path, default=ROOT / "web" / "dist")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        raise SystemExit("The dev server never runs on Lambda")
    app = App(FileStore(args.state), DevAuth(), static_dir=args.static if args.static.exists() else None, dev=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(app)) as server:
        print(f"Toritsugi Master dev server on http://127.0.0.1:{args.port} (state: {args.state})", file=sys.stderr)
        server.serve_forever()


if __name__ == "__main__":
    main()
