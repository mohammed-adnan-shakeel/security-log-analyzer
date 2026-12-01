
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentMembership, CurrentSource, require_role
from app.core.audit import write_audit
from app.database.connection import get_db
from app.schemas.source import (
    CredentialIssuedResponse,
    CredentialMetadataResponse,
    HeartbeatRequest,
    HeartbeatResponse,
    SourceCreateRequest,
    SourceCreateResponse,
    SourceResponse,
    SourceUpdateRequest,
)
from app.services import source_service


# Two routers under the same module:
#   1. User-facing (JWT + org membership)
#   2. Collector-facing (API key) — mounted at top level, not under /organizations

router = APIRouter(tags=["sources"])
collector_router = APIRouter(prefix="/sources", tags=["sources:collector"])


def _source_response(source) -> SourceResponse:
    return SourceResponse(
        id=source.id,
        name=source.name,
        hostname=source.hostname,
        platform=source.platform,
        agent_version=source.agent_version,
        status=source_service.compute_status(source),
        last_heartbeat=source.last_heartbeat,
        last_event_at=source.last_event_at,
        created_at=source.created_at,
    )


# --------------------------------------------------------------------------
# User-facing endpoints
# --------------------------------------------------------------------------


@router.post(
    "/organizations/{org_id}/sources",
    response_model=SourceCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new monitoring source (returns one-time API key)",
)
async def create_source(
    payload: SourceCreateRequest,
    request: Request,
    _admin: Annotated[object, Depends(require_role("admin"))],
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SourceCreateResponse:
    source, credential, raw_key = await source_service.create_source(
        db,
        organization_id=membership.organization_id,
        name=payload.name,
        hostname=payload.hostname,
        platform=payload.platform,
    )

    await write_audit(
        db,
        action="source.create",
        request=request,
        user_id=membership.user_id,
        organization_id=membership.organization_id,
        resource_type="source",
        resource_id=source.id,
        metadata={"name": source.name},
    )

    return SourceCreateResponse(
        source=_source_response(source),
        initial_credential=CredentialIssuedResponse(
            credential_id=credential.id,
            key=raw_key,
            key_prefix=credential.key_prefix,
            created_at=credential.created_at,
        ),
    )


@router.get(
    "/organizations/{org_id}/sources",
    response_model=list[SourceResponse],
    summary="List monitoring sources",
)
async def list_sources(
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SourceResponse]:
    sources = await source_service.list_sources(
        db, membership.organization_id
    )
    return [_source_response(source) for source in sources]


@router.get(
    "/organizations/{org_id}/sources/{source_id}",
    response_model=SourceResponse,
)
async def get_source(
    source_id: uuid.UUID,
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SourceResponse:
    source = await source_service.get_source(
        db, membership.organization_id, source_id
    )
    return _source_response(source)


@router.patch(
    "/organizations/{org_id}/sources/{source_id}",
    response_model=SourceResponse,
)
async def update_source(
    source_id: uuid.UUID,
    payload: SourceUpdateRequest,
    _admin: Annotated[object, Depends(require_role("admin"))],
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SourceResponse:
    source = await source_service.get_source(
        db, membership.organization_id, source_id
    )

    if payload.name is not None:
        source.name = payload.name

    if payload.hostname is not None:
        source.hostname = payload.hostname

    if payload.platform is not None:
        source.platform = payload.platform

    await db.commit()
    await db.refresh(source)

    return _source_response(source)


@router.delete(
    "/organizations/{org_id}/sources/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_source(
    source_id: uuid.UUID,
    request: Request,
    _admin: Annotated[object, Depends(require_role("admin"))],
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    source = await source_service.get_source(
        db, membership.organization_id, source_id
    )

    name = source.name

    await source_service.delete_source(
        db, membership.organization_id, source_id
    )

    await write_audit(
        db,
        action="source.delete",
        request=request,
        user_id=membership.user_id,
        organization_id=membership.organization_id,
        resource_type="source",
        resource_id=source_id,
        metadata={"name": name},
    )


@router.post(
    "/organizations/{org_id}/sources/{source_id}/credentials",
    response_model=CredentialIssuedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Rotate credential — revokes old, returns new key (shown once)",
)
async def rotate_credential(
    source_id: uuid.UUID,
    request: Request,
    _admin: Annotated[object, Depends(require_role("admin"))],
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CredentialIssuedResponse:
    source = await source_service.get_source(
        db, membership.organization_id, source_id
    )

    credential, raw_key = await source_service.rotate_credential(db, source)

    await write_audit(
        db,
        action="source.rotate_credential",
        request=request,
        user_id=membership.user_id,
        organization_id=membership.organization_id,
        resource_type="source",
        resource_id=source.id,
        metadata={"credential_id": str(credential.id)},
    )

    return CredentialIssuedResponse(
        credential_id=credential.id,
        key=raw_key,
        key_prefix=credential.key_prefix,
        created_at=credential.created_at,
    )


@router.get(
    "/organizations/{org_id}/sources/{source_id}/credentials",
    response_model=list[CredentialMetadataResponse],
)
async def list_credentials(
    source_id: uuid.UUID,
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[CredentialMetadataResponse]:
    # Ensures caller has access to the organization and source.
    await source_service.get_source(
        db, membership.organization_id, source_id
    )

    creds = await source_service.list_credentials(db, source_id)

    return [
        CredentialMetadataResponse.model_validate(credential)
        for credential in creds
    ]


@router.delete(
    "/organizations/{org_id}/sources/{source_id}/credentials/{credential_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def revoke_credential(
    source_id: uuid.UUID,
    credential_id: uuid.UUID,
    _admin: Annotated[object, Depends(require_role("admin"))],
    membership: CurrentMembership,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await source_service.get_source(
        db, membership.organization_id, source_id
    )

    await source_service.revoke_credential(
        db, source_id, credential_id
    )


# --------------------------------------------------------------------------
# Collector-facing endpoints (API key authentication)
# --------------------------------------------------------------------------


@collector_router.post(
    "/heartbeat",
    response_model=HeartbeatResponse,
    summary="Collector heartbeat — proves liveness and updates last_heartbeat",
)
async def heartbeat(
    payload: HeartbeatRequest,
    source: CurrentSource,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> HeartbeatResponse:
    server_time = await source_service.record_heartbeat(
        db, source, payload.agent_version
    )

    return HeartbeatResponse(
        status="ok",
        server_time=server_time,
    )
