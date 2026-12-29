"""Automated pytest suite for NestLedger database, auth, services, and live HTTP REST API."""

from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path

import pytest

from app import create_server
from nestledger.db import init_and_seed
from nestledger.security import create_token, hash_password, verify_password, verify_token
from nestledger.service import BuildingService, ServiceError


@pytest.fixture()
def svc(tmp_path: Path) -> BuildingService:
    db_file = tmp_path / "test_nestledger.db"
    init_and_seed(db_file)
    return BuildingService(db_file)


@pytest.fixture()
def live_api(tmp_path: Path):
    db_file = tmp_path / "api_nestledger.db"
    server = create_server("127.0.0.1", 0, db_file, secret_key="unit-test-secret")
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield ("127.0.0.1", port)
    server.shutdown()
    server.server_close()


def test_security_hashing_and_tokens() -> None:
    h = hash_password("pass1234")
    assert verify_password("pass1234", h)
    assert not verify_password("wrongpass", h)

    token = create_token({"username": "admin", "role": "ADMIN"}, "secret-k")
    decoded = verify_token(token, "secret-k")
    assert decoded is not None and decoded["role"] == "ADMIN"
    assert verify_token(token, "wrong-key") is None


def test_summary_and_invoice_payment(svc: BuildingService) -> None:
    summary = svc.get_summary()
    assert summary["total_units"] == 8
    assert summary["occupied_units"] == 6

    unpaid = next(i for i in svc.list_invoices() if i["status"] == "UNPAID")
    paid = svc.pay_invoice(unpaid["invoice_id"])
    assert paid["status"] == "PAID"
    assert paid["paid_at"] is not None

    with pytest.raises(ServiceError, match="already paid"):
        svc.pay_invoice(unpaid["invoice_id"])


def test_ticket_and_visitor_lifecycle(svc: BuildingService) -> None:
    ticket = svc.create_ticket("A-101", "ELECTRICAL", "HIGH", "Lobby bulb", "Burned out", "resident")
    updated = svc.update_ticket_status(ticket["ticket_id"], "RESOLVED", "Sajid Mia")
    assert updated["status"] == "RESOLVED"
    assert updated["assigned_to"] == "Sajid Mia"

    vpass = svc.create_visitor_pass("A-101", "Rafi", "Delivery", "2026-12-30")
    checked_in = svc.transition_visitor(vpass["pass_id"], "checkin")
    assert checked_in["status"] == "CHECKED_IN"
    with pytest.raises(ServiceError):
        svc.transition_visitor(vpass["pass_id"], "checkin")
    checked_out = svc.transition_visitor(vpass["pass_id"], "checkout")
    assert checked_out["status"] == "CHECKED_OUT"


def test_facility_double_booking_prevented(svc: BuildingService) -> None:
    svc.create_booking("GYM", "A-102", "2027-02-01", "EVENING")
    with pytest.raises(ServiceError, match="already booked"):
        svc.create_booking("GYM", "A-201", "2027-02-01", "EVENING")


def test_live_http_api_endpoints(live_api) -> None:
    host, port = live_api

    def req(method: str, path: str, payload: dict | None = None, headers: dict | None = None):
        conn = http.client.HTTPConnection(host, port, timeout=5)
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        hdrs = {"Content-Type": "application/json", **(headers or {})}
        conn.request(method, path, body=body, headers=hdrs)
        res = conn.getresponse()
        raw = res.read().decode("utf-8")
        conn.close()
        return res.status, json.loads(raw)

    code, health = req("GET", "/api/health")
    assert code == 200 and health["status"] == "ok"

    code, login = req("POST", "/api/auth/login", {"username": "admin", "password": "admin123"})
    assert code == 200 and "token" in login

    code, bad_login = req("POST", "/api/auth/login", {"username": "admin", "password": "wrong"})
    assert code == 401

    auth_hdr = {"Authorization": f"Bearer {login['token']}"}
    code, notice = req(
        "POST", "/api/notices",
        {"title": "Fire Drill", "body": "Saturday 10 AM", "audience": "ALL", "pinned": True},
        headers=auth_hdr,
    )
    assert code == 201 and notice["author_name"] == "Tariq Mahmud"
