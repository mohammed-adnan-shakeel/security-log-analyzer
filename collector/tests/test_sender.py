"""Sender tests use a monkeypatched httpx.AsyncClient to avoid real HTTP."""
import pytest

from sla_collector.config import Config, LogSourceConfig
from sla_collector.sender import Sender
from sla_collector.state import PendingBatch


def _config() -> Config:
    return Config(
        api_url="http://test",
        collector_key="sla_test",
        log_sources=[LogSourceConfig(path="/tmp/x")],
        http_timeout_seconds=1,
    )


class _FakeResponse:
    def __init__(self, status: int, body: dict | None = None):
        self.status_code = status
        self._body = body or {}
        self.content = b"{}" if body is not None else b""

    def json(self):
        return self._body

    @property
    def text(self):
        return str(self._body)


def _fake_client(monkeypatch, response: _FakeResponse):
    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            return response

    import sla_collector.sender as sender_module

    monkeypatch.setattr(sender_module.httpx, "AsyncClient", _FakeAsyncClient)


@pytest.mark.asyncio
async def test_success_deletes_batch(monkeypatch):
    _fake_client(monkeypatch, _FakeResponse(202, {"batch": {"accepted_count": 2}}))
    sender = Sender(_config())
    batch = PendingBatch(batch_uid="b1", events=[("line", "/log")])
    assert await sender.send_batch(batch) is True


@pytest.mark.asyncio
async def test_400_deletes_batch_permanently(monkeypatch):
    _fake_client(monkeypatch, _FakeResponse(400, {"detail": "malformed"}))
    sender = Sender(_config())
    batch = PendingBatch(batch_uid="b1", events=[("garbage", "/log")])
    assert await sender.send_batch(batch) is True


@pytest.mark.asyncio
async def test_401_preserves_batch(monkeypatch):
    _fake_client(monkeypatch, _FakeResponse(401))
    sender = Sender(_config())
    batch = PendingBatch(batch_uid="b1", events=[("line", "/log")])
    assert await sender.send_batch(batch) is False


@pytest.mark.asyncio
async def test_500_retries(monkeypatch):
    _fake_client(monkeypatch, _FakeResponse(503))
    sender = Sender(_config())
    batch = PendingBatch(batch_uid="b1", events=[("line", "/log")])
    assert await sender.send_batch(batch) is False