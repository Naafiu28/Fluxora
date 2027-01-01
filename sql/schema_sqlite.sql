-- =====================================================================
-- Fluxora — Urban Residential & Apartment Management (SQLite 3)
-- Lightweight single-building & multi-role normalized relational schema
-- =====================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS units (
    unit_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_code     TEXT NOT NULL UNIQUE,
    floor_no      INTEGER NOT NULL CHECK (floor_no >= 1),
    area_sqft     INTEGER NOT NULL CHECK (area_sqft > 0),
    monthly_fee   REAL NOT NULL CHECK (monthly_fee >= 0),
    occupancy     TEXT NOT NULL CHECK (occupancy IN ('OCCUPIED', 'VACANT', 'MAINTENANCE')),
    resident_name TEXT DEFAULT '',
    parking_slot  TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS users (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    role          TEXT NOT NULL CHECK (role IN ('ADMIN', 'COMMITTEE', 'RESIDENT', 'GUARD', 'STAFF')),
    unit_code     TEXT REFERENCES units(unit_code) ON DELETE SET NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_code     TEXT NOT NULL,
    billing_month TEXT NOT NULL,
    category      TEXT NOT NULL CHECK (category IN ('SERVICE_CHARGE', 'UTILITY', 'PARKING', 'MAINTENANCE')),
    amount        REAL NOT NULL CHECK (amount > 0),
    status        TEXT NOT NULL DEFAULT 'UNPAID' CHECK (status IN ('UNPAID', 'PAID', 'OVERDUE')),
    due_date      TEXT NOT NULL,
    paid_at       TEXT,
    UNIQUE (unit_code, billing_month, category),
    FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS maintenance_tickets (
    ticket_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_code     TEXT NOT NULL,
    category      TEXT NOT NULL CHECK (category IN ('PLUMBING', 'ELECTRICAL', 'LIFT', 'SECURITY', 'CLEANING', 'OTHER')),
    priority      TEXT NOT NULL DEFAULT 'MEDIUM' CHECK (priority IN ('LOW', 'MEDIUM', 'HIGH', 'URGENT')),
    title         TEXT NOT NULL,
    description   TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')),
    assigned_to   TEXT NOT NULL DEFAULT '',
    created_by    TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS visitor_passes (
    pass_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    pass_code     TEXT NOT NULL UNIQUE,
    unit_code     TEXT NOT NULL,
    visitor_name  TEXT NOT NULL,
    purpose       TEXT NOT NULL,
    expected_date TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'EXPECTED' CHECK (status IN ('EXPECTED', 'CHECKED_IN', 'CHECKED_OUT', 'CANCELLED')),
    checked_in_at TEXT,
    checked_out_at TEXT,
    FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS facility_bookings (
    booking_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    facility_name TEXT NOT NULL CHECK (facility_name IN ('ROOFTOP_HALL', 'GYM', 'BBQ_DECK', 'CONFERENCE_ROOM')),
    unit_code     TEXT NOT NULL,
    booked_date   TEXT NOT NULL,
    time_slot     TEXT NOT NULL CHECK (time_slot IN ('MORNING', 'AFTERNOON', 'EVENING')),
    status        TEXT NOT NULL DEFAULT 'CONFIRMED' CHECK (status IN ('CONFIRMED', 'CANCELLED')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS notices (
    notice_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT NOT NULL,
    body          TEXT NOT NULL,
    audience      TEXT NOT NULL DEFAULT 'ALL' CHECK (audience IN ('ALL', 'RESIDENTS', 'STAFF', 'COMMITTEE')),
    pinned        INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1)),
    author_name   TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- A slot is taken only while the booking is live, so a cancelled one can be booked again.
CREATE UNIQUE INDEX IF NOT EXISTS uq_booking_live ON facility_bookings(facility_name, booked_date, time_slot) WHERE status = 'CONFIRMED';

CREATE INDEX IF NOT EXISTS idx_invoices_status    ON invoices(status);
CREATE INDEX IF NOT EXISTS idx_tickets_status     ON maintenance_tickets(status);
CREATE INDEX IF NOT EXISTS idx_visitors_date      ON visitor_passes(expected_date);
CREATE INDEX IF NOT EXISTS idx_bookings_date      ON facility_bookings(booked_date);
