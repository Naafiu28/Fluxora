<p align="center">
  <img src="assets/images/hero-banner.png" alt="Fluxora — Urban Building & Apartment Management" width="100%" />
</p>

<p align="center">
  <img src="assets/badges/stack.svg" alt="Zero-Dep Python" />
  <img src="assets/badges/spa.svg" alt="Vanilla SPA" />
  <img src="assets/badges/db.svg" alt="SQLite + MySQL 8" />
  <img src="assets/badges/tests.svg" alt="pytest 5 passed" />
  <img src="assets/badges/license.svg" alt="MIT License" />
</p>

<p align="center">
  <a href="https://naafiu28.github.io/Fluxora/"><strong>Live Demo (GitHub Pages) ↗</strong></a>
</p>

---

## Overview

**Fluxora** is a **lightweight, zero-dependency** urban residential building and apartment management web application — bringing together occupancy tracking, monthly service-charge billing, maintenance triage, gatehouse visitor passes, shared facility bookings, and building notices.

> **Different Architectural Approach:** Inspired by the residential building-management problem domain of [MdAhbab/Fluxora](https://github.com/MdAhbab/Fluxora) (which uses Django + DRF + React + TypeScript + Vite + Celery + Redis), this **Fluxora** edition is built completely from scratch with a radically simpler single-process stack:
> - **Backend:** Python 3 stdlib `ThreadingHTTPServer` JSON REST API (no Django/Flask required)
> - **Frontend:** Clean Vanilla HTML/CSS/JS SPA (no Node/npm/build step required)
> - **Database:** Normalized **SQLite 3** runtime + companion **MySQL 8.0 InnoDB** schema (`sql/schema_mysql.sql`)
> - **Security:** Salted **PBKDF2-HMAC-SHA256** hashing + **HMAC-SHA256** bearer tokens

---

## Architecture

<p align="center">
  <img src="assets/images/architecture.png" alt="Fluxora Architecture" width="100%" />
</p>

---

## Quick Start

```bash
git clone https://github.com/Naafiu28/Fluxora.git
cd Fluxora

python app.py
```

Open **http://127.0.0.1:8080** in your browser. Zero installs, zero migrations, zero build step — demo data seeds automatically on first launch.

### Demo Accounts (API `/api/auth/login`)

| Role | Username | Password |
| :--- | :--- | :--- |
| **Admin** | `admin` | `admin123` |
| **Committee** | `committee` | `comm123` |
| **Resident (A-101)** | `resident` | `res1234` |
| **Gate Officer** | `guard` | `guard123` |
| **Maintenance Staff** | `staff` | `staff123` |

---

## REST API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health check |
| `POST` | `/api/auth/login` | Returns HMAC-signed bearer token & user profile |
| `GET` | `/api/summary` | KPI totals (occupancy, revenue, dues, open tickets, visitors, bookings) |
| `GET` | `/api/units` | List apartment units & parking slots |
| `GET` / `POST` | `/api/invoices`, `/api/invoices/{id}/pay` | View & settle invoices |
| `GET` / `POST` | `/api/tickets`, `/api/tickets/{id}/status` | File & resolve maintenance tickets |
| `GET` / `POST` | `/api/visitors`, `/api/visitors/{id}/checkin\|checkout` | Issue passes & gatehouse check-in/out |
| `GET` / `POST` | `/api/bookings` | Reserve shared facilities (double-booking blocked by DB `UNIQUE`) |
| `GET` / `POST` | `/api/notices` | Publish pinned/audience-scoped announcements |

---

## Running Tests

```bash
python -m pytest tests -v
```

Tests cover password hashing, HMAC token verification & expiry tampering, invoice state transitions, ticket/visitor lifecycles, facility double-booking prevention, and live HTTP API round-trips on an ephemeral port.

## License

Released under the [MIT License](LICENSE). Problem-domain inspiration credited to [MdAhbab/Fluxora](https://github.com/MdAhbab/Fluxora).
