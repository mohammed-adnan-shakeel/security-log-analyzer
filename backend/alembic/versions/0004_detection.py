"""detection rules, alerts, alert_events; security_events.processed_at

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-30
"""
import uuid as _uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Frozen copy of the Phase 5 seed set. If defaults change in a later
# release, add a new migration — never edit this one.
_SEED_RULES = [
    {
        "rule_code": "SSH_BRUTE_FORCE",
        "name": "SSH Brute Force",
        "description": (
            "Repeated failed authentication attempts from a single source "
            "IP against a single account within a time window."
        ),
        "threshold": 5,
        "time_window_seconds": 300,
        "severity": "high",
        "attack_technique": "T1110.001",
    },
    {
        "rule_code": "PASSWORD_SPRAY",
        "name": "Password Spraying",
        "description": (
            "Failed authentication attempts against multiple distinct "
            "accounts from a single source IP within a time window."
        ),
        "threshold": 10,
        "time_window_seconds": 600,
        "severity": "high",
        "attack_technique": "T1110.003",
    },
    {
        "rule_code": "LOGIN_AFTER_FAILURE",
        "name": "Failed Logins Followed by Success",
        "description": (
            "Successful authentication preceded by multiple failures for "
            "the same account from the same source IP."
        ),
        "threshold": 3,
        "time_window_seconds": 600,
        "severity": "high",
        "attack_technique": "T1078",
    },
    {
        "rule_code": "PRIVILEGE_CHANGE",
        "name": "Privilege Escalation",
        "description": (
            "A non-privileged account acquired access to a privileged "
            "account via sudo/su or equivalent."
        ),
        "threshold": 1,
        "time_window_seconds": 300,
        "severity": "high",
        "attack_technique": "T1548",
    },
]


def upgrade() -> None:
    op.add_column(
        "security_events",
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_security_events_processed_at",
        "security_events",
        ["processed_at", "received_at"],
    )

    op.create_table(
        "detection_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "conditions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("threshold", sa.Integer(), nullable=False),
        sa.Column("time_window_seconds", sa.Integer(), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("attack_technique", sa.String(64), nullable=True),
        sa.Column(
            "enabled", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint("organization_id", "rule_code", name="uq_rules_org_code"),
    )
    op.create_index(
        "ix_detection_rules_organization_id",
        "detection_rules",
        ["organization_id"],
    )

    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_code", sa.String(64), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("dedup_key", sa.String(64), nullable=False, unique=True),
        sa.Column("source_ip", sa.String(45), nullable=True),
        sa.Column("username", sa.String(255), nullable=True),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["rule_id"], ["detection_rules.id"], ondelete="RESTRICT"
        ),
    )
    op.create_index("ix_alerts_organization_id", "alerts", ["organization_id"])
    op.create_index(
        "ix_alerts_org_status", "alerts", ["organization_id", "status"]
    )
    op.create_index(
        "ix_alerts_org_severity", "alerts", ["organization_id", "severity"]
    )
    op.create_index(
        "ix_alerts_org_created", "alerts", ["organization_id", "created_at"]
    )

    op.create_table(
        "alert_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["event_id"], ["security_events.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint("alert_id", "event_id", name="uq_alert_event"),
    )
    op.create_index("ix_alert_events_alert_id", "alert_events", ["alert_id"])
    op.create_index("ix_alert_events_event_id", "alert_events", ["event_id"])

    _seed_existing_orgs(op.get_bind())


def downgrade() -> None:
    op.drop_table("alert_events")
    op.drop_table("alerts")
    op.drop_table("detection_rules")
    op.drop_index("ix_security_events_processed_at", table_name="security_events")
    op.drop_column("security_events", "processed_at")


def _seed_existing_orgs(conn) -> None:
    """Seed defaults for any org that existed before this migration."""
    orgs = conn.execute(sa.text("SELECT id FROM organizations")).fetchall()
    insert_sql = sa.text(
        """
        INSERT INTO detection_rules
            (id, organization_id, rule_code, name, description, conditions,
             threshold, time_window_seconds, severity, attack_technique,
             enabled, created_at, updated_at)
        VALUES
            (:id, :org_id, :code, :name, :desc, '{}'::jsonb,
             :thresh, :window, :sev, :attack, true, NOW(), NOW())
        ON CONFLICT (organization_id, rule_code) DO NOTHING
        """
    )
    for (org_id,) in orgs:
        for seed in _SEED_RULES:
            conn.execute(
                insert_sql,
                {
                    "id": str(_uuid.uuid4()),
                    "org_id": str(org_id),
                    "code": seed["rule_code"],
                    "name": seed["name"],
                    "desc": seed["description"],
                    "thresh": seed["threshold"],
                    "window": seed["time_window_seconds"],
                    "sev": seed["severity"],
                    "attack": seed["attack_technique"],
                },
            )