"""Dashboard sign-in: scrypt password hashes, signed expiring tokens, a limit on wrong tries."""

import base64
import hashlib
import hmac
import json
import os
import time
from collections import defaultdict, deque

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import DashboardLogin

DAYS = 30
TRIES, WINDOW = 5, 15 * 60
_fails: dict[str, deque] = defaultdict(deque)


class TooMany(Exception):
    pass


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${h.hex()}"


def check_password(pw: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, want = stored.split("$")
        got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r),
                             p=int(p), dklen=32)  # fmt: skip
        return hmac.compare_digest(got.hex(), want)
    except ValueError:
        return False


def set_login(s: Session, username: str, password: str) -> None:
    if len(password) < 8:
        raise ValueError("Use at least 8 characters.")
    row = s.get(DashboardLogin, username.lower())
    if row is None:
        s.add(DashboardLogin(username=username.lower(), password_hash=hash_password(password)))
    else:
        row.password_hash = hash_password(password)


def _key() -> bytes:
    secret = get_settings().session_secret
    if secret is None:
        raise RuntimeError("SESSION_SECRET is not set")
    return hashlib.sha256(b"dashboard:" + secret.get_secret_value().encode()).digest()


def _fp(row: DashboardLogin) -> str:
    return hashlib.sha256(row.password_hash.encode()).hexdigest()[:16]


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign_in(s: Session, username: str, password: str, now: float | None = None) -> str | None:
    now = now or time.time()
    u = (username or "").strip().lower()
    tries = _fails[u]
    while tries and tries[0] < now - WINDOW:
        tries.popleft()
    if len(tries) >= TRIES:
        raise TooMany
    row = s.get(DashboardLogin, u)
    if row is None or not check_password(password or "", row.password_hash):
        tries.append(now)
        return None
    tries.clear()
    body = _b64(json.dumps({"u": u, "exp": int(now) + DAYS * 86400, "v": _fp(row)}).encode())
    return body + "." + _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())


def user_for(s: Session, token: str | None, now: float | None = None) -> str | None:
    if not token or "." not in token:
        return None
    body, sig = token.rsplit(".", 1)
    want = _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, want):
        return None
    try:
        data = json.loads(_unb64(body))
    except ValueError:
        return None
    if data.get("exp", 0) < (now or time.time()):
        return None
    row = s.get(DashboardLogin, data.get("u", ""))
    return row.username if row and _fp(row) == data.get("v") else None
