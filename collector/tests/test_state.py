from pathlib import Path

from sla_collector.state import CollectorState


def test_queue_and_dequeue(tmp_path: Path):
    state = CollectorState(tmp_path / "state")
    lines = [("line-a", "/log"), ("line-b", "/log")]
    assert state.enqueue(lines, max_size=1000) == 2

    batch = state.next_batch()
    assert batch is not None
    assert [(l, h) for l, h in batch.events] == lines

    state.delete_batch(batch.batch_uid)
    assert state.next_batch() is None


def test_enqueue_backpressure(tmp_path: Path):
    state = CollectorState(tmp_path / "state")
    state.enqueue([("x", "/log")] * 5, max_size=10)
    # Adding 10 more would exceed max_size=10 → refuse all
    assert state.enqueue([("y", "/log")] * 10, max_size=10) == 0
    # Adding 5 more is exactly at max_size
    assert state.enqueue([("z", "/log")] * 5, max_size=10) == 5


def test_fifo_order(tmp_path: Path):
    state = CollectorState(tmp_path / "state")
    state.enqueue([("first", "/log")], max_size=1000)
    state.enqueue([("second", "/log")], max_size=1000)
    b1 = state.next_batch()
    state.delete_batch(b1.batch_uid)
    b2 = state.next_batch()
    assert b2.events[0][0] == "second"


def test_checkpoint_persists(tmp_path: Path):
    state1 = CollectorState(tmp_path / "state")
    state1.save_checkpoint("/var/log/auth.log", inode=12345, offset=999)
    state1.close()

    state2 = CollectorState(tmp_path / "state")
    cp = state2.get_checkpoint("/var/log/auth.log")
    assert cp is not None
    assert cp.inode == 12345
    assert cp.offset == 999