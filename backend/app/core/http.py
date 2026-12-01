"""Shared HTTP helpers."""
from starlette.requests import Request

from app.core.config import settings


def client_ip(request: Request) -> str:
    """Return the client IP, honoring proxy headers only when configured.

    Trusting ``X-Forwarded-For`` unconditionally lets any client spoof their
    IP for rate-limit and audit purposes. ``TRUST_PROXY_HEADERS`` must be
    enabled explicitly (only correct when the app sits behind a known
    reverse proxy that strips inbound X-Forwarded-For).
    """
    if settings.trust_proxy_headers:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            # Leftmost entry is the original client
            return xff.split(",")[0].strip()[:64]
    host = request.client.host if request.client else "unknown"
    return host[:64]