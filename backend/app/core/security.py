"""Password hashing (Argon2id) and JWT helpers.

Refresh tokens are opaque random strings. Only their SHA-256 hash is
stored, so a database compromise does not yield usable refresh tokens.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings

# Argon2id is argon2-cffi's default in current versions.
_ph = PasswordHasher()

# Pre-hashed dummy password. Verifying against this when a user does not
# exist gives roughly the same CPU time as a real check, mitigating the
# username-enumeration timing oracle.
_DUMMY_HASH = _ph.hash("timing-equalizer-not-a-real-password")


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def verify_password_dummy() -> None:
    """Burn comparable CPU time when the user does not exist."""
    try:
        _ph.verify(_DUMMY_HASH, "timing-equalizer-attempt")
    except VerifyMismatchError:
        pass


def needs_rehash(password_hash: str) -> bool:
    return _ph.check_needs_rehash(password_hash)


# ---------------------------------------------------------------------------
# Access tokens (JWT)
# ---------------------------------------------------------------------------
def create_access_token(subject: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_token_expire_minutes),
        "type": "access",
    }
    return jwt.encode(
        payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
    )


# ---------------------------------------------------------------------------
# Refresh tokens (opaque, hashed-at-rest)
# ---------------------------------------------------------------------------
def generate_refresh_token() -> tuple[str, str]:
    """Return ``(raw_token, sha256_hex)``. Only the hash is stored."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()