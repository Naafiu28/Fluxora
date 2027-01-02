"""Server tests. tests/contract.json is also run against the browser demo, see tests/demo.test.mjs."""

from __future__ import annotations

import http.client
import json
import re
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pytest

import app as app_module
from app import create_server, load_env
from fluxora import security
from fluxora.db import connect, init_db
from fluxora.security import create_token, hash_password, verify_password, verify_token

ROOT = Path(__file__).resolve().parents[1]
security._ITERATIONS = 1_000  # keeps the tests quick; the app uses the real number
CONTRACT = json.loads((ROOT / "tests/contract.json").read_text(encoding="utf-8"))
PASSWORDS = {u["username"]: u["password"] for u in json.loads((ROOT / "fluxora/demo_data.json").read_text(encoding="utf-8"))["users"]}


class Client:
    def __init__(self, port: int) -> None:
        self.port, self.tokens = port, {"forged": create_token({"uid": 1}, "dev-local-fluxora-secret-change-in-prod")}

    def raw(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body, headers or {})
            res = conn.getresponse()
            return res.status, res.read(), dict(res.getheaders())
        finally:
            conn.close()

    def call(self, who: str | None, method: str, path: str, body: dict | None = None):
        if who and who not in self.tokens:
            self.tokens[who] = self.call(None, "POST", "/api/auth/login", {"username": who, "password": PASSWORDS[who]})[1]["token"]
        headers = {"Authorization": f"Bearer {self.tokens[who]}"} if who else {}
        status, raw, _ = self.raw(method, path, json.dumps(body).encode() if body is not None else None, headers)
        return status, json.loads(raw)


@pytest.fixture()
def client(tmp_path: Path):
    server = create_server("127.0.0.1", 0, tmp_path / "t.db")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Client(server.server_address[1])
    server.shutdown()
    server.server_close()


def days(value):
    return (date.today() + timedelta(days=int(value[1:]))).isoformat() if isinstance(value, str) and re.fullmatch(r"@-?\d+", value) else value


def test_contract(client: Client) -> None:
    for step in CONTRACT:
        method, path = step["do"].split(" ")
        body = {k: days(v) for k, v in step["body"].items()} if "body" in step else ({} if method == "POST" else None)
        status, data = client.call(step["as"], method, path, body)
        assert status == step["want"], f"{step['say']}: got {status} {data}"
        if "count" in step:
            assert len(data) == step["count"], step["say"]
        for row in data if "every" in step else []:
            assert row.items() >= step["every"].items(), step["say"]
        for key in step.get("all", {}):
            assert all(isinstance(row[key], (int, float)) for row in data), step["say"]
        if "find" in step:
            data = next(r for r in data if r.items() >= step["find"].items())
        for key, value in step.get("has", {}).items():
            assert data[key] == value, f"{step['say']}: {key} is {data[key]!r}"
        for key, pattern in step.get("match", {}).items():
            assert re.search(pattern, data[key]), step["say"]


def test_bad_requests_always_get_an_answer(client: Client) -> None:
    client.call("admin", "GET", "/api/me")
    auth = {"Authorization": f"Bearer {client.tokens['admin']}"}
    for body in (b"[1]", b"{", b"\xff", b'"text"'):
        assert client.raw("POST", "/api/tickets", body, auth)[0] == 400
    assert client.raw("POST", "/api/tickets", b"x" * 70_000, auth)[0] == 413


def test_password_guessing_is_slowed_down(client: Client) -> None:
    guess = {"username": "admin", "password": "nope"}
    assert [client.call(None, "POST", "/api/auth/login", guess)[0] for _ in range(9)] == [401] * 8 + [429]
    assert client.call("resident", "GET", "/api/me")[0] == 200  # other people are not locked out


def test_a_token_stops_working_when_the_account_goes(client: Client, tmp_path: Path) -> None:
    assert client.call("staff", "GET", "/api/me")[0] == 200
    with connect(tmp_path / "t.db") as conn:
        conn.execute("DELETE FROM users WHERE username = 'staff'")
    assert client.call("staff", "GET", "/api/me")[0] == 401


def test_two_people_cannot_get_the_same_slot(client: Client) -> None:
    client.call("admin", "GET", "/api/me")
    want = {"facility_name": "GYM", "booked_date": days("@7"), "time_slot": "EVENING", "unit_code": "A-102"}
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: client.call("admin", "POST", "/api/bookings", want)[0], range(8)))
    assert sorted(codes) == [201] + [409] * 7


def test_static_files(client: Client) -> None:
    status, body, headers = client.raw("GET", "/")
    assert status == 200 and b"Fluxora" in body and "default-src 'self'" in headers["Content-Security-Policy"]
    for path in ("/../app.py", "/%2e%2e/app.py", "/..%2f..%2fetc/passwd", "/missing.js"):
        assert client.raw("GET", path)[0] == 404


def test_hashing_and_tokens() -> None:
    stored = hash_password("pass1234")
    assert verify_password("pass1234", stored) and not verify_password("wrong", stored) and not verify_password("x", "junk")
    token = create_token({"uid": 1}, "k")
    assert verify_token(token, "k")["uid"] == 1 and verify_token(token, "other") is None
    assert verify_token(create_token({"uid": 1}, "k", ttl_seconds=-1), "k") is None


def test_old_databases_are_upgraded(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE units (
            unit_id INTEGER PRIMARY KEY,
            unit_code TEXT NOT NULL UNIQUE,
            floor_no INT,
            area_sqft INT,
            monthly_fee REAL,
            occupancy TEXT,
            resident_name TEXT,
            parking_slot TEXT
        );
        CREATE TABLE invoices (invoice_id INTEGER PRIMARY KEY, unit_code TEXT, billing_month TEXT, category TEXT, amount REAL, status TEXT, due_date TEXT, paid_at TEXT);
        CREATE TABLE visitor_passes (
            pass_id INTEGER PRIMARY KEY,
            pass_code TEXT UNIQUE,
            unit_code TEXT,
            visitor_name TEXT,
            purpose TEXT,
            expected_date TEXT,
            status TEXT,
            checked_in_at TEXT,
            checked_out_at TEXT
        );
        CREATE TABLE facility_bookings (
            booking_id INTEGER PRIMARY KEY,
            facility_name TEXT,
            unit_code TEXT,
            booked_date TEXT,
            time_slot TEXT,
            status TEXT,
            created_at TEXT,
            UNIQUE (facility_name, booked_date, time_slot)
        );
        INSERT INTO units VALUES (1, 'A-101', 1, 1, 1, 'OCCUPIED', '', '');
        INSERT INTO visitor_passes (pass_code, unit_code, visitor_name, purpose, expected_date, status) VALUES ('NL-1042', 'A-101', 'a', 'b', '2026-12-29', 'EXPECTED');
        INSERT INTO facility_bookings VALUES (1, 'GYM', 'A-101', '2027-02-01', 'EVENING', 'CANCELLED', 'now');
        """
    )
    db.close()
    init_db(path)
    with connect(path) as conn:
        assert conn.execute("SELECT pass_code FROM visitor_passes").fetchone()[0] == "FX-1042"
        conn.execute("INSERT INTO facility_bookings (facility_name, unit_code, booked_date, time_slot) VALUES ('GYM', 'A-101', '2027-02-01', 'EVENING')")
    init_db(path)  # running it again changes nothing
    with connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM facility_bookings").fetchone()[0] == 2


def test_env_file_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLUXORA_HOST", "real")
    monkeypatch.delenv("FLUXORA_PORT", raising=False)
    (tmp_path / ".env").write_text('# note\nFLUXORA_HOST=file\nFLUXORA_PORT="9001"\n')
    load_env(tmp_path / ".env")
    assert (app_module.os.environ["FLUXORA_HOST"], app_module.os.environ.pop("FLUXORA_PORT")) == ("real", "9001")
