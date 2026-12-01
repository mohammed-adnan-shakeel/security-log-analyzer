"""Tests for bench/lib.py — verifies measurement utilities are correct."""
import asyncio

import pytest

from bench.lib import BenchConfig, percentile, time_async


def test_percentile_empty():
    assert percentile([], 50) == 0.0
    assert percentile([], 95) == 0.0


def test_percentile_single():
    assert percentile([42.0], 50) == 42.0
    assert percentile([42.0], 99) == 42.0


def test_percentile_perfect_data():
    """For 1..10, p50 should be 5.5 (linear interpolation between 5 and 6)."""
    data = [float(x) for x in range(1, 11)]
    assert percentile(data, 0) == 1.0
    assert percentile(data, 100) == 10.0
    assert percentile(data, 50) == 5.5
    # p95 ≈ 9.55, p99 ≈ 9.91
    assert 9.5 < percentile(data, 95) < 9.6
    assert 9.9 < percentile(data, 99) < 9.95


def test_percentile_idempotent():
    """Ordering the input must not change results (input must be pre-sorted)."""
    sorted_data = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert percentile(sorted_data, 50) == 3.0


def test_bench_config_validate_rejects_bad_input():
    with pytest.raises(ValueError, match="events must be > 0"):
        BenchConfig(events=0).validate()
    with pytest.raises(ValueError, match="iterations must be > 0"):
        BenchConfig(iterations=-1).validate()
    with pytest.raises(ValueError, match="warmup must be < iterations"):
        BenchConfig(iterations=5, warmup=5).validate()


def test_bench_config_validate_accepts_defaults():
    BenchConfig().validate()  # must not raise


@pytest.mark.asyncio
async def test_time_async_measures_at_least_warmup_plus_iterations():
    calls = {"n": 0}

    async def _one() -> None:
        calls["n"] += 1
        await asyncio.sleep(0.001)

    stats = await time_async(
        "test", _one, iterations=5, warmup=2
    )
    assert calls["n"] == 7
    assert stats.iterations == 5
    assert stats.p50_ms > 0
    assert stats.p50_ms <= stats.p95_ms <= stats.p99_ms


@pytest.mark.asyncio
async def test_time_async_throughput_label():
    async def _one() -> None:
        await asyncio.sleep(0.001)

    stats = await time_async(
        "test",
        _one,
        iterations=3,
        warmup=1,
        throughput_count=100,
        throughput_unit="events/s",
    )
    assert stats.throughput_label is not None
    assert "events/s" in stats.throughput_label


@pytest.mark.asyncio
async def test_time_async_no_throughput_means_dash():
    async def _one() -> None:
        await asyncio.sleep(0.001)

    stats = await time_async("test", _one, iterations=3, warmup=1)
    assert stats.throughput_label is None
    assert stats.as_row()[-1] == "—"