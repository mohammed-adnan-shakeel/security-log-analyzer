"""Rule unit tests — evaluate rules directly without HTTP or worker."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.detection import RuleContext
from app.detection.rules.brute_force import BruteForceRule
from app.detection.rules.password_spray import PasswordSprayRule
from app.detection.rules.privilege_change import PrivilegeChangeRule
from app.detection.rules.suspicious_login import SuspiciousLoginRule
from app.models.organization import Organization
from app.models.security_event import SecurityEvent

NOW = datetime(2026, 11, 30, 10, 0, 0, tzinfo=timezone.utc)


async def _make_org(db_session: AsyncSession) -> uuid.UUID:
    org = Organization(id=uuid.uuid4(), name=f"Org {uuid.uuid4().hex[:6]}")
    db_session.add(org)
    await db_session.commit()
    return org.id


async def _add_event(
    db_session: AsyncSession,
    *,
    org_id: uuid.UUID,
    event_type: str,
    ts: datetime,
    username: str | None = None,
    source_ip: str | None = None,
    target_user: str | None = None,
) -> SecurityEvent:
    attrs = {"target_user": target_user} if target_user else {}
    ev = SecurityEvent(
        organization_id=org_id,
        event_uid=uuid.uuid4().hex,
        event_timestamp=ts,
        event_type=event_type,
        severity="low",
        source_ip=source_ip,
        username=username,
        message="test",
        normalized_data={"attributes": attrs},
    )
    db_session.add(ev)
    await db_session.commit()
    await db_session.refresh(ev)
    return ev


def _ctx(org_id: uuid.UUID, rule_code: str, threshold: int, window: int, severity: str = "high"):
    return RuleContext(
        rule_id=uuid.uuid4(),
        organization_id=org_id,
        rule_code=rule_code,
        threshold=threshold,
        time_window_seconds=window,
        severity=severity,
        conditions={},
    )


# --------------------------------------------------------------------------
# Brute force
# --------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_brute_force_triggers_at_threshold(db_session: AsyncSession):
    org = await _make_org(db_session)
    for i in range(3):
        await _add_event(
            db_session, org_id=org, event_type="authentication_failure",
            ts=NOW + timedelta(seconds=i), username="admin",
            source_ip="192.0.2.15",
        )
    trigger = await _add_event(
        db_session, org_id=org, event_type="authentication_failure",
        ts=NOW + timedelta(seconds=4), username="admin", source_ip="192.0.2.15",
    )
    rule = BruteForceRule(_ctx(org, "SSH_BRUTE_FORCE", 3, 300))
    cand = await rule.evaluate(db_session, trigger)
    assert cand is not None
    assert len(cand.evidence_event_ids) == 4
    assert cand.source_ip == "192.0.2.15"
    assert cand.username == "admin"


@pytest.mark.asyncio
async def test_brute_force_below_threshold(db_session: AsyncSession):
    org = await _make_org(db_session)
    trigger = await _add_event(
        db_session, org_id=org, event_type="authentication_failure",
        ts=NOW, username="admin", source_ip="192.0.2.15",
    )
    rule = BruteForceRule(_ctx(org, "SSH_BRUTE_FORCE", 5, 300))
    assert await rule.evaluate(db_session, trigger) is None


@pytest.mark.asyncio
async def test_brute_force_respects_window(db_session: AsyncSession):
    org = await _make_org(db_session)
    # 5 failures, but spread 10 minutes apart — outside 300s window
    for i in range(5):
        await _add_event(
            db_session, org_id=org, event_type="authentication_failure",
            ts=NOW + timedelta(minutes=i * 10),
            username="admin", source_ip="192.0.2.15",
        )
    trigger = (await db_session.execute(
        __import__("sqlalchemy").select(SecurityEvent)
        .where(SecurityEvent.organization_id == org)
        .order_by(SecurityEvent.event_timestamp.desc()).limit(1)
    )).scalar_one()
    rule = BruteForceRule(_ctx(org, "SSH_BRUTE_FORCE", 5, 300))
    assert await rule.evaluate(db_session, trigger) is None


@pytest.mark.asyncio
async def test_brute_force_different_source_does_not_match(db_session: AsyncSession):
    org = await _make_org(db_session)
    for i in range(5):
        await _add_event(
            db_session, org_id=org, event_type="authentication_failure",
            ts=NOW + timedelta(seconds=i),
            username="admin", source_ip="198.51.100.1",
        )
    trigger = await _add_event(
        db_session, org_id=org, event_type="authentication_failure",
        ts=NOW + timedelta(seconds=6), username="admin", source_ip="192.0.2.15",
    )
    rule = BruteForceRule(_ctx(org, "SSH_BRUTE_FORCE", 5, 300))
    assert await rule.evaluate(db_session, trigger) is None


# --------------------------------------------------------------------------
# Password spray
# --------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_password_spray_counts_distinct_accounts(db_session: AsyncSession):
    org = await _make_org(db_session)
    for i, name in enumerate(["alice", "bob", "carol", "dave"]):
        await _add_event(
            db_session, org_id=org, event_type="authentication_failure",
            ts=NOW + timedelta(seconds=i), username=name, source_ip="192.0.2.15",
        )
    trigger = await _add_event(
        db_session, org_id=org, event_type="authentication_failure",
        ts=NOW + timedelta(seconds=5), username="erin", source_ip="192.0.2.15",
    )
    rule = PasswordSprayRule(_ctx(org, "PASSWORD_SPRAY", 5, 600))
    cand = await rule.evaluate(db_session, trigger)
    assert cand is not None
    assert len({e for e in cand.evidence_event_ids}) == 5


@pytest.mark.asyncio
async def test_password_spray_ignores_repeated_same_user(db_session: AsyncSession):
    """5 attempts on the *same* user must not fire spray — that's brute force."""
    org = await _make_org(db_session)
    for i in range(5):
        await _add_event(
            db_session, org_id=org, event_type="authentication_failure",
            ts=NOW + timedelta(seconds=i), username="admin",
            source_ip="192.0.2.15",
        )
    trigger = (await db_session.execute(
        __import__("sqlalchemy").select(SecurityEvent)
        .where(SecurityEvent.organization_id == org)
        .order_by(SecurityEvent.event_timestamp.desc()).limit(1)
    )).scalar_one()
    rule = PasswordSprayRule(_ctx(org, "PASSWORD_SPRAY", 5, 600))
    assert await rule.evaluate(db_session, trigger) is None


# --------------------------------------------------------------------------
# Suspicious login
# --------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_login_after_failures_triggers(db_session: AsyncSession):
    org = await _make_org(db_session)
    for i in range(3):
        await _add_event(
            db_session, org_id=org, event_type="authentication_failure",
            ts=NOW + timedelta(seconds=i), username="admin",
            source_ip="192.0.2.15",
        )
    success = await _add_event(
        db_session, org_id=org, event_type="authentication_success",
        ts=NOW + timedelta(seconds=5), username="admin", source_ip="192.0.2.15",
    )
    rule = SuspiciousLoginRule(_ctx(org, "LOGIN_AFTER_FAILURE", 3, 600))
    cand = await rule.evaluate(db_session, success)
    assert cand is not None
    assert len(cand.evidence_event_ids) == 4  # 3 failures + success
    assert success.id in cand.evidence_event_ids


@pytest.mark.asyncio
async def test_login_success_without_failures_does_not_trigger(db_session: AsyncSession):
    org = await _make_org(db_session)
    success = await _add_event(
        db_session, org_id=org, event_type="authentication_success",
        ts=NOW, username="admin", source_ip="192.0.2.15",
    )
    rule = SuspiciousLoginRule(_ctx(org, "LOGIN_AFTER_FAILURE", 3, 600))
    assert await rule.evaluate(db_session, success) is None


@pytest.mark.asyncio
async def test_login_success_from_different_ip_does_not_correlate(db_session: AsyncSession):
    org = await _make_org(db_session)
    for i in range(3):
        await _add_event(
            db_session, org_id=org, event_type="authentication_failure",
            ts=NOW + timedelta(seconds=i), username="admin",
            source_ip="198.51.100.1",
        )
    success = await _add_event(
        db_session, org_id=org, event_type="authentication_success",
        ts=NOW + timedelta(seconds=5), username="admin", source_ip="192.0.2.15",
    )
    rule = SuspiciousLoginRule(_ctx(org, "LOGIN_AFTER_FAILURE", 3, 600))
    assert await rule.evaluate(db_session, success) is None


# --------------------------------------------------------------------------
# Privilege change
# --------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_privilege_change_to_root_triggers(db_session: AsyncSession):
    org = await _make_org(db_session)
    ev = await _add_event(
        db_session, org_id=org, event_type="privilege_change",
        ts=NOW, username="alice", target_user="root",
    )
    rule = PrivilegeChangeRule(_ctx(org, "PRIVILEGE_CHANGE", 1, 300))
    cand = await rule.evaluate(db_session, ev)
    assert cand is not None
    assert cand.username == "alice"


@pytest.mark.asyncio
async def test_privilege_change_ignores_non_privileged_target(db_session: AsyncSession):
    org = await _make_org(db_session)
    ev = await _add_event(
        db_session, org_id=org, event_type="privilege_change",
        ts=NOW, username="alice", target_user="alice",
    )
    rule = PrivilegeChangeRule(_ctx(org, "PRIVILEGE_CHANGE", 1, 300))
    assert await rule.evaluate(db_session, ev) is None


@pytest.mark.asyncio
async def test_privilege_change_ignores_self_escalation(db_session: AsyncSession):
    """root running sudo — actor == target → not escalation."""
    org = await _make_org(db_session)
    ev = await _add_event(
        db_session, org_id=org, event_type="privilege_change",
        ts=NOW, username="root", target_user="root",
    )
    rule = PrivilegeChangeRule(_ctx(org, "PRIVILEGE_CHANGE", 1, 300))
    assert await rule.evaluate(db_session, ev) is None