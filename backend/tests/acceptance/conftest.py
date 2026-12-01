"""Shared fixtures for acceptance tests.

Fixtures here produce *state* (a registered admin with an org, an analyst
with membership) so tests can assert on outcomes without re-deriving setup
inline. The root `tests/conftest.py` provides `client` and `db_session`.
"""
import uuid

import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.organization import OrganizationMember
from app.models.user import User

PW_ADMIN = "very-secure-password-123"
PW_ANALYST = "analyst-password-456"


@pytest_asyncio.fixture
async def admin_setup(client: AsyncClient) -> tuple[str, str]:
    """Register an admin user, create an org. Returns ``(token, org_id)``."""
    email = f"admin-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PW_ADMIN, "full_name": "Admin"},
    )
    login = (
        await client.post(
            "/api/v1/auth/login", json={"email": email, "password": PW_ADMIN}
        )
    ).json()
    token = login["access_token"]
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": f"AC-{uuid.uuid4().hex[:8]}"},
            headers={"Authorization": f"Bearer {token}"},
        )
    ).json()
    return token, org["id"]


@pytest_asyncio.fixture
async def analyst_setup(
    client: AsyncClient, db_session: AsyncSession
) -> tuple[str, str, str]:
    """Admin creates org, then an analyst is added as a member.

    Returns ``(analyst_token, org_id, admin_token)``. The analyst is
    inserted directly via the DB because V1 has no invite endpoint —
    this mirrors exactly what a future "add member" endpoint would do.
    """
    # 1. Admin + org
    admin_email = f"admin-{uuid.uuid4().hex[:8]}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": admin_email, "password": PW_ADMIN, "full_name": "Admin"},
    )
    admin_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": admin_email, "password": PW_ADMIN},
        )
    ).json()
    admin_token = admin_login["access_token"]
    org = (
        await client.post(
            "/api/v1/organizations",
            json={"name": f"AC-{uuid.uuid4().hex[:8]}"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
    ).json()
    org_id = org["id"]

    # 2. Analyst user
    analyst_email = f"analyst-{uuid.uuid4().hex[:8]}@example.com"
    analyst = User(
        email=analyst_email,
        password_hash=hash_password(PW_ANALYST),
        full_name="Analyst",
    )
    db_session.add(analyst)
    await db_session.flush()

    # 3. Membership with role=analyst
    db_session.add(
        OrganizationMember(
            organization_id=uuid.UUID(org_id),
            user_id=analyst.id,
            role="analyst",
        )
    )
    await db_session.commit()

    # 4. Login as analyst
    analyst_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": analyst_email, "password": PW_ANALYST},
        )
    ).json()
    return analyst_login["access_token"], org_id, admin_token