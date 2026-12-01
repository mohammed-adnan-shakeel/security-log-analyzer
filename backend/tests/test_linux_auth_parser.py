"""Synthetic log fixtures (per copilot-instructions §9). No real hostnames
or IPs; documentation prefixes (192.0.2.0/24, 2001:db8::/32) only."""
from datetime import datetime, timezone

import pytest

from app.parsers.linux_auth import LinuxAuthParser

REF = datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc)


def _parse(content: str):
    return LinuxAuthParser(reference_time=REF).parse(content.encode("utf-8"))


def test_failed_password():
    res = _parse(
        "Nov 29 10:30:00 srv-01 sshd[1234]: Failed password for admin "
        "from 192.0.2.15 port 54321 ssh2\n"
    )
    assert res.parsed_count == 1
    ev = res.events[0]
    assert ev.event_type == "authentication_failure"
    assert ev.username == "admin"
    assert ev.source_ip == "192.0.2.15"
    assert ev.hostname == "srv-01"
    assert ev.service == "sshd"
    assert ev.attributes["port"] == "54321"
    assert ev.timestamp == datetime(2026, 11, 29, 10, 30, tzinfo=timezone.utc)


def test_failed_password_invalid_user():
    res = _parse(
        "Nov 29 10:30:01 srv-01 sshd[1234]: Failed password for invalid user "
        "root from 192.0.2.16 port 54322 ssh2\n"
    )
    assert res.events[0].event_type == "authentication_failure_invalid_user"
    assert res.events[0].username == "root"


def test_accepted_password():
    res = _parse(
        "Nov 29 10:30:05 srv-01 sshd[1234]: Accepted password for admin "
        "from 192.0.2.15 port 54323 ssh2\n"
    )
    assert res.events[0].event_type == "authentication_success"


def test_pam_session_open_close():
    res = _parse(
        "Nov 29 10:30:10 srv-01 sshd[1234]: pam_unix(sshd:session): "
        "session opened for user admin by (uid=0)\n"
        "Nov 29 10:35:00 srv-01 sshd[1234]: pam_unix(sshd:session): "
        "session closed for user admin\n"
    )
    assert res.parsed_count == 2
    assert res.events[0].event_type == "session_started"
    assert res.events[1].event_type == "session_ended"


def test_sudo_command():
    res = _parse(
        "Nov 29 10:30:15 srv-01 sudo: admin : TTY=pts/0 ; PWD=/home/admin ; "
        "USER=root ; COMMAND=/usr/bin/apt update\n"
    )
    ev = res.events[0]
    assert ev.event_type == "privilege_change"
    assert ev.username == "admin"
    assert ev.attributes["target_user"] == "root"
    assert "apt update" in ev.attributes["command"]


def test_pam_auth_failure_captures_rhost():
    res = _parse(
        "Nov 29 10:30:20 srv-01 sudo: pam_unix(sudo:auth): authentication "
        "failure; logname=admin uid=1000 euid=0 tty=/dev/pts/0 ruser=admin "
        "rhost=192.0.2.99 user=admin\n"
    )
    ev = res.events[0]
    assert ev.event_type == "authentication_failure"
    assert ev.source_ip == "192.0.2.99"
    assert ev.username == "admin"


def test_iso_timestamp():
    res = _parse(
        "2026-11-29T10:30:00Z srv-02 sshd[1]: Failed password for dev "
        "from 2001:db8::1 port 50000 ssh2\n"
    )
    assert res.events[0].timestamp == datetime(
        2026, 11, 29, 10, 30, tzinfo=timezone.utc
    )
    assert res.events[0].source_ip == "2001:db8::1"


def test_year_rollover_from_future():
    """Dec 31 log seen on Jan 1 should resolve to the previous year."""
    ref = datetime(2026, 1, 1, 0, 5, 0, tzinfo=timezone.utc)
    res = LinuxAuthParser(reference_time=ref).parse(
        b"Dec 31 23:59:00 srv sshd[1]: Failed password for x "
        b"from 192.0.2.15 port 1 ssh2\n"
    )
    assert res.events[0].timestamp.year == 2025


def test_malformed_line_skipped():
    res = _parse("this is not a syslog line\n")
    assert res.parsed_count == 0
    assert res.skipped_count == 1
    assert res.errors


def test_informational_fallback():
    res = _parse(
        "Nov 29 10:30:30 srv-01 systemd[1]: Starting Daily apt download "
        "activities...\n"
    )
    assert res.events[0].event_type == "informational"
    assert res.events[0].service == "systemd"


@pytest.mark.parametrize("empty_ip", ["", "?", "-"])
def test_missing_source_ip_normalised_to_none(empty_ip):
    res = _parse(
        f"Nov 29 10:30:20 srv-01 sudo: pam_unix(sudo:auth): authentication "
        f"failure; logname=a uid=1000 euid=0 tty=tty1 ruser=a rhost={empty_ip} user=a\n"
    )
    assert res.events[0].source_ip is None