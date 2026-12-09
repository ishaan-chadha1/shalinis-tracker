"""Parents' phone numbers: normalised to E.164 (+91 by default), AES-GCM encrypted for storage,
HMAC-keyed hash to look one up without decrypting. Never stored in plain text."""

import base64
import hashlib
import hmac
import os
import re

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings


class BadPhone(ValueError):
    pass


def normalise(raw: str) -> str:
    """'98765 43210', '+91-98765-43210', '09876543210' -> '+919876543210'."""
    digits = re.sub(r"\D", "", raw or "")
    if raw.strip().startswith("+"):
        out = "+" + digits
    elif len(digits) == 10:
        out = "+91" + digits
    elif len(digits) == 11 and digits.startswith("0"):
        out = "+91" + digits[1:]
    elif len(digits) == 12 and digits.startswith("91"):
        out = "+" + digits
    else:
        raise BadPhone(raw)
    if not 10 <= len(out) - 1 <= 15:
        raise BadPhone(raw)
    return out


def _key(name: str) -> bytes:
    s = get_settings()
    secret = getattr(s, name)
    if secret is None:
        raise RuntimeError(f"{name.upper()} is not set")
    return base64.b64decode(secret.get_secret_value())


def encrypt(phone: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(_key("pii_key")).encrypt(nonce, phone.encode(), b"phone")


def decrypt(blob: bytes) -> str:
    return AESGCM(_key("pii_key")).decrypt(blob[:12], blob[12:], b"phone").decode()


def lookup_hash(phone: str) -> str:
    return hmac.new(_key("hmac_key"), phone.encode(), hashlib.sha256).hexdigest()


def protect(raw: str) -> tuple[bytes, str, str]:
    """(encrypted, hash, last 4 digits) for a raw phone number."""
    p = normalise(raw)
    return encrypt(p), lookup_hash(p), p[-4:]
