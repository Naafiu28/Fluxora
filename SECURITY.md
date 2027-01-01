# Security

Found a hole? Please open a private report under **Security > Report a vulnerability** instead of a public issue.

What protects the app:

- Every API call except sign-in and the health check needs a token signed with HMAC-SHA256. The role and flat are read from the database on each request, so a deleted or demoted account loses access at once.
- Passwords are stored as salted PBKDF2-SHA256 with 600,000 rounds. Eight wrong tries in five minutes block that name for that address.
- All SQL uses parameters. The page adds text as text, never as HTML, and a Content-Security-Policy blocks inline scripts.
- Without `FLUXORA_SECRET_KEY` the app makes a random key at each start. Set your own for a real deployment, and put HTTPS in front.
