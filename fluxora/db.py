"""SQLite connection handling, schema upgrades and first-run data."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fluxora.security import hash_password

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT_DIR / "fluxora.db"
SCHEMA_PATH = ROOT_DIR / "sql" / "schema_sqlite.sql"
DEMO_PATH = Path(__file__).with_name("demo_data.json")
SCHEMA_VERSION = 2


@contextmanager
def connect(db_path: Path | str = DEFAULT_DB) -> Iterator[sqlite3.Connection]:
    """One transaction: commits on success, rolls back on error, always closes the file."""
    conn = sqlite3.connect(str(db_path), timeout=10)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        conn.close()


def _upgrade_v1(conn: sqlite3.Connection) -> None:
    """v1 blocked a slot forever once booked, even after cancelling, and used an old pass prefix."""
    conn.executescript(
        """
        ALTER TABLE facility_bookings RENAME TO facility_bookings_v1;
        CREATE TABLE facility_bookings (
            booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
            facility_name TEXT NOT NULL CHECK (facility_name IN ('ROOFTOP_HALL', 'GYM', 'BBQ_DECK', 'CONFERENCE_ROOM')),
            unit_code TEXT NOT NULL REFERENCES units(unit_code) ON DELETE CASCADE,
            booked_date TEXT NOT NULL,
            time_slot TEXT NOT NULL CHECK (time_slot IN ('MORNING', 'AFTERNOON', 'EVENING')),
            status TEXT NOT NULL DEFAULT 'CONFIRMED' CHECK (status IN ('CONFIRMED', 'CANCELLED')),
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        INSERT INTO facility_bookings SELECT booking_id, facility_name, unit_code, booked_date, time_slot, status, created_at FROM facility_bookings_v1;
        DROP TABLE facility_bookings_v1;
        UPDATE visitor_passes SET pass_code = 'FX-' || substr(pass_code, 4) WHERE pass_code LIKE 'NL-%';
        UPDATE invoices SET status = 'UNPAID' WHERE status = 'OVERDUE';
        """
    )


def init_db(db_path: Path | str = DEFAULT_DB) -> None:
    with connect(db_path) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        has_tables = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'facility_bookings'").fetchone()
        if has_tables and version < SCHEMA_VERSION:
            _upgrade_v1(conn)
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def seed_demo(db_path: Path | str = DEFAULT_DB, today: date | None = None) -> bool:
    """Fill an empty database with the demo building. Dates are relative to today, so it never looks stale."""
    data = json.loads(DEMO_PATH.read_text(encoding="utf-8"))
    day = today or date.today()

    def on(days: int) -> str:
        return (day + timedelta(days=days)).isoformat()

    def stamp(days: int) -> str:
        return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")

    with connect(db_path) as conn:
        if conn.execute("SELECT COUNT(*) FROM units").fetchone()[0]:
            return False
        conn.executemany(
            "INSERT INTO units (unit_code, floor_no, area_sqft, monthly_fee, occupancy, resident_name, parking_slot)"
            " VALUES (:unit_code, :floor_no, :area_sqft, :monthly_fee, :occupancy, :resident_name, :parking_slot)",
            data["units"],
        )
        for u in data["users"]:
            add_user(conn, u["username"], u["password"], u["full_name"], u["role"], u["unit_code"])
        for i in data["invoices"]:
            due = on(i["due_in"])
            paid = None if i["paid_ago"] is None else stamp(-i["paid_ago"])
            conn.execute(
                "INSERT INTO invoices (unit_code, billing_month, category, amount, status, due_date, paid_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (i["unit_code"], due[:7], i["category"], i["amount"], "PAID" if paid else "UNPAID", due, paid),
            )
        for t in data["tickets"]:
            conn.execute(
                "INSERT INTO maintenance_tickets (unit_code, category, priority, title, description, status, assigned_to, created_by, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (t["unit_code"], t["category"], t["priority"], t["title"], t["description"], t["status"], t["assigned_to"], t["created_by"], stamp(-t["days_ago"]), stamp(-t["days_ago"])),
            )
        for n, v in enumerate(data["visitors"]):
            conn.execute(
                "INSERT INTO visitor_passes (pass_code, unit_code, visitor_name, purpose, expected_date, status, checked_in_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (f"FX-{1042 + n}", v["unit_code"], v["visitor_name"], v["purpose"], on(v["in_days"]), v["status"], stamp(0) if v["status"] == "CHECKED_IN" else None),
            )
        for b in data["bookings"]:
            conn.execute(
                "INSERT INTO facility_bookings (facility_name, unit_code, booked_date, time_slot) VALUES (?, ?, ?, ?)",
                (b["facility_name"], b["unit_code"], on(b["in_days"]), b["time_slot"]),
            )
        for n in reversed(data["notices"]):
            conn.execute(
                "INSERT INTO notices (title, body, audience, pinned, author_name, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (n["title"], n["body"], n["audience"], int(n["pinned"]), n["author_name"], stamp(-n["days_ago"])),
            )
    return True


def add_user(conn: sqlite3.Connection, username: str, password: str, full_name: str, role: str, unit_code: str | None = None) -> None:
    conn.execute(
        "INSERT INTO users (username, full_name, email, role, unit_code, password_hash) VALUES (?, ?, ?, ?, ?, ?)",
        (username.strip().lower(), full_name, f"{username}@fluxora.local", role, unit_code, hash_password(password)),
    )


def init_and_seed(db_path: Path | str = DEFAULT_DB, today: date | None = None) -> None:
    init_db(db_path)
    seed_demo(db_path, today)
