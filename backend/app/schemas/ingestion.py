"""API schemas for upload and batch tracking."""
import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class IngestionKind(str, Enum):
    UPLOAD = "upload"
    API = "api"
    COLLECTOR = "collector"


class IngestionStatus(str, Enum):
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class IngestionBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_uid: str
    kind: str
    filename: str | None
    resolved_format: str | None
    received_count: int
    accepted_count: int
    rejected_count: int
    status: str
    error_message: str | None
    received_at: datetime
    completed_at: datetime | None


class UploadResponse(BaseModel):
    batch: IngestionBatchResponse
    # Bounded sample of parser errors so we don't dump thousands in the
    # HTTP response. Full error list is intentionally not persisted.
    error_sample: list[str]


class CollectorEvent(BaseModel):
    """One raw log line submitted by a collector.

    ``format`` selects the server-side parser. Only ``linux_auth`` is
    supported in V1; the field exists so V2 can add Windows/network
    sources without changing the wire protocol.
    """

    model_config = ConfigDict(extra="forbid")

    format: str = Field(default="linux_auth", max_length=32)
    raw_line: str = Field(min_length=1, max_length=4096)
    file_hint: str | None = Field(default=None, max_length=255)


class CollectorBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_uid: str = Field(min_length=8, max_length=64)
    events: list[CollectorEvent] = Field(min_length=1, max_length=1000)


class CollectorBatchResponse(BaseModel):
    batch: IngestionBatchResponse
    error_sample: list[str]