# Security Policy

- Passwords are hashed with salted **PBKDF2-HMAC-SHA256** (100,000 iterations).
- Session tokens are signed using **HMAC-SHA256** with expiration checks.
- All database access uses parameterized SQL statements.
- Set a strong `NESTLEDGER_SECRET_KEY` environment variable before any non-local deployment (see `.env.example`).
