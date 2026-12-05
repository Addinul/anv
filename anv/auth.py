"""Owner login for the real workspace (spec §8.11, review fix 5).

Single owner account: password hash from env (OWNER_PASSWORD_HASH), session
cookie (HttpOnly, Secure, SameSite=Lax). The demo workspace needs no login.
Until OWNER_PASSWORD_HASH is configured, the real workspace is *disabled* on
the deployed site — /api/real/* returns 503 with a "not configured" message
rather than accepting uploads with no protection.

The hash format is `pbkdf2_sha256$<iterations>$<salt_b64>$<dk_b64>` —
generate with:  python -m anv.auth hash
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets

COOKIE_NAME = "anv_session"
SESSION_TTL_SECONDS = 14 * 24 * 3600

# Login lockout (probe fix 6): 5 wrong passwords per IP, then 15 minutes.
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60

_DISABLED_MSG = {
    "detail": "The real workspace is not configured on this deployment. "
              "Use the demo workspace."
}


def hash_password(password: str, *, iterations: int = 240_000) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(
        iterations,
        base64.b64encode(salt).decode(),
        base64.b64encode(dk).decode(),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algo, iterations, salt_b64, dk_b64 = encoded.split("$")
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
    except (ValueError, base64.binascii.Error):
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iterations))
    return hmac.compare_digest(dk, expected)


class Sessions:
    """In-memory session store: token → workspace. One process, one owner —
    fine for a single-worker deployment; a restart logs the owner out."""

    def __init__(self, secret: str):
        self._secret = secret
        self._sessions: dict[str, float] = {}  # token -> expires (unix)
        self._failed: dict[str, list[float]] = {}  # ip -> wrong-attempt times

    def create(self, ttl: int = SESSION_TTL_SECONDS) -> str:
        token = secrets.token_urlsafe(32)
        import time
        self._sessions[token] = time.time() + ttl
        return token

    def valid(self, token: str | None) -> bool:
        import time
        if not token or token not in self._sessions:
            return False
        if self._sessions[token] < time.time():
            del self._sessions[token]
            return False
        return True

    def drop(self, token: str | None) -> None:
        if token in self._sessions:
            del self._sessions[token]

    # -- login lockout (probe fix 6) ----------------------------------------

    def is_locked_out(self, ip: str) -> bool:
        """True while the IP has MAX_LOGIN_ATTEMPTS failures inside the
        lockout window (or any failures at all once locked)."""
        import time
        now = time.time()
        attempts = [t for t in self._failed.get(ip, []) if now - t < LOCKOUT_SECONDS]
        self._failed[ip] = attempts
        if len(attempts) >= MAX_LOGIN_ATTEMPTS:
            return True
        return False

    def record_failure(self, ip: str) -> None:
        import time
        self._failed.setdefault(ip, []).append(time.time())

    def record_success(self, ip: str) -> None:
        self._failed.pop(ip, None)


def client_ip(request) -> str:
    """The real client IP behind Azure App Service (recheck fix 2).

    request.client.host is the platform's internal front-end IP there, so
    keying the login lockout on it would let one attacker lock out the
    owner for everyone. Azure appends a :port to the X-Forwarded-For entry
    — strip it and take the first (client-most) entry.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        # Azure sends "203.0.113.7:53124" — strip the port
        if ":" in first:
            host = first.rsplit(":", 1)[0]
            # only strip when it's not an IPv6 literal without port
            if host and not host.startswith("[") and _looks_like_ip(host):
                first = host
        return first
    return request.client.host if request.client else "unknown"


def _looks_like_ip(value: str) -> bool:
    return value.replace(".", "").isdigit()


def owner_hash_configured() -> bool:
    return bool(os.environ.get("OWNER_PASSWORD_HASH", ""))


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 2 and sys.argv[1] == "hash":
        print(hash_password(getpass := __import__("getpass").getpass(
            "Owner password: ")))
    else:
        print(__doc__)
