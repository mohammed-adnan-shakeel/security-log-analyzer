from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser
from app.core.audit import write_audit
from app.core.config import settings
from app.core.rate_limit import SlidingWindowLimiter, rate_limit_dep
from app.database.connection import get_db
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

login_limiter = SlidingWindowLimiter(
    max_requests=settings.auth_login_max_requests,
    window_seconds=settings.auth_login_window_seconds,
)

register_limiter = SlidingWindowLimiter(
    max_requests=settings.auth_register_max_requests,
    window_seconds=settings.auth_register_window_seconds,
)

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dep(register_limiter))],
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    user = await auth_service.register_user(db, payload)
    await write_audit(
        db,
        action="auth.register",
        user_id=user.id,
        request=request,
        metadata={"email": user.email},
    )
    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenPair,
    dependencies=[Depends(rate_limit_dep(login_limiter))],
)
async def login(
    payload: LoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPair:
    try:
        user = await auth_service.authenticate(db, payload.email, payload.password)
    except HTTPException as exc:
        # Audit before raising — the row must persist even though the
        # request fails. `authenticate` did not commit anything.
        await write_audit(
            db,
            action="auth.login_failed",
            request=request,
            metadata={"email": payload.email, "reason": str(exc.detail)},
        )
        raise
    tokens = await auth_service.issue_token_pair(db, user)
    await write_audit(db, action="auth.login", user_id=user.id, request=request)
    return TokenPair(**tokens)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    payload: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPair:
    tokens = await auth_service.rotate_refresh_token(db, payload.refresh_token)
    return TokenPair(**tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: RefreshRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    user_id = await auth_service.revoke_refresh_token(db, payload.refresh_token)
    await write_audit(
        db, action="auth.logout", user_id=user_id, request=request
    )


@router.get("/me", response_model=UserResponse)
async def me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)