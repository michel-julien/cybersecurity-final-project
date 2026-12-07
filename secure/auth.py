"""Password verification and signed bearer-session tokens for the secure API"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

DB = Path(os.environ.get("DB_DIR", Path(__file__).resolve().parent.parent / "db"))
TOKEN_LIFETIME_SECONDS = 60 * 60


def _secret() -> bytes:
    configured = os.environ.get("AUTH_TOKEN_SECRET")
    if os.environ.get("ENVIRONMENT") == "production" and (not configured or len(configured) < 32):
        raise RuntimeError("AUTH_TOKEN_SECRET must be at least 32 characters in production")
    return (configured or "local-development-token-secret-change-before-deployment").encode()


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def read_customers() -> dict:
    return json.loads((DB / "customers.json").read_text(encoding="utf-8"))


def verify_password(password: str, stored: dict) -> bool:
    if not isinstance(stored, dict) or stored.get("algorithm") != "scrypt":
        return False
    try:
        salt = bytes.fromhex(stored["salt"])
        expected = bytes.fromhex(stored["hash"])
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(stored.get("n", 16384)),
            r=int(stored.get("r", 8)),
            p=int(stored.get("p", 1)),
            dklen=len(expected),
        )
    except (KeyError, TypeError, ValueError):
        return False
    return hmac.compare_digest(actual, expected)


def authenticate(email: str, password: str) -> dict | None:
    normalized_email = email.strip().casefold()
    for customer in read_customers().values():
        if customer.get("email", "").casefold() == normalized_email and verify_password(
            password, customer.get("password")
        ):
            return customer
    return None


def create_token(customer_id: str) -> str:
    payload = {
        "sub": customer_id,
        "iat": int(time.time()),
        "exp": int(time.time()) + TOKEN_LIFETIME_SECONDS,
        "jti": secrets.token_urlsafe(12),
    }
    encoded = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    signature = _b64encode(hmac.new(_secret(), encoded.encode(), hashlib.sha256).digest())
    return f"{encoded}.{signature}"


def verify_token(token: str) -> dict | None:
    parts = token.split(".")
    if len(parts) != 2 or not all(parts):
        return None
    encoded, supplied_signature = parts
    expected_signature = _b64encode(hmac.new(_secret(), encoded.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(supplied_signature, expected_signature):
        return None
    try:
        payload = json.loads(_b64decode(encoded))
    except (ValueError, json.JSONDecodeError):
        return None
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("sub"), str)
        or not isinstance(payload.get("exp"), int)
        or payload["exp"] <= int(time.time())
        or payload["sub"] not in read_customers()
    ):
        return None
    return payload
