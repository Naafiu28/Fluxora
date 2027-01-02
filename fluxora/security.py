"""Salted PBKDF2-HMAC-SHA256 password hashing & HMAC-signed stateless session tokens."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import time
from typing import Any

_ITERATIONS = 600_000  # OWASP minimum for PBKDF2-SHA256. Stored in each hash, so old ones still verify.


def hash_password(plain_text: str) -> str:
    if not plain_text or len(plain_text) < 6:
        raise ValueError("Password must be at least 6 characters.")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", plain_text.encode("utf-8"), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(plain_text: str, stored_hash: str) -> bool:
    try:
        scheme, iters, salt_b64, dig_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dig_b64)
        actual = hashlib.pbkdf2_hmac("sha256", plain_text.encode("utf-8"), salt, int(iters))
        return hmac.compare_digest(actual, expected)
    # A stored hash in the wrong shape means "no", not a crash. Listing the
    # exceptions rather than catching everything keeps a real bug in the
    # hashing itself visible instead of silently reading as a wrong password.
    except (ValueError, TypeError, binascii.Error):
        return False


def create_token(payload: dict[str, Any], secret: str, ttl_seconds: int = 86_400) -> str:
    data = dict(payload)
    data["exp"] = int(time.time()) + ttl_seconds
    raw = json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{body}.{sig_b64}"


def verify_token(token: str, secret: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    try:
        body, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
        actual_sig = base64.urlsafe_b64decode(sig_b64 + "=" * (-len(sig_b64) % 4))
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        data = json.loads(raw.decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    # Same here: a token that is not valid base64, not JSON, or missing its
    # parts is simply not a token.
    except (ValueError, TypeError, KeyError, binascii.Error, UnicodeDecodeError):
        return None
