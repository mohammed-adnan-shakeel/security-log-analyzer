"""Aggregate model imports so Alembic metadata is complete."""
from app.database.base import Base
from app.models.alert import Alert
from app.models.alert_event import AlertEvent
from app.models.audit_log import AuditLog
from app.models.collector_credential import CollectorCredential
from app.models.detection_rule import DetectionRule
from app.models.ingestion_batch import IngestionBatch
from app.models.monitoring_source import MonitoringSource
from app.models.organization import Organization, OrganizationMember
from app.models.refresh_token import RefreshToken
from app.models.security_event import SecurityEvent
from app.models.user import User

__all__ = [
    "Base",
    "User",
    "Organization",
    "OrganizationMember",
    "RefreshToken",
    "SecurityEvent",
    "IngestionBatch",
    "MonitoringSource",
    "CollectorCredential",
    "DetectionRule",
    "Alert",
    "AlertEvent",
    "AuditLog",
]