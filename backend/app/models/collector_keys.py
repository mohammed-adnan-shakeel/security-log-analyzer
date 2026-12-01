"""Issuance, hashing and verification of collector API keys.

Key format: ``sla_`` + 43 base64url chars (32 random bytes).
  - ``sla_`` prefix helps secret scanners (GitHub, TruffleHog) detect leaks.
  - The 43-char body is 256 bits of entropy, so SHA-256 hashing is sufficient.
"""
import hashlib
import secrets

KEY_PREFIX = "sla_"
_PREFIX_DISPLAY_LEN = 12  # "sla_" + 8 chars for UI display


def generate_collector_key() -> tuple[str, str, str]:
    """Return ``(raw_key, sha256_hex, display_prefix)``."""
    body = secrets.token_urlsafe(32)[:43]
    raw = KEY_PREFIX + body
    return raw, hash_collector_key(raw), raw[:_PREFIX_DISPLAY_LEN]


def hash_collector_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()