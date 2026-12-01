import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.event import EventResponse

AlertStatusLiteral = Literal[
    "acknowledged", "investigating", "resolved", "false_positive"
]


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_id: uuid.UUID
    rule_code: str
    title: str
    description: str | None
    severity: str
    status: str
    source_ip: str | None
    username: str | None
    first_seen: datetime
    last_seen: datetime
    event_count: int
    created_at: datetime
    updated_at: datetime


class AlertListResponse(BaseModel):
    items: list[AlertResponse]
    total: int
    limit: int
    offset: int


class AlertStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: AlertStatusLiteral


class AlertTimelineItem(BaseModel):
    event: EventResponse
    linked_at: datetime


class AlertTimelineResponse(BaseModel):
    alert: AlertResponse
    items: list[AlertTimelineItem]