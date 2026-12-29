"""SQLite 3 connection helper, schema initialization, and idempotent demo seeding."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from nestledger.security import hash_password

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT_DIR / "nestledger.db"
SCHEMA_PATH = ROOT_DIR / "sql" / "schema_sqlite.sql"


def connect(db_path: Path | str = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_and_seed(db_path: Path | str = DEFAULT_DB) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

        # Seed demo users across all 5 building roles
        demo_users = [
            ("admin",     "Tariq Mahmud",   "admin@nestledger.local",     "ADMIN",     None,   "admin123"),
            ("committee", "Farhana Rahman", "committee@nestledger.local", "COMMITTEE", "A-401", "comm123"),
            ("resident",  "Aisha Karim",    "aisha@nestledger.local",     "RESIDENT",  "A-101", "res1234"),
            ("guard",     "Kamal Hossain",  "guard@nestledger.local",     "GUARD",     None,   "guard123"),
            ("staff",     "Sajid Mia",      "staff@nestledger.local",     "STAFF",     None,   "staff123"),
        ]
        for uname, fname, email, role, unit, pw in demo_users:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (username, full_name, email, role, unit_code, password_hash)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (uname, fname, email, role, unit, hash_password(pw)),
            )

        # Seed 8 residential units across 4 floors
        units = [
            ("A-101", 1, 1450, 4500.0, "OCCUPIED",    "Aisha Karim",     "P-01"),
            ("A-102", 1, 1380, 4200.0, "OCCUPIED",    "Rafiqul Islam",   "P-02"),
            ("A-201", 2, 1450, 4500.0, "OCCUPIED",    "Nadia Chowdhury", "P-03"),
            ("A-202", 2, 1380, 4200.0, "VACANT",      "",                "P-04"),
            ("A-301", 3, 1520, 4800.0, "OCCUPIED",    "Tanvir Ahmed",    "P-05"),
            ("A-302", 3, 1520, 4800.0, "MAINTENANCE", "Rezaul Haque",    "P-06"),
            ("A-401", 4, 1850, 6000.0, "OCCUPIED",    "Farhana Rahman",  "P-07"),
            ("A-402", 4, 1850, 6000.0, "OCCUPIED",    "Imran Siddiqui",  "P-08"),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO units (unit_code, floor_no, area_sqft, monthly_fee, occupancy, resident_name, parking_slot)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            units,
        )

        # Seed invoices
        invoices = [
            ("A-101", "2026-12", "SERVICE_CHARGE", 4500.0, "PAID",    "2026-12-10", "2026-12-06 11:20:00"),
            ("A-102", "2026-12", "SERVICE_CHARGE", 4200.0, "UNPAID",  "2026-12-10", None),
            ("A-201", "2026-12", "SERVICE_CHARGE", 4500.0, "PAID",    "2026-12-10", "2026-12-08 09:15:00"),
            ("A-301", "2026-12", "UTILITY",        1650.0, "OVERDUE", "2026-12-05", None),
            ("A-302", "2026-12", "MAINTENANCE",    2400.0, "UNPAID",  "2026-12-15", None),
            ("A-401", "2026-12", "SERVICE_CHARGE", 6000.0, "PAID",    "2026-12-10", "2026-12-02 15:40:00"),
            ("A-402", "2026-12", "PARKING",        1000.0, "UNPAID",  "2026-12-18", None),
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO invoices (unit_code, billing_month, category, amount, status, due_date, paid_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            invoices,
        )

        if conn.execute("SELECT COUNT(*) FROM maintenance_tickets").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT INTO maintenance_tickets (unit_code, category, priority, title, description, status, assigned_to, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ("A-302", "PLUMBING",   "URGENT", "Kitchen sink pipe leak", "Water dripping beneath main cabinet valve.", "IN_PROGRESS", "Sajid Mia", "admin"),
                    ("A-101", "ELECTRICAL", "HIGH",   "Hallway dimmer flicker", "Intermittent LED flicker near entry switch.", "OPEN",        "Unassigned", "resident"),
                    ("A-401", "LIFT",       "MEDIUM", "Lift B door sensor slow", "Door pauses 3 seconds longer on floor 4.", "OPEN",        "Sajid Mia", "committee"),
                    ("A-201", "CLEANING",   "LOW",    "Balcony drain clearing", "Seasonal leaf debris near outlet.",         "RESOLVED",    "Sajid Mia", "resident"),
                ],
            )

        if conn.execute("SELECT COUNT(*) FROM visitor_passes").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT INTO visitor_passes (pass_code, unit_code, visitor_name, purpose, expected_date, status, checked_in_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ("NL-1042", "A-101", "Mehedi Hasan",   "Family Visit",     "2026-12-29", "EXPECTED",   None),
                    ("NL-1043", "A-201", "Courier Express","Parcel Delivery",  "2026-12-29", "CHECKED_IN", "2026-12-29 10:12:00"),
                    ("NL-1044", "A-401", "Dr. Samira Roy", "Guest Consultant", "2026-12-30", "EXPECTED",   None),
                ],
            )

        if conn.execute("SELECT COUNT(*) FROM facility_bookings").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT OR IGNORE INTO facility_bookings (facility_name, unit_code, booked_date, time_slot, status)
                VALUES (?, ?, ?, ?, 'CONFIRMED')
                """,
                [
                    ("ROOFTOP_HALL", "A-401", "2026-12-31", "EVENING"),
                    ("GYM",          "A-101", "2026-12-30", "MORNING"),
                    ("BBQ_DECK",     "A-301", "2027-01-02", "EVENING"),
                ],
            )

        if conn.execute("SELECT COUNT(*) FROM notices").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT INTO notices (title, body, audience, pinned, author_name)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    ("Annual Lift Servicing — Jan 3", "Tower lifts A & B undergo scheduled safety inspection from 10:00 AM to 1:00 PM.", "ALL", 1, "Tariq Mahmud"),
                    ("Water Tank Cleaning Reminder", "Overhead tank sanitization completes Friday morning. Store reserve water for 2 hours.", "RESIDENTS", 0, "Farhana Rahman"),
                    ("December Service Charge Window", "Please clear unpaid monthly service charges before the 10th to avoid late reminders.", "RESIDENTS", 0, "Tariq Mahmud"),
                ],
            )

        conn.commit()
    finally:
        conn.close()
