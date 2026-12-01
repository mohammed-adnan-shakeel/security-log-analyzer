"""extend monitoring_sources, add collector_credentials

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "monitoring_sources",
        sa.Column("agent_version", sa.String(32), nullable=True),
    )
    op.add_column(
        "monitoring_sources",
        sa.Column("last_heartbeat", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "monitoring_sources",
        sa.Column("last_event_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "monitoring_sources",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "collector_credentials",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["source_id"], ["monitoring_sources.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_collector_credentials_source_id",
        "collector_credentials",
        ["source_id"],
    )
    op.create_index(
        "ix_collector_credentials_key_hash",
        "collector_credentials",
        ["key_hash"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_table("collector_credentials")
    op.drop_column("monitoring_sources", "updated_at")
    op.drop_column("monitoring_sources", "last_event_at")
    op.drop_column("monitoring_sources", "last_heartbeat")
    op.drop_column("monitoring_sources", "agent_version")