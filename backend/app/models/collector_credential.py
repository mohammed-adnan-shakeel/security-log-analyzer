import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class CollectorCredential(Base):
    """API key issued to a collector. Raw key is shown once at creation
    and never stored — only its SHA-256 hash. See ``app/core/collector_keys.py``.

    SHA-256 (not Argon2) is correct here: the raw key has 256 bits of
    entropy, so it cannot be brute-forced. Argon2 would add latency to
    every collector request with no security benefit.
    """

    __tablename__ = "collector_credentials"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("monitoring_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    # First 12 chars of the key (e.g. "sla_AbCdEf") for UI display so operators
    # can identify a credential without revealing it.
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    source: Mapped["MonitoringSource"] = relationship(back_populates="credentials")