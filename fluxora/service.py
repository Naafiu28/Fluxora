"""Building rules. Every method takes the signed-in user and decides what that person may see or do."""

from __future__ import annotations

import secrets
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fluxora.db import DEFAULT_DB, connect
from fluxora.security import hash_password, verify_password

User = dict[str, Any]
Row = dict[str, Any]

MANAGERS = ("ADMIN", "COMMITTEE")
CATEGORIES = ("PLUMBING", "ELECTRICAL", "LIFT", "SECURITY", "CLEANING", "OTHER")
PRIORITIES = ("LOW", "MEDIUM", "HIGH", "URGENT")
TICKET_STATES = ("OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED")
FACILITIES = ("ROOFTOP_HALL", "GYM", "BBQ_DECK", "CONFERENCE_ROOM")
SLOTS = ("MORNING", "AFTERNOON", "EVENING")
AUDIENCES = ("ALL", "RESIDENTS", "STAFF", "COMMITTEE")
_DUMMY_HASH = hash_password("timing-equaliser")


class ServiceError(Exception):
    """A rule was broken. `status` is the HTTP status that describes it."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _text(body: Row, key: str, label: str, limit: int, required: bool = True) -> str:
    value = body.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ServiceError(f"{label} must be text.")
    value = value.strip()
    if required and not value:
        raise ServiceError(f"{label} is required.")
    if len(value) > limit:
        raise ServiceError(f"{label} can be at most {limit} characters.")
    return value


def _choice(body: Row, key: str, label: str, allowed: tuple[str, ...], default: str | None = None) -> str:
    value = body.get(key, default)
    if not isinstance(value, str) or value.strip().upper() not in allowed:
        raise ServiceError(f"{label} must be one of: {', '.join(allowed)}.")
    return value.strip().upper()


class BuildingService:
    def __init__(self, db_path: Path | str = DEFAULT_DB) -> None:
        self.db_path = Path(db_path)

    def today(self) -> date:
        return date.today()

    def _all(self, sql: str, *args: Any) -> list[Row]:
        with connect(self.db_path) as conn:
            return [dict(r) for r in conn.execute(sql, args)]

    def _date(self, body: Row, key: str, label: str, days_ahead: int) -> str:
        try:
            value = date.fromisoformat(_text(body, key, label, 10))
        except ValueError:
            raise ServiceError(f"{label} must be a date like 2027-01-31.") from None
        if value < self.today():
            raise ServiceError(f"{label} cannot be in the past.")
        if value > self.today() + timedelta(days=days_ahead):
            raise ServiceError(f"{label} can be at most {days_ahead} days ahead.")
        return value.isoformat()

    def _unit(self, conn: sqlite3.Connection, user: User, body: Row) -> str:
        """Residents always act for their own flat. Managers may act for any flat that exists."""
        if user["role"] not in MANAGERS:
            if not user["unit_code"]:
                raise ServiceError("Your account is not linked to a flat.", 403)
            return user["unit_code"]
        code = _text(body, "unit_code", "Flat", 16).upper()
        if not conn.execute("SELECT 1 FROM units WHERE unit_code = ?", (code,)).fetchone():
            raise ServiceError(f"There is no flat {code}.")
        return code

    def _own(self, user: User, unit_code: str) -> None:
        if user["role"] not in MANAGERS and user["unit_code"] != unit_code:
            # 404, not 403: a resident should not learn what exists in other flats.
            raise ServiceError("Not found.", 404)

    # ---- people ---------------------------------------------------------------------------

    def authenticate(self, username: Any, password: Any) -> User | None:
        if not isinstance(username, str) or not isinstance(password, str):
            return None
        rows = self._all("SELECT * FROM users WHERE username = ?", username.strip().lower())
        ok = verify_password(password, rows[0]["password_hash"] if rows else _DUMMY_HASH)
        return self._public(rows[0]) if rows and ok else None

    def user(self, user_id: Any) -> User | None:
        """Role and flat always come from the database, never from the token."""
        rows = self._all("SELECT * FROM users WHERE user_id = ?", user_id) if isinstance(user_id, int) else []
        return self._public(rows[0]) if rows else None

    @staticmethod
    def _public(row: Row) -> User:
        return {k: row[k] for k in ("user_id", "username", "full_name", "role", "unit_code")}

    # ---- overview -------------------------------------------------------------------------

    def get_summary(self, user: User) -> Row:
        units, tickets = self.list_units(user), self.list_tickets(user)
        invoices, visitors, bookings = self.list_invoices(user), self.list_visitors(user), self.list_bookings(user)
        occupied = sum(u["occupancy"] == "OCCUPIED" for u in units)
        owed = [i for i in invoices if i["status"] != "PAID"]
        return {
            "total_units": len(units),
            "occupied_units": occupied,
            "occupancy_pct": round(occupied / len(units) * 100, 1) if units else 0.0,
            "collected_revenue": round(sum(i["amount"] for i in invoices if i["status"] == "PAID"), 2),
            "pending_dues": round(sum(i["amount"] for i in owed), 2),
            "overdue_invoices": sum(i["status"] == "OVERDUE" for i in owed),
            "open_tickets": sum(t["status"] in ("OPEN", "IN_PROGRESS") for t in tickets),
            "expected_visitors": sum(v["status"] == "EXPECTED" for v in visitors),
            "inside_visitors": sum(v["status"] == "CHECKED_IN" for v in visitors),
            "active_bookings": sum(b["status"] == "CONFIRMED" for b in bookings),
        }

    def list_units(self, user: User) -> list[Row]:
        rows = self._all("SELECT * FROM units ORDER BY floor_no, unit_code")
        for r in rows:
            if user["role"] not in MANAGERS and r["unit_code"] != user["unit_code"]:
                r["monthly_fee"] = None
                if user["role"] != "GUARD":  # the gate needs names, neighbours do not
                    r["resident_name"] = ""
        return rows

    # ---- bills ----------------------------------------------------------------------------

    def list_invoices(self, user: User) -> list[Row]:
        if user["role"] not in (*MANAGERS, "RESIDENT"):
            return []
        rows = self._all("SELECT * FROM invoices ORDER BY due_date DESC, invoice_id DESC")
        today = self.today().isoformat()
        for r in rows:
            if r["status"] != "PAID":
                r["status"] = "OVERDUE" if r["due_date"] < today else "UNPAID"
        return rows if user["role"] in MANAGERS else [r for r in rows if r["unit_code"] == user["unit_code"]]

    def pay_invoice(self, user: User, invoice_id: int) -> Row:
        if user["role"] not in (*MANAGERS, "RESIDENT"):
            raise ServiceError("Your role cannot settle bills.", 403)
        with connect(self.db_path) as conn:
            row = conn.execute("SELECT unit_code FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone()
            if not row:
                raise ServiceError("Not found.", 404)
            self._own(user, row["unit_code"])
            # The status test is part of the UPDATE, so two clicks at once cannot both succeed.
            done = conn.execute("UPDATE invoices SET status = 'PAID', paid_at = ? WHERE invoice_id = ? AND status <> 'PAID'", (_now(), invoice_id))
            if not done.rowcount:
                raise ServiceError("This bill is already paid.", 409)
            return dict(conn.execute("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone())

    # ---- repairs --------------------------------------------------------------------------

    def list_tickets(self, user: User) -> list[Row]:
        if user["role"] == "GUARD":
            return []
        rows = self._all("SELECT * FROM maintenance_tickets ORDER BY status IN ('RESOLVED', 'CLOSED'), ticket_id DESC")
        return [r for r in rows if r["unit_code"] == user["unit_code"]] if user["role"] == "RESIDENT" else rows

    def create_ticket(self, user: User, body: Row) -> Row:
        if user["role"] not in (*MANAGERS, "RESIDENT"):
            raise ServiceError("Your role cannot report a repair.", 403)
        category = _choice(body, "category", "Type", CATEGORIES, "OTHER")
        priority = _choice(body, "priority", "Priority", PRIORITIES, "MEDIUM")
        title = _text(body, "title", "What is wrong", 120)
        details = _text(body, "description", "Details", 1000, required=False)
        with connect(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO maintenance_tickets (unit_code, category, priority, title, description, assigned_to, created_by) VALUES (?, ?, ?, ?, ?, '', ?)",
                (self._unit(conn, user, body), category, priority, title, details, user["username"]),
            )
            return dict(conn.execute("SELECT * FROM maintenance_tickets WHERE ticket_id = ?", (cur.lastrowid,)).fetchone())

    def update_ticket_status(self, user: User, ticket_id: int, body: Row) -> Row:
        if user["role"] not in (*MANAGERS, "STAFF"):
            raise ServiceError("Only staff and the committee can update repairs.", 403)
        status = _choice(body, "status", "Status", TICKET_STATES)
        with connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM maintenance_tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            if not row:
                raise ServiceError("Not found.", 404)
            if row["status"] == "CLOSED":
                raise ServiceError("This repair is closed. Report it again if the problem is back.", 409)
            who = _text(body, "assigned_to", "Assigned to", 120, required=False) or row["assigned_to"] or (user["full_name"] if user["role"] == "STAFF" else "")
            conn.execute("UPDATE maintenance_tickets SET status = ?, assigned_to = ?, updated_at = ? WHERE ticket_id = ?", (status, who, _now(), ticket_id))
            return dict(conn.execute("SELECT * FROM maintenance_tickets WHERE ticket_id = ?", (ticket_id,)).fetchone())

    # ---- gate -----------------------------------------------------------------------------

    def list_visitors(self, user: User) -> list[Row]:
        if user["role"] == "STAFF":
            return []
        rows = self._all("SELECT * FROM visitor_passes ORDER BY expected_date DESC, pass_id DESC")
        return [r for r in rows if r["unit_code"] == user["unit_code"]] if user["role"] == "RESIDENT" else rows

    def create_visitor_pass(self, user: User, body: Row) -> Row:
        if user["role"] not in (*MANAGERS, "RESIDENT"):
            raise ServiceError("Only residents and the committee can invite visitors.", 403)
        name = _text(body, "visitor_name", "Visitor name", 120)
        purpose = _text(body, "purpose", "Reason", 120)
        day = self._date(body, "expected_date", "Visit date", 90)
        with connect(self.db_path) as conn:
            unit = self._unit(conn, user, body)
            for _ in range(20):  # short codes collide now and then, so try another
                code = f"FX-{secrets.token_hex(3).upper()}"
                if not conn.execute("SELECT 1 FROM visitor_passes WHERE pass_code = ?", (code,)).fetchone():
                    break
            cur = conn.execute("INSERT INTO visitor_passes (pass_code, unit_code, visitor_name, purpose, expected_date) VALUES (?, ?, ?, ?, ?)", (code, unit, name, purpose, day))
            return dict(conn.execute("SELECT * FROM visitor_passes WHERE pass_id = ?", (cur.lastrowid,)).fetchone())

    def transition_visitor(self, user: User, pass_id: int, action: str) -> Row:
        rules = {
            "checkin": ("EXPECTED", "CHECKED_IN", "checked_in_at", (*MANAGERS, "GUARD"), "Only an expected visitor can check in."),
            "checkout": ("CHECKED_IN", "CHECKED_OUT", "checked_out_at", (*MANAGERS, "GUARD"), "Only a visitor who is inside can check out."),
            "cancel": ("EXPECTED", "CANCELLED", None, (*MANAGERS, "RESIDENT"), "Only an expected visit can be cancelled."),
        }
        if action not in rules:
            raise ServiceError("Not found.", 404)
        before, after, stamp, roles, why = rules[action]
        if user["role"] not in roles:
            raise ServiceError("Your role cannot do that at the gate.", 403)
        with connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM visitor_passes WHERE pass_id = ?", (pass_id,)).fetchone()
            if not row:
                raise ServiceError("Not found.", 404)
            if user["role"] != "GUARD":
                self._own(user, row["unit_code"])
            if action == "checkin" and row["expected_date"] != self.today().isoformat():
                raise ServiceError(f"This pass is for {row['expected_date']}, not today.", 409)
            done = conn.execute("UPDATE visitor_passes SET status = ? WHERE pass_id = ? AND status = ?", (after, pass_id, before))
            if not done.rowcount:
                raise ServiceError(why, 409)
            if stamp:
                conn.execute(f"UPDATE visitor_passes SET {stamp} = ? WHERE pass_id = ?", (_now(), pass_id))
            return dict(conn.execute("SELECT * FROM visitor_passes WHERE pass_id = ?", (pass_id,)).fetchone())

    # ---- shared rooms ---------------------------------------------------------------------

    def list_bookings(self, user: User) -> list[Row]:
        if user["role"] in ("GUARD", "STAFF"):
            return []
        rows = self._all("SELECT * FROM facility_bookings WHERE status = 'CONFIRMED' AND booked_date >= ? ORDER BY booked_date, time_slot", self.today().isoformat())
        for r in rows:  # residents see that a slot is taken, not who took it
            if user["role"] == "RESIDENT" and r["unit_code"] != user["unit_code"]:
                r["unit_code"] = None
        return rows

    def create_booking(self, user: User, body: Row) -> Row:
        if user["role"] not in (*MANAGERS, "RESIDENT"):
            raise ServiceError("Only residents and the committee can book rooms.", 403)
        room = _choice(body, "facility_name", "Room", FACILITIES)
        slot = _choice(body, "time_slot", "Time", SLOTS)
        day = self._date(body, "booked_date", "Date", 90)
        with connect(self.db_path) as conn:
            unit = self._unit(conn, user, body)
            try:
                cur = conn.execute("INSERT INTO facility_bookings (facility_name, unit_code, booked_date, time_slot) VALUES (?, ?, ?, ?)", (room, unit, day, slot))
            except sqlite3.IntegrityError:
                raise ServiceError("That room is already booked for this time.", 409) from None
            return dict(conn.execute("SELECT * FROM facility_bookings WHERE booking_id = ?", (cur.lastrowid,)).fetchone())

    def cancel_booking(self, user: User, booking_id: int) -> Row:
        if user["role"] not in (*MANAGERS, "RESIDENT"):
            raise ServiceError("Your role cannot cancel bookings.", 403)
        with connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM facility_bookings WHERE booking_id = ? AND status = 'CONFIRMED'", (booking_id,)).fetchone()
            if not row:
                raise ServiceError("Not found.", 404)
            self._own(user, row["unit_code"])
            conn.execute("UPDATE facility_bookings SET status = 'CANCELLED' WHERE booking_id = ?", (booking_id,))
            return {**dict(row), "status": "CANCELLED"}

    # ---- notices --------------------------------------------------------------------------

    def list_notices(self, user: User) -> list[Row]:
        seen = {"ADMIN": AUDIENCES, "COMMITTEE": AUDIENCES, "RESIDENT": ("ALL", "RESIDENTS"), "GUARD": ("ALL", "STAFF"), "STAFF": ("ALL", "STAFF")}[user["role"]]
        return [n for n in self._all("SELECT * FROM notices ORDER BY pinned DESC, notice_id DESC") if n["audience"] in seen]

    def create_notice(self, user: User, body: Row) -> Row:
        if user["role"] not in MANAGERS:
            raise ServiceError("Only the committee can publish notices.", 403)
        title, text = _text(body, "title", "Title", 120), _text(body, "body", "Message", 2000)
        audience = _choice(body, "audience", "Audience", AUDIENCES, "ALL")
        with connect(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO notices (title, body, audience, pinned, author_name) VALUES (?, ?, ?, ?, ?)",
                (title, text, audience, int(body.get("pinned") is True), user["full_name"])
            )
            return dict(conn.execute("SELECT * FROM notices WHERE notice_id = ?", (cur.lastrowid,)).fetchone())
