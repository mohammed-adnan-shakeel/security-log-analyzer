"""Flow 6: session lifecycle — login, refresh rotation, logout."""
import pytest

from tests.e2e.conftest import (
    E2E_PASSWORD,
    auth,
    register_and_login,
    unique_email,
)

pytestmark = pytest.mark.e2e


@pytest.mark.asyncio
async def test_flow_refresh_rotation_invalidates_old_token(client):
    email, token = await register_and_login(client)
    # Login again to get the refresh token (register_and_login only returns access)
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": E2E_PASSWORD}
    )
    assert login.status_code == 200
    first_refresh = login.json()["refresh_token"]

    # Refresh returns a new pair
    r1 = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first_refresh}
    )
    assert r1.status_code == 200
    second_refresh = r1.json()["refresh_token"]
    assert second_refresh != first_refresh

    # The old refresh token is now invalid (rotation)
    r2 = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first_refresh}
    )
    assert r2.status_code == 401

    # The new one still works
    r3 = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": second_refresh}
    )
    assert r3.status_code == 200


@pytest.mark.asyncio
async def test_flow_logout_revokes_refresh_token(client):
    email = unique_email()
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": E2E_PASSWORD, "full_name": "E2E"},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": E2E_PASSWORD}
    )
    refresh = login.json()["refresh_token"]

    # Logout
    resp = await client.post(
        "/api/v1/auth/logout", json={"refresh_token": refresh}
    )
    assert resp.status_code == 204

    # Refresh fails
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh}
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_flow_access_token_still_valid_after_logout(client):
    """Documented V1 limitation: logout revokes the refresh token, but the
    already-issued access token remains valid until expiry. A future
    deny-list would change this test.
    """
    email = unique_email()
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": E2E_PASSWORD, "full_name": "E2E"},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": E2E_PASSWORD}
    )
    token = login.json()["access_token"]
    refresh = login.json()["refresh_token"]

    await client.post("/api/v1/auth/logout", json={"refresh_token": refresh})

    # Access token still works — this is the accepted V1 behavior
    me = await client.get("/api/v1/auth/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["email"] == email