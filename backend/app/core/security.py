"""Password hashing (PBKDF2, stdlib only) and JWT access tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from app.config import settings

_ITERATIONS = 240_000
_ALGO = "HS256"


def _load_secret() -> str:
    if settings.SECRET_KEY:
        return settings.SECRET_KEY
    path = settings.DATA_DIR / "secret.key"
    if path.exists():
        return path.read_text().strip()
    key = secrets.token_urlsafe(48)
    path.write_text(key)
    return key


SECRET_KEY = _load_secret()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2${_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, hashed: str) -> bool:
    try:
        _, iters, salt_b64, digest_b64 = hashed.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iters))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except Exception:
        return False


def create_access_token(user_id: int, role: str) -> str:
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=settings.ACCESS_TOKEN_HOURS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=_ALGO)


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Decode a user session token (camera ingest tokens are rejected here)."""
    payload = _decode(token)
    if not payload or payload.get("scope"):
        return None
    return payload


def create_ingest_token(camera_id: int, hours: int = 24) -> str:
    """Token that only allows pushing frames to one phone-browser camera (used in QR links)."""
    payload = {"sub": f"camera:{camera_id}", "scope": "ingest", "cam": camera_id,
               "exp": datetime.now(timezone.utc) + timedelta(hours=hours)}
    return jwt.encode(payload, SECRET_KEY, algorithm=_ALGO)


def ingest_token_camera(token: str) -> int | None:
    payload = _decode(token)
    if payload and payload.get("scope") == "ingest":
        return int(payload.get("cam", 0)) or None
    return None


def _decode(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[_ALGO])
    except jwt.PyJWTError:
        return None
