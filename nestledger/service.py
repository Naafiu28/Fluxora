"""Business logic layer for NestLedger urban residential management."""

from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from nestledger.db import DEFAULT_DB, connect
from nestledger.security import verify_password


class ServiceError(Exception):
    """Domain validation or state-transition error."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class BuildingService:
    def __init__(self, db_path: Path | str = DEFAULT_DB) -> None:
        self.db_path = Path(db_path)

    def _conn(self) -> sqlite3.Connection:
        return connect(self.db_path)

    def authenticate(self, username: str, password: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT user_id, username, full_name, email, role, unit_code, password_hash FROM users WHERE username = ?",
                (username.strip().lower(),),
            ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        return {k: row[k] for k in ("user_id", "username", "full_name", "email", "role", "unit_code")}

    def get_summary(self) -> dict[str, Any]:
        with self._conn() as conn:
            total_units = conn.execute("SELECT COUNT(*) FROM units").fetchone()[0]
            occupied_units = conn.execute("SELECT COUNT(*) FROM units WHERE occupancy = 'OCCUPIED'").fetchone()[0]
            collected = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM invoices WHERE status = 'PAID'").fetchone()[0]
            pending = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM invoices WHERE status IN ('UNPAID', 'OVERDUE')").fetchone()[0]
            open_tickets = conn.execute("SELECT COUNT(*) FROM maintenance_tickets WHERE status IN ('OPEN', 'IN_PROGRESS')").fetchone()[0]
            expected_visitors = conn.execute("SELECT COUNT(*) FROM visitor_passes WHERE status = 'EXPECTED'").fetchone()[0]
            active_bookings = conn.execute("SELECT COUNT(*) FROM facility_bookings WHERE status = 'CONFIRMED'").fetchone()[0]
        return {
            "total_units": total_units,
            "occupied_units": occupied_units,
            "occupancy_pct": round((occupied_units / total_units * 100.0) if total_units else 0.0, 1),
            "collected_revenue": round(float(collected), 2),
            "pending_dues": round(float(pending), 2),
            "open_tickets": open_tickets,
            "expected_visitors": expected_visitors,
            "active_bookings": active_bookings,
        }

    def list_units(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM units ORDER BY floor_no, unit_code").fetchall()]

    def list_invoices(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM invoices ORDER BY invoice_id DESC").fetchall()]

    def pay_invoice(self, invoice_id: int) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone()
            if not row:
                raise ServiceError(f"Invoice #{invoice_id} not found.")
            if row["status"] == "PAID":
                raise ServiceError(f"Invoice #{invoice_id} is already paid.")
            now = _now_iso()
            conn.execute("UPDATE invoices SET status = 'PAID', paid_at = ? WHERE invoice_id = ?", (now, invoice_id))
            conn.commit()
            return dict(conn.execute("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone())

    def list_tickets(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM maintenance_tickets ORDER BY ticket_id DESC").fetchall()]

    def create_ticket(
        self, unit_code: str, category: str, priority: str, title: str, description: str, created_by: str
    ) -> dict[str, Any]:
        if not title.strip():
            raise ServiceError("Ticket title is required.")
        try:
            with self._conn() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO maintenance_tickets (unit_code, category, priority, title, description, created_by)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (unit_code.strip().upper(), category.strip().upper(), priority.strip().upper(), title.strip(), description.strip(), created_by),
                )
                conn.commit()
                return dict(conn.execute("SELECT * FROM maintenance_tickets WHERE ticket_id = ?", (cur.lastrowid,)).fetchone())
        except sqlite3.IntegrityError as exc:
            raise ServiceError(f"Invalid ticket data: {exc}") from exc

    def update_ticket_status(self, ticket_id: int, status: str, assigned_to: str | None = None) -> dict[str, Any]:
        status_norm = status.strip().upper()
        try:
            with self._conn() as conn:
                if assigned_to is not None:
                    cur = conn.execute(
                        "UPDATE maintenance_tickets SET status = ?, assigned_to = ?, updated_at = ? WHERE ticket_id = ?",
                        (status_norm, assigned_to.strip() or "Unassigned", _now_iso(), ticket_id),
                    )
                else:
                    cur = conn.execute(
                        "UPDATE maintenance_tickets SET status = ?, updated_at = ? WHERE ticket_id = ?",
                        (status_norm, _now_iso(), ticket_id),
                    )
                if cur.rowcount == 0:
                    raise ServiceError(f"Ticket #{ticket_id} not found.")
                conn.commit()
                return dict(conn.execute("SELECT * FROM maintenance_tickets WHERE ticket_id = ?", (ticket_id,)).fetchone())
        except sqlite3.IntegrityError as exc:
            raise ServiceError(f"Invalid ticket status: {exc}") from exc

    def list_visitors(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM visitor_passes ORDER BY pass_id DESC").fetchall()]

    def create_visitor_pass(self, unit_code: str, visitor_name: str, purpose: str, expected_date: str) -> dict[str, Any]:
        if not visitor_name.strip():
            raise ServiceError("Visitor name is required.")
        pass_code = "NL-" + secrets.token_hex(2).upper()
        try:
            with self._conn() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO visitor_passes (pass_code, unit_code, visitor_name, purpose, expected_date)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (pass_code, unit_code.strip().upper(), visitor_name.strip(), purpose.strip(), expected_date.strip()),
                )
                conn.commit()
                return dict(conn.execute("SELECT * FROM visitor_passes WHERE pass_id = ?", (cur.lastrowid,)).fetchone())
        except sqlite3.IntegrityError as exc:
            raise ServiceError(f"Invalid visitor pass: {exc}") from exc

    def transition_visitor(self, pass_id: int, action: str) -> dict[str, Any]:
        act = action.strip().lower()
        now = _now_iso()
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM visitor_passes WHERE pass_id = ?", (pass_id,)).fetchone()
            if not row:
                raise ServiceError(f"Visitor pass #{pass_id} not found.")
            if act == "checkin":
                if row["status"] != "EXPECTED":
                    raise ServiceError("Only EXPECTED passes can be checked in.")
                conn.execute("UPDATE visitor_passes SET status = 'CHECKED_IN', checked_in_at = ? WHERE pass_id = ?", (now, pass_id))
            elif act == "checkout":
                if row["status"] != "CHECKED_IN":
                    raise ServiceError("Only CHECKED_IN visitors can be checked out.")
                conn.execute("UPDATE visitor_passes SET status = 'CHECKED_OUT', checked_out_at = ? WHERE pass_id = ?", (now, pass_id))
            else:
                raise ServiceError(f"Unknown visitor action: {action}")
            conn.commit()
            return dict(conn.execute("SELECT * FROM visitor_passes WHERE pass_id = ?", (pass_id,)).fetchone())

    def list_bookings(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM facility_bookings ORDER BY booked_date, time_slot").fetchall()]

    def create_booking(self, facility_name: str, unit_code: str, booked_date: str, time_slot: str) -> dict[str, Any]:
        try:
            with self._conn() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO facility_bookings (facility_name, unit_code, booked_date, time_slot)
                    VALUES (?, ?, ?, ?)
                    """,
                    (facility_name.strip().upper(), unit_code.strip().upper(), booked_date.strip(), time_slot.strip().upper()),
                )
                conn.commit()
                return dict(conn.execute("SELECT * FROM facility_bookings WHERE booking_id = ?", (cur.lastrowid,)).fetchone())
        except sqlite3.IntegrityError as exc:
            msg = str(exc)
            if "UNIQUE constraint failed" in msg:
                raise ServiceError("This facility slot is already booked.") from exc
            raise ServiceError(f"Invalid booking: {msg}") from exc

    def list_notices(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM notices ORDER BY pinned DESC, notice_id DESC").fetchall()]

    def create_notice(self, title: str, body: str, audience: str, author_name: str, pinned: bool = False) -> dict[str, Any]:
        if not title.strip() or not body.strip():
            raise ServiceError("Notice title and body are required.")
        try:
            with self._conn() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO notices (title, body, audience, pinned, author_name)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (title.strip(), body.strip(), audience.strip().upper(), 1 if pinned else 0, author_name),
                )
                conn.commit()
                return dict(conn.execute("SELECT * FROM notices WHERE notice_id = ?", (cur.lastrowid,)).fetchone())
        except sqlite3.IntegrityError as exc:
            raise ServiceError(f"Invalid notice: {exc}") from exc
