"""security_events, ingestion_batches, monitoring_sources stub

Creates monitoring_sources as a *minimal* table so the FKs from events
and batches resolve. Phase 4 extends this table (adds status,
agent_version, last_heartbeat) and adds collector_credentials.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "monitoring_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("hostname", sa.String(255), nullable=True),
        sa.Column("platform", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint("organization_id", "name", name="uq_sources_org_name"),
    )
    op.create_index(
        "ix_monitoring_sources_organization_id",
        "monitoring_sources",
        ["organization_id"],
    )

    op.create_table(
        "ingestion_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("batch_uid", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False, server_default="upload"),
        sa.Column("filename", sa.String(255), nullable=True),
        sa.Column("resolved_format", sa.String(20), nullable=True),
        sa.Column("received_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="processing"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["monitoring_sources.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.UniqueConstraint("organization_id", "batch_uid", name="uq_batches_org_uid"),
    )
    op.create_index(
        "ix_ingestion_batches_organization_id",
        "ingestion_batches",
        ["organization_id"],
    )
    op.create_index(
        "ix_ingestion_batches_batch_uid", "ingestion_batches", ["batch_uid"]
    )

    op.create_table(
        "security_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ingestion_batch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_uid", sa.String(64), nullable=False),
        sa.Column("event_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("source_ip", sa.String(45), nullable=True),
        sa.Column("destination_ip", sa.String(45), nullable=True),
        sa.Column("username", sa.String(255), nullable=True),
        sa.Column("hostname", sa.String(255), nullable=True),
        sa.Column("service", sa.String(64), nullable=True),
        sa.Column("severity", sa.String(20), nullable=False, server_default="info"),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("raw_event", sa.Text(), nullable=True),
        sa.Column(
            "normalized_data",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["monitoring_sources.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_batch_id"], ["ingestion_batches.id"], ondelete="SET NULL"
        ),
        sa.UniqueConstraint("organization_id", "event_uid", name="uq_events_org_uid"),
    )
    op.create_index(
        "ix_security_events_organization_id",
        "security_events",
        ["organization_id"],
    )
    op.create_index("ix_security_events_event_type", "security_events", ["event_type"])
    op.create_index(
        "ix_security_events_org_ts",
        "security_events",
        ["organization_id", "event_timestamp"],
    )
    op.create_index(
        "ix_security_events_org_type_ts",
        "security_events",
        ["organization_id", "event_type", "event_timestamp"],
    )
    op.create_index(
        "ix_security_events_org_ip",
        "security_events",
        ["organization_id", "source_ip"],
    )
    op.create_index(
        "ix_security_events_org_user",
        "security_events",
        ["organization_id", "username"],
    )


def downgrade() -> None:
    op.drop_table("security_events")
    op.drop_table("ingestion_batches")
    op.drop_table("monitoring_sources")