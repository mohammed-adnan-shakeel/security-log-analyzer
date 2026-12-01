import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SourceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    hostname: str | None = Field(default=None, max_length=255)
    platform: str | None = Field(default=None, max_length=64)


class SourceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    hostname: str | None = Field(default=None, max_length=255)
    platform: str | None = Field(default=None, max_length=64)


class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    hostname: str | None
    platform: str | None
    agent_version: str | None
    status: str  # computed — never_connected / online / offline
    last_heartbeat: datetime | None
    last_event_at: datetime | None
    created_at: datetime


class CredentialIssuedResponse(BaseModel):
    """Returned exactly once when a credential is minted. The key is NOT
    stored in the database and cannot be recovered."""

    credential_id: uuid.UUID
    key: str
    key_prefix: str
    created_at: datetime


class CredentialMetadataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key_prefix: str
    created_at: datetime
    revoked_at: datetime | None


class SourceCreateResponse(BaseModel):
    source: SourceResponse
    initial_credential: CredentialIssuedResponse


class HeartbeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_version: str | None = Field(default=None, max_length=32)


class HeartbeatResponse(BaseModel):
    status: str
    server_time: datetime