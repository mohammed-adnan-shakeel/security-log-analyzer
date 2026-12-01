import uuid

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from datetime import datetime, timezone
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

# Use JSONB on Postgres (per V2 schema) and fall back to generic JSON on
# other dialects (SQLite test harness).
_JSONB = JSON().with_variant(JSONB(), "postgresql")


class SecurityEvent(Base):
    __tablename__ = "security_events"
    __table_args__ = (
        # event_uid is computed as SHA-256 of the canonical event tuple,
        # unique per tenant. Phase 4 will additionally tie each event to a
        # monitoring source, but the (org, uid) uniqueness remains valid.
        UniqueConstraint("organization_id", "event_uid", name="uq_events_org_uid"),
        Index("ix_events_org_ts", "organization_id", "event_timestamp"),
        Index("ix_events_org_type_ts", "organization_id", "event_type", "event_timestamp"),
        Index("ix_events_org_ip", "organization_id", "source_ip"),
        Index("ix_events_org_user", "organization_id", "username"),
        Index("ix_events_processed_at", "processed_at", "received_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("monitoring_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingestion_batches.id", ondelete="SET NULL"), nullable=True
    )

    event_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    destination_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hostname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    service: Mapped[str | None] = mapped_column(String(64), nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="info")
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_event: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_data: Mapped[dict] = mapped_column(_JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )