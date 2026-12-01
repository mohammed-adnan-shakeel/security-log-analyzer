"""Reusable FastAPI dependencies for authentication and authorization.

Tenant isolation rule: any endpoint that touches organization-owned data
must depend on ``CurrentMembership`` (or a ``require_role`` wrapper). The
membership lookup returns 404 when the user has no role in the requested
organization, so callers cannot distinguish "org does not exist" from
"you don't have access" — closing an enumeration channel.
"""
import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Path, status, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.database.connection import get_db
from app.models.organization import OrganizationMember
from app.models.user import User
from app.services import organization_service
from app.models.monitoring_source import MonitoringSource
from app.services import source_service

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer)
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except Exception:  # noqa: BLE001 — pyjwt raises several subclasses
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        ) from None
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not available",
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_org_member(
    org_id: Annotated[uuid.UUID, Path()],
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrganizationMember:
    member = await organization_service.get_membership(db, current_user.id, org_id)
    if member is None:
        # 404 (not 403) so the caller cannot confirm whether the org exists.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not found"
        )
    return member


CurrentMembership = Annotated[OrganizationMember, Depends(get_current_org_member)]


def require_role(*allowed_roles: str):
    """Dependency factory for role-gated endpoints.

    Usage (future phases):
        member: Annotated[OrganizationMember, Depends(require_role("admin"))]
    """

    async def _check(member: CurrentMembership) -> OrganizationMember:
        if member.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return member

    return _check


async def get_current_source(
    db: Annotated[AsyncSession, Depends(get_db)],
    x_collector_key: Annotated[str | None, Header(alias="X-Collector-Key")] = None,
) -> MonitoringSource:
    """Authenticate a collector by API key.

    Uses a dedicated header (not ``Authorization``) so collector traffic
    is trivially distinguishable from user JWT traffic in access logs
    and rate limiters.
    """
    if not x_collector_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing collector key",
            headers={"WWW-Authenticate": "Collector"},
        )
    return await source_service.authenticate_collector(db, x_collector_key)


CurrentSource = Annotated[MonitoringSource, Depends(get_current_source)]