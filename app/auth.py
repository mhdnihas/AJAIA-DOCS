"""Mocked authentication: seeded users + an HMAC-signed session cookie.

Not production auth (no passwords). The signature only prevents a user from
editing the cookie to impersonate someone else.
"""

from __future__ import annotations

import hashlib
import hmac
import os

COOKIE_NAME = "ajaia_session"


def _secret() -> bytes:
    return os.environ.get("SESSION_SECRET", "dev-only-insecure-secret").encode()


def sign(user_id: str) -> str:
    mac = hmac.new(_secret(), user_id.encode(), hashlib.sha256).hexdigest()
    return f"{user_id}.{mac}"


def verify(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    user_id, mac = token.rsplit(".", 1)
    expected = hmac.new(_secret(), user_id.encode(), hashlib.sha256).hexdigest()
    return user_id if hmac.compare_digest(mac, expected) else None
