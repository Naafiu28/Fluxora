"""Fluxora web server: JSON API plus the single-page app, on the Python standard library only."""

from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import sys
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from fluxora.db import DEFAULT_DB, add_user, connect, init_and_seed, init_db
from fluxora.security import create_token, verify_token
from fluxora.service import BuildingService, ServiceError

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
MAX_BODY = 64 * 1024
PLACEHOLDER_SECRET = "replace-with-a-long-random-secret"
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


def load_env(path: Path = ROOT / ".env") -> None:
    """Read KEY=value lines from .env. Real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, eq, value = line.partition("=")
        if eq and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


class LoginLimiter:
    """Slows down password guessing: 8 wrong tries per name and address in 5 minutes."""

    def __init__(self, tries: int = 8, window: float = 300) -> None:
        self.tries, self.window, self.misses = tries, window, {}

    def blocked(self, key: tuple[str, str]) -> bool:
        recent = [t for t in self.misses.get(key, []) if time.monotonic() - t < self.window]
        self.misses[key] = recent
        if not recent:
            self.misses.pop(key)
        return len(recent) >= self.tries

    def miss(self, key: tuple[str, str]) -> None:
        self.misses.setdefault(key, []).append(time.monotonic())


def create_server(host: str = "127.0.0.1", port: int = 8080, db_path: Path | str = DEFAULT_DB, secret_key: str | None = None, demo: bool = True) -> ThreadingHTTPServer:
    (init_and_seed if demo else init_db)(db_path)
    svc = BuildingService(db_path)
    secret = secret_key or secrets.token_hex(32)
    limiter = LoginLimiter()

    Handler_t = Callable[..., Any]
    routes: list[tuple[str, re.Pattern[str], int, Handler_t]] = [
        ("GET", re.compile(r"/api/me"), 200, lambda u, b: u),
        ("GET", re.compile(r"/api/summary"), 200, lambda u, b: svc.get_summary(u)),
        ("GET", re.compile(r"/api/units"), 200, lambda u, b: svc.list_units(u)),
        ("GET", re.compile(r"/api/invoices"), 200, lambda u, b: svc.list_invoices(u)),
        ("POST", re.compile(r"/api/invoices/(\d{1,15})/pay"), 200, lambda u, b, i: svc.pay_invoice(u, int(i))),
        ("GET", re.compile(r"/api/tickets"), 200, lambda u, b: svc.list_tickets(u)),
        ("POST", re.compile(r"/api/tickets"), 201, svc.create_ticket),
        ("POST", re.compile(r"/api/tickets/(\d{1,15})/status"), 200, lambda u, b, i: svc.update_ticket_status(u, int(i), b)),
        ("GET", re.compile(r"/api/visitors"), 200, lambda u, b: svc.list_visitors(u)),
        ("POST", re.compile(r"/api/visitors"), 201, svc.create_visitor_pass),
        ("POST", re.compile(r"/api/visitors/(\d{1,15})/(checkin|checkout|cancel)"), 200, lambda u, b, i, a: svc.transition_visitor(u, int(i), a)),
        ("GET", re.compile(r"/api/bookings"), 200, lambda u, b: svc.list_bookings(u)),
        ("POST", re.compile(r"/api/bookings"), 201, svc.create_booking),
        ("POST", re.compile(r"/api/bookings/(\d{1,15})/cancel"), 200, lambda u, b, i: svc.cancel_booking(u, int(i))),
        ("GET", re.compile(r"/api/notices"), 200, lambda u, b: svc.list_notices(u)),
        ("POST", re.compile(r"/api/notices"), 201, svc.create_notice),
    ]

    class FluxoraHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "Fluxora"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send(self, status: int, body: bytes, kind: str, cache: str) -> None:
            self.send_response(status)
            for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": cache, **SECURITY_HEADERS}.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, data: Any) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", "no-store")

        def _body(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ServiceError("Bad Content-Length header.") from None
            if length < 0 or length > MAX_BODY:
                self.close_connection = True  # the unread body must not be parsed as the next request
                raise ServiceError("The request is too large.", 413)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw)
            except ValueError:
                raise ServiceError("The request is not valid JSON.") from None
            if not isinstance(data, dict):
                raise ServiceError("The request must be a JSON object.")
            return data

        def _login(self, body: dict[str, Any]) -> None:
            key = (str(body.get("username", "")).strip().lower()[:60], self.client_address[0])
            if limiter.blocked(key):
                raise ServiceError("Too many wrong passwords. Try again in five minutes.", 429)
            user = svc.authenticate(body.get("username"), body.get("password"))
            if not user:
                limiter.miss(key)
                raise ServiceError("Wrong username or password.", 401)
            self._json(200, {"token": create_token({"uid": user["user_id"]}, secret), "user": user})

        def _api(self, path: str) -> None:
            body = self._body() if self.command == "POST" else {}
            if path == "/api/health" and self.command in ("GET", "HEAD"):
                return self._json(200, {"status": "ok", "demo": demo})
            if path == "/api/auth/login" and self.command == "POST":
                return self._login(body)
            hits = [(m, rx.fullmatch(path), code, fn) for m, rx, code, fn in routes]
            hits = [h for h in hits if h[1]]
            if not hits:
                raise ServiceError("Not found.", 404)
            for method, match, code, fn in hits:
                if method == ("GET" if self.command == "HEAD" else self.command):
                    scheme, _, token = self.headers.get("Authorization", "").partition(" ")
                    claims = verify_token(token.strip(), secret) if scheme.lower() == "bearer" else None
                    user = svc.user(claims.get("uid")) if claims else None
                    if not user:
                        raise ServiceError("Sign in first.", 401)
                    return self._json(code, fn(user, body, *match.groups()))
            raise ServiceError("Method not allowed.", 405)

        def _static(self, path: str) -> None:
            rel = unquote(path).lstrip("/") or "index.html"
            target = (WEB_DIR / rel).resolve()
            if not target.is_relative_to(WEB_DIR) or not target.is_file():
                return self._send(404, b"Not found", "text/plain; charset=utf-8", "no-store")
            kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if kind.startswith("text/") or kind in ("application/javascript", "application/json", "image/svg+xml"):
                kind += "; charset=utf-8"
            self._send(200, target.read_bytes(), kind, "no-cache")

        def _handle(self) -> None:
            path = urlsplit(self.path).path
            try:
                if path.startswith("/api/"):
                    self._api(path)
                elif self.command in ("GET", "HEAD"):
                    self._static(path)
                else:
                    raise ServiceError("Method not allowed.", 405)
            except ServiceError as exc:
                self._json(exc.status, {"error": str(exc)})
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True
            # A request handler of last resort: anything that reaches here has
            # to become a 500, because dropping the connection would leave the
            # browser hanging. This is the one place a bare catch is right.
            except Exception as exc:
                print(f"{self.command} {path} failed: {exc!r}", file=sys.stderr)
                self._json(500, {"error": "Something went wrong on the server."})

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

    server = ThreadingHTTPServer((host, port), FluxoraHandler)
    server.daemon_threads = True
    return server


def main() -> None:
    load_env()
    host, port = os.getenv("FLUXORA_HOST", "127.0.0.1"), int(os.getenv("PORT") or os.getenv("FLUXORA_PORT") or "8080")
    db_path = os.getenv("FLUXORA_DB_PATH") or str(DEFAULT_DB)
    demo = os.getenv("FLUXORA_DEMO", "1") != "0"
    secret = os.getenv("FLUXORA_SECRET_KEY", "")
    if secret in ("", PLACEHOLDER_SECRET):
        secret = ""
        print("FLUXORA_SECRET_KEY is not set: using a random key, so everyone signs in again after a restart.")
    server = create_server(host, port, db_path, secret, demo)
    if not demo:
        with connect(db_path) as conn:
            if not conn.execute("SELECT 1 FROM users").fetchone():
                password = os.getenv("FLUXORA_ADMIN_PASSWORD") or secrets.token_urlsafe(12)
                add_user(conn, "admin", password, "Building admin", "ADMIN")
                print("Created the user 'admin'" + ("." if os.getenv("FLUXORA_ADMIN_PASSWORD") else f" with password {password} (shown once)."))
    print(f"Fluxora is running at http://{host}:{server.server_address[1]}  (database: {db_path})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
