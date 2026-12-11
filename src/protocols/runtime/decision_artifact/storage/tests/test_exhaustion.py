"""StorageExhaustionMonitor tests (WQ-UNI-3296)."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.decision_artifact.storage.exhaustion import (
    BLOCK_ALL_THRESHOLD,
    BLOCK_LOW_RISK_THRESHOLD,
    ExhaustionState,
    StorageExhaustedError,
    StorageExhaustionMonitor,
    WARN_THRESHOLD,
    _default_used_probe,
)


def _monitor(tmp_path, used_bytes: int, capacity: int = 1000):
    return StorageExhaustionMonitor(
        tmp_path,
        capacity_bytes=capacity,
        used_probe=lambda _: used_bytes,
    )


def test_ok_below_warn(tmp_path):
    m = _monitor(tmp_path, used_bytes=100)
    r = m.reading()
    assert r.state is ExhaustionState.ok
    assert r.used_fraction == 0.1


def test_warn_at_threshold(tmp_path):
    m = _monitor(tmp_path, used_bytes=int(1000 * WARN_THRESHOLD))
    assert m.reading().state is ExhaustionState.warn


def test_block_low_risk_at_threshold(tmp_path):
    m = _monitor(tmp_path, used_bytes=int(1000 * BLOCK_LOW_RISK_THRESHOLD))
    assert m.reading().state is ExhaustionState.block_low_risk


def test_block_all_at_threshold(tmp_path):
    m = _monitor(tmp_path, used_bytes=int(1000 * BLOCK_ALL_THRESHOLD))
    assert m.reading().state is ExhaustionState.block_all


def test_enforce_raises_on_block(tmp_path):
    m = _monitor(tmp_path, used_bytes=999)
    with pytest.raises(StorageExhaustedError, match="blocked"):
        m.enforce_write_allowed()


def test_enforce_allows_at_warn(tmp_path):
    m = _monitor(tmp_path, used_bytes=int(1000 * WARN_THRESHOLD))
    reading = m.enforce_write_allowed()
    assert reading.state is ExhaustionState.warn


def test_negative_used_clamped_to_zero(tmp_path):
    m = _monitor(tmp_path, used_bytes=-100)
    assert m.reading().used_bytes == 0
    assert m.reading().state is ExhaustionState.ok


def test_zero_capacity_rejected(tmp_path):
    with pytest.raises(ValueError, match="capacity"):
        StorageExhaustionMonitor(tmp_path, capacity_bytes=0)


def test_default_probe_handles_missing_path(tmp_path):
    missing = tmp_path / "does-not-exist"
    assert _default_used_probe(missing) == 0


def test_default_probe_sums_files(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"hello")
    (tmp_path / "b.txt").write_bytes(b"world!")
    assert _default_used_probe(tmp_path) == 11


def test_default_probe_on_file_returns_size(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"x" * 42)
    assert _default_used_probe(f) == 42


def test_default_probe_recurses_subdirs(tmp_path):
    sub = tmp_path / "nested"
    sub.mkdir()
    (sub / "f.bin").write_bytes(b"x" * 10)
    (tmp_path / "top.bin").write_bytes(b"y" * 5)
    assert _default_used_probe(tmp_path) == 15
