from pathlib import Path

from sla_collector.state import CollectorState
from sla_collector.tailer import FileTailer


def _write(path: Path, content: str) -> None:
    path.write_text(content)


def test_reads_new_lines(tmp_path: Path):
    log = tmp_path / "auth.log"
    _write(log, "line1\nline2\n")
    state = CollectorState(tmp_path / "state")
    tailer = FileTailer(str(log), state)

    result = tailer.read_new_lines()
    assert result is not None
    lines, offset, inode = result
    assert [l for l, _ in lines] == ["line1", "line2"]
    tailer.commit(inode, offset)

    # Second read: nothing new
    assert tailer.read_new_lines() is None

    # Append one line
    with log.open("a") as fh:
        fh.write("line3\n")
    result = tailer.read_new_lines()
    assert result is not None
    lines, offset2, inode2 = result
    assert [l for l, _ in lines] == ["line3"]
    tailer.commit(inode2, offset2)


def test_partial_line_not_returned(tmp_path: Path):
    log = tmp_path / "auth.log"
    _write(log, "line1\npartial-no-newline")
    state = CollectorState(tmp_path / "state")
    tailer = FileTailer(str(log), state)

    result = tailer.read_new_lines()
    assert result is not None
    lines, offset, inode = result
    assert [l for l, _ in lines] == ["line1"]
    tailer.commit(inode, offset)

    # Complete the partial line
    with log.open("a") as fh:
        fh.write("\n")
    result = tailer.read_new_lines()
    assert result is not None
    lines, _, _ = result
    assert [l for l, _ in lines] == ["partial-no-newline"]


def test_handles_log_rotation(tmp_path: Path):
    log = tmp_path / "auth.log"
    _write(log, "old-line\n")
    state = CollectorState(tmp_path / "state")
    tailer = FileTailer(str(log), state)
    result = tailer.read_new_lines()
    lines, offset, inode = result
    tailer.commit(inode, offset)

    # Simulate rotation: replace file with a different inode
    rotated = tmp_path / "auth.log.1"
    log.rename(rotated)
    _write(log, "new-line\n")

    result = tailer.read_new_lines()
    assert result is not None
    lines, offset, inode = result
    assert [l for l, _ in lines] == ["new-line"]


def test_missing_file_returns_none(tmp_path: Path):
    state = CollectorState(tmp_path / "state")
    tailer = FileTailer(str(tmp_path / "nonexistent.log"), state)
    assert tailer.read_new_lines() is None