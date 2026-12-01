import pytest
from httpx import AsyncClient

VALID_PW = "very-secure-password-123"


async def _register(client: AsyncClient, email: str = "alice@example.com") -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": VALID_PW, "full_name": "Alice"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _login(client: AsyncClient, email: str = "alice@example.com") -> dict:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": VALID_PW}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_register_and_login(client: AsyncClient):
    user = await _register(client)
    assert user["email"] == "alice@example.com"
    assert user["is_active"] is True

    tokens = await _login(client)
    assert "access_token" in tokens
    assert "refresh_token" in tokens


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient):
    await _register(client)
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "password": "another-valid-password-xyz",
            "full_name": "Alice 2",
        },
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_register_rejects_short_password(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": "short", "full_name": "Bob"},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_rejects_extra_field(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@example.com",
            "password": VALID_PW,
            "full_name": "Bob",
            "role": "admin",  # injection attempt
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    await _register(client)
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "wrong-password-123"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_unknown_user(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "ghost@example.com", "password": VALID_PW},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_requires_auth(client: AsyncClient):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_returns_current_user(client: AsyncClient):
    await _register(client)
    tokens = await _login(client)
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert resp.status_code == 200
    assert resp.json()["email"] == "alice@example.com"


@pytest.mark.asyncio
async def test_refresh_rotates_and_invalidates_old(client: AsyncClient):
    await _register(client)
    tokens = await _login(client)
    old_refresh = tokens["refresh_token"]

    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert resp.status_code == 200
    new_refresh = resp.json()["refresh_token"]
    assert new_refresh != old_refresh

    # Old token must no longer work (rotation).
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_refresh(client: AsyncClient):
    await _register(client)
    tokens = await _login(client)
    refresh = tokens["refresh_token"]

    resp = await client.post(
        "/api/v1/auth/logout", json={"refresh_token": refresh}
    )
    assert resp.status_code == 204

    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh}
    )
    assert resp.status_code == 401