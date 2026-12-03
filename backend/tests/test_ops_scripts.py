"""Sanity checks for operational scripts.

These are cheap tests that catch typos and guard the destructive-command
confirmation logic. Full backup/restore execution requires a live PostgreSQL
and is verified manually per docs/OPERATIONS.md.
"""
import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).parent.parent / "scripts"


def test_scripts_dir_exists():
    assert SCRIPTS_DIR.is_dir()


@pytest.mark.parametrize("script", ["backup.sh", "restore.sh"])
def test_shell_scripts_are_syntactically_valid(script: str):
    path = SCRIPTS_DIR / script
    assert path.exists(), f"{script} missing"
    result = subprocess.run(
        ["bash", "-n", str(path)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"{script} syntax error:\n{result.stderr}"


@pytest.mark.parametrize(
    "script", ["verify_health.py", "fault_inject.py"]
)
def test_python_scripts_compile(script: str):
    path = SCRIPTS_DIR / script
    assert path.exists(), f"{script} missing"
    result = subprocess.run(
        ["python", "-m", "py_compile", str(path)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"{script} compile error:\n{result.stderr}"


def test_restore_refuses_in_place_without_yes(tmp_path, monkeypatch):
    """In-place restore without --yes must stop before DB operations."""
    backup = tmp_path / "valid.dump"
    backup.write_bytes(b"dummy backup")

    # Stub pg_restore so archive validation succeeds without a database.
    pg_restore = tmp_path / "pg_restore"
    pg_restore.write_bytes(b"#!/usr/bin/env bash\nexit 0\n")
    pg_restore.chmod(0o755)

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@h:5432/d")
    monkeypatch.setenv(
        "PATH",
        str(tmp_path) + os.pathsep + os.environ["PATH"],
    )

    result = subprocess.run(
        [
            "bash",
            str(SCRIPTS_DIR / "restore.sh"),
            "--backup",
            str(backup),
            "--force-in-place",
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "--force-in-place requires --yes" in result.stderr


def test_backup_rejects_invalid_tier():
    result = subprocess.run(
        ["bash", str(SCRIPTS_DIR / "backup.sh"), "--tier", "hourly"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "--tier must be daily|weekly|monthly" in result.stderr


def test_backup_rejects_invalid_retain():
    result = subprocess.run(
        ["bash", str(SCRIPTS_DIR / "backup.sh"), "--retain", "0"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1


def test_verify_health_help_returns_zero():
    result = subprocess.run(
        ["python", str(SCRIPTS_DIR / "verify_health.py"), "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "--api-url" in result.stdout


def test_fault_inject_help_returns_zero():
    result = subprocess.run(
        ["python", str(SCRIPTS_DIR / "fault_inject.py"), "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "--stop-command" in result.stdout

def test_fault_inject_attempts_recovery_when_stop_fails(monkeypatch):
    """A failed stop command must still trigger the recovery command."""
    script = SCRIPTS_DIR / "fault_inject.py"
    spec = importlib.util.spec_from_file_location("fault_inject", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    calls = []
    monkeypatch.setattr(module, "_wait_for", lambda *args, **kwargs: True)

    def fake_run(command, label):
        calls.append((command, label))
        return label == "recovery"

    monkeypatch.setattr(module, "_run", fake_run)

    result = module.main([
        "--api-url", "http://localhost:8000",
        "--stop-command", "stop-service",
        "--start-command", "start-service",
    ])

    assert result == 4
    assert calls == [
        ("stop-service", "inject"),
        ("start-service", "recovery"),
    ]



@pytest.mark.parametrize("argument", ["--tier", "--retain", "--post-hook"])
def test_backup_rejects_missing_argument_value(argument: str):
    result = subprocess.run(
        ["bash", str(SCRIPTS_DIR / "backup.sh"), argument],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert f"{argument} requires a value" in result.stderr


@pytest.mark.parametrize("argument", ["--backup", "--target-db"])
def test_restore_rejects_missing_argument_value(argument: str):
    result = subprocess.run(
        ["bash", str(SCRIPTS_DIR / "restore.sh"), argument],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert f"{argument} requires a value" in result.stderr


@pytest.mark.parametrize(
    "target_db",
    ["bad-name", "db;DROP DATABASE postgres", "a" * 64, "1invalid"],
)
def test_restore_rejects_invalid_target_database_name(
    target_db: str, tmp_path, monkeypatch
):
    backup = tmp_path / "valid.dump"
    backup.write_bytes(b"dummy backup")

    pg_restore = tmp_path / "pg_restore"
    pg_restore.write_bytes(b"#!/usr/bin/env bash\nexit 0\n")
    pg_restore.chmod(0o755)

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@h:5432/d")
    monkeypatch.setenv(
        "PATH",
        str(tmp_path) + os.pathsep + os.environ["PATH"],
    )

    result = subprocess.run(
        [
            "bash", str(SCRIPTS_DIR / "restore.sh"),
            "--backup", str(backup),
            "--target-db", target_db,
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "invalid target database name" in result.stderr


def test_restore_stops_when_database_existence_check_fails(
    tmp_path, monkeypatch
):
    backup = tmp_path / "valid.dump"
    backup.write_bytes(b"dummy backup")

    pg_restore = tmp_path / "pg_restore"
    pg_restore.write_text("#!/usr/bin/env bash\nexit 0\n")
    pg_restore.chmod(0o755)

    psql = tmp_path / "psql"
    psql.write_text("#!/usr/bin/env bash\nexit 1\n")
    psql.chmod(0o755)

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@h:5432/d")
    monkeypatch.setenv(
        "PATH", str(tmp_path) + os.pathsep + os.environ["PATH"]
    )

    result = subprocess.run(
        [
            "bash", str(SCRIPTS_DIR / "restore.sh"),
            "--backup", str(backup),
            "--target-db", "safe_restore_test",
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "unable to check target database existence" in result.stderr
    assert "running pg_restore" not in result.stdout
