-- =====================================================================
-- Fluxora — Urban Residential & Apartment Management (MySQL 8.0)
-- Companion InnoDB schema for MySQL Workbench / XAMPP / cloud deployments
-- =====================================================================

CREATE DATABASE IF NOT EXISTS fluxora
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE fluxora;

CREATE TABLE IF NOT EXISTS units (
    unit_id       INT AUTO_INCREMENT PRIMARY KEY,
    unit_code     VARCHAR(16) NOT NULL UNIQUE,
    floor_no      INT NOT NULL CHECK (floor_no >= 1),
    area_sqft     INT NOT NULL CHECK (area_sqft > 0),
    monthly_fee   DECIMAL(10, 2) NOT NULL CHECK (monthly_fee >= 0),
    occupancy     ENUM('OCCUPIED', 'VACANT', 'MAINTENANCE') NOT NULL,
    resident_name VARCHAR(120) NOT NULL DEFAULT '',
    parking_slot  VARCHAR(24) NOT NULL DEFAULT ''
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
    user_id       INT AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(60) NOT NULL UNIQUE,
    full_name     VARCHAR(120) NOT NULL,
    email         VARCHAR(160) NOT NULL UNIQUE,
    role          ENUM('ADMIN', 'COMMITTEE', 'RESIDENT', 'GUARD', 'STAFF') NOT NULL,
    unit_code     VARCHAR(16) NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_users_unit FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id    BIGINT AUTO_INCREMENT PRIMARY KEY,
    unit_code     VARCHAR(16) NOT NULL,
    billing_month VARCHAR(7) NOT NULL,
    category      ENUM('SERVICE_CHARGE', 'UTILITY', 'PARKING', 'MAINTENANCE') NOT NULL,
    amount        DECIMAL(10, 2) NOT NULL CHECK (amount > 0),
    status        ENUM('UNPAID', 'PAID', 'OVERDUE') NOT NULL DEFAULT 'UNPAID',
    due_date      DATE NOT NULL,
    paid_at       DATETIME NULL,
    UNIQUE KEY uq_invoice_unit_month_cat (unit_code, billing_month, category),
    CONSTRAINT fk_invoices_unit FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS maintenance_tickets (
    ticket_id     BIGINT AUTO_INCREMENT PRIMARY KEY,
    unit_code     VARCHAR(16) NOT NULL,
    category      ENUM('PLUMBING', 'ELECTRICAL', 'LIFT', 'SECURITY', 'CLEANING', 'OTHER') NOT NULL,
    priority      ENUM('LOW', 'MEDIUM', 'HIGH', 'URGENT') NOT NULL DEFAULT 'MEDIUM',
    title         VARCHAR(160) NOT NULL,
    description   TEXT NOT NULL,
    status        ENUM('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED') NOT NULL DEFAULT 'OPEN',
    assigned_to   VARCHAR(120) NOT NULL DEFAULT '',
    created_by    VARCHAR(80) NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_tickets_unit FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS visitor_passes (
    pass_id        BIGINT AUTO_INCREMENT PRIMARY KEY,
    pass_code      VARCHAR(24) NOT NULL UNIQUE,
    unit_code      VARCHAR(16) NOT NULL,
    visitor_name   VARCHAR(120) NOT NULL,
    purpose        VARCHAR(160) NOT NULL,
    expected_date  DATE NOT NULL,
    status         ENUM('EXPECTED', 'CHECKED_IN', 'CHECKED_OUT', 'CANCELLED') NOT NULL DEFAULT 'EXPECTED',
    checked_in_at  DATETIME NULL,
    checked_out_at DATETIME NULL,
    CONSTRAINT fk_visitors_unit FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS facility_bookings (
    booking_id    BIGINT AUTO_INCREMENT PRIMARY KEY,
    facility_name ENUM('ROOFTOP_HALL', 'GYM', 'BBQ_DECK', 'CONFERENCE_ROOM') NOT NULL,
    unit_code     VARCHAR(16) NOT NULL,
    booked_date   DATE NOT NULL,
    time_slot     ENUM('MORNING', 'AFTERNOON', 'EVENING') NOT NULL,
    status        ENUM('CONFIRMED', 'CANCELLED') NOT NULL DEFAULT 'CONFIRMED',
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- NULL once cancelled, and MySQL allows many NULLs in a unique key, so the slot opens up again.
    live_slot     VARCHAR(64) GENERATED ALWAYS AS (IF(status = 'CONFIRMED', CONCAT_WS('|', facility_name, booked_date, time_slot), NULL)) STORED,
    UNIQUE KEY uq_booking_live (live_slot),
    CONSTRAINT fk_bookings_unit FOREIGN KEY (unit_code) REFERENCES units(unit_code) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notices (
    notice_id     INT AUTO_INCREMENT PRIMARY KEY,
    title         VARCHAR(160) NOT NULL,
    body          TEXT NOT NULL,
    audience      ENUM('ALL', 'RESIDENTS', 'STAFF', 'COMMITTEE') NOT NULL DEFAULT 'ALL',
    pinned        TINYINT(1) NOT NULL DEFAULT 0,
    author_name   VARCHAR(120) NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;
