"""Security headers middleware — §15.3.8 (headers requirement)."""
import pytest
from httpx import AsyncClient

from app.core.config import settings


@pytest.mark.asyncio
async def test_baseline_headers_present(client: AsyncClient):
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'none'" in resp.headers["content-security-policy"]


@pytest.mark.asyncio
async def test_hsts_present_in_production(
    client: AsyncClient, monkeypatch
):
    monkeypatch.setattr(settings, "environment", "production")
    resp = await client.get("/api/v1/health")
    assert "strict-transport-security" in resp.headers
    assert "max-age=31536000" in resp.headers["strict-transport-security"]


@pytest.mark.asyncio
async def test_hsts_absent_in_development(client: AsyncClient):
    # Default environment in tests is "development"
    assert settings.environment == "development"
    resp = await client.get("/api/v1/health")
    assert "strict-transport-security" not in resp.headers