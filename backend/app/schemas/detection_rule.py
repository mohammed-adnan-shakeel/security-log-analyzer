import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SeverityLiteral = Literal["low", "medium", "high", "critical"]


class DetectionRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_code: str
    name: str
    description: str | None
    threshold: int
    time_window_seconds: int
    severity: str
    attack_technique: str | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


class DetectionRuleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    threshold: int | None = Field(default=None, ge=1, le=1000)
    time_window_seconds: int | None = Field(default=None, ge=30, le=86400)
    severity: SeverityLiteral | None = None