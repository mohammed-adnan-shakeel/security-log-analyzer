"""Rate limiting — §15.3.8."""
import uuid

import pytest
from httpx import AsyncClient

PW = "very-secure-password-123"


@pytest.mark.asyncio
async def test_login_rate_limited(client: AsyncClient):
    from app.api.v1.auth import login_limiter

    email = f"rl-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW, "full_name": "RL"},
    )
    login_limiter.reset()

    # 10 attempts allowed (all failing after first)
    for _ in range(login_limiter.max_requests):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "wrong-password-12345"},
        )
        assert resp.status_code == 401

    # 11th rejected
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "wrong-password-12345"},
    )
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
    assert resp.json()["detail"].startswith("Too many requests")


@pytest.mark.asyncio
async def test_register_rate_limited(client: AsyncClient):
    from app.api.v1.auth import register_limiter

    register_limiter.reset()

    # 5 registrations allowed
    for i in range(register_limiter.max_requests):
        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"reg-{i}-{uuid.uuid4().hex[:6]}@example.com",
                "password": PW,
                "full_name": "R",
            },
        )
        assert resp.status_code == 201

    # 6th rejected
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"reg-6-{uuid.uuid4().hex[:6]}@example.com",
            "password": PW,
            "full_name": "R",
        },
    )
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers