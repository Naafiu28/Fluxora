"""Zero-dependency HTTP REST API & static SPA server for NestLedger."""

from __future__ import annotations

import json
import mimetypes
import os
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from nestledger.db import DEFAULT_DB, init_and_seed
from nestledger.security import create_token, verify_token
from nestledger.service import BuildingService, ServiceError

WEB_DIR = Path(__file__).resolve().parent / "web"


def create_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    db_path: Path | str = DEFAULT_DB,
    secret_key: str | None = None,
) -> ThreadingHTTPServer:
    init_and_seed(db_path)
    service = BuildingService(db_path)
    secret = secret_key or os.getenv("NESTLEDGER_SECRET_KEY", "dev-local-nestledger-secret-change-in-prod")

    class NestLedgerHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return  # Keep console/test logs clean

        def _send_json(self, status: int, data: Any) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _current_user(self) -> dict[str, Any] | None:
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                return verify_token(auth[7:].strip(), secret)
            return None

        def _serve_static(self, rel_path: str) -> None:
            clean = "index.html" if rel_path in ("", "/") else rel_path.lstrip("/")
            target = (WEB_DIR / clean).resolve()
            if not str(target).startswith(str(WEB_DIR.resolve())) or not target.is_file():
                target = WEB_DIR / "index.html"
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if not path.startswith("/api/"):
                self._serve_static(path)
                return

            routes = {
                "/api/health": lambda: {"status": "ok"},
                "/api/summary": service.get_summary,
                "/api/units": service.list_units,
                "/api/invoices": service.list_invoices,
                "/api/tickets": service.list_tickets,
                "/api/visitors": service.list_visitors,
                "/api/bookings": service.list_bookings,
                "/api/notices": service.list_notices,
            }
            if path in routes:
                self._send_json(HTTPStatus.OK, routes[path]())
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint: {path}"})

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            try:
                body = self._read_json()

                if path == "/api/auth/login":
                    user = service.authenticate(body.get("username", ""), body.get("password", ""))
                    if not user:
                        self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid username or password."})
                        return
                    token = create_token(user, secret)
                    self._send_json(HTTPStatus.OK, {"token": token, "user": user})
                    return

                user = self._current_user()
                actor_name = user["full_name"] if user else "Demo Guest"

                if m := re.fullmatch(r"/api/invoices/(\d+)/pay", path):
                    self._send_json(HTTPStatus.OK, service.pay_invoice(int(m.group(1))))
                    return

                if path == "/api/tickets":
                    ticket = service.create_ticket(
                        body.get("unit_code", "A-101"),
                        body.get("category", "OTHER"),
                        body.get("priority", "MEDIUM"),
                        body.get("title", ""),
                        body.get("description", ""),
                        user["username"] if user else "resident",
                    )
                    self._send_json(HTTPStatus.CREATED, ticket)
                    return

                if m := re.fullmatch(r"/api/tickets/(\d+)/status", path):
                    ticket = service.update_ticket_status(
                        int(m.group(1)),
                        body.get("status", "IN_PROGRESS"),
                        body.get("assigned_to"),
                    )
                    self._send_json(HTTPStatus.OK, ticket)
                    return

                if path == "/api/visitors":
                    vpass = service.create_visitor_pass(
                        body.get("unit_code", "A-101"),
                        body.get("visitor_name", ""),
                        body.get("purpose", "Guest Visit"),
                        body.get("expected_date", "2026-12-30"),
                    )
                    self._send_json(HTTPStatus.CREATED, vpass)
                    return

                if m := re.fullmatch(r"/api/visitors/(\d+)/(checkin|checkout)", path):
                    self._send_json(HTTPStatus.OK, service.transition_visitor(int(m.group(1)), m.group(2)))
                    return

                if path == "/api/bookings":
                    booking = service.create_booking(
                        body.get("facility_name", "ROOFTOP_HALL"),
                        body.get("unit_code", "A-101"),
                        body.get("booked_date", "2027-01-05"),
                        body.get("time_slot", "EVENING"),
                    )
                    self._send_json(HTTPStatus.CREATED, booking)
                    return

                if path == "/api/notices":
                    notice = service.create_notice(
                        body.get("title", ""),
                        body.get("body", ""),
                        body.get("audience", "ALL"),
                        actor_name,
                        bool(body.get("pinned", False)),
                    )
                    self._send_json(HTTPStatus.CREATED, notice)
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint: {path}"})
            except ServiceError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Malformed JSON payload."})

    return ThreadingHTTPServer((host, port), NestLedgerHandler)


def main() -> None:
    host = os.getenv("NESTLEDGER_HOST", "127.0.0.1")
    port = int(os.getenv("NESTLEDGER_PORT", "8080"))
    db_path = os.getenv("NESTLEDGER_DB_PATH", str(DEFAULT_DB))
    server = create_server(host, port, db_path)
    print(f"NestLedger running at http://{host}:{port}  (DB: {db_path})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NestLedger.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
