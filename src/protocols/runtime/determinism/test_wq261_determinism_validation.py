"""
Unit tests for WQ-261: determinism validation subpackage.

Covers ExecutionHasher, ConsistencyComparator, and DeterminismEventWriter
for both happy path and violation paths.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.determinism import (
    ConsistencyComparator,
    DeterminismEventWriter,
    ExecutionHasher,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# ExecutionHasher tests
# ---------------------------------------------------------------------------


class TestExecutionHasher:
    def setup_method(self):
        self.hasher = ExecutionHasher()

    def _expected_hash(self, data) -> str:
        canonical = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def test_hash_returns_lowercase_hex(self):
        result = self.hasher.hash({"key": "value"})
        assert result == result.lower()
        assert len(result) == 64
        assert all(c in "0123456789abcdef" for c in result)

    def test_hash_dict_canonical_sort(self):
        data_a = {"b": 2, "a": 1}
        data_b = {"a": 1, "b": 2}
        assert self.hasher.hash(data_a) == self.hasher.hash(data_b)

    def test_hash_is_sha256(self):
        data = {"step": "run1", "value": 42}
        assert self.hasher.hash(data) == self._expected_hash(data)

    def test_hash_string(self):
        assert self.hasher.hash("hello") == self._expected_hash("hello")

    def test_hash_list(self):
        assert self.hasher.hash([1, 2, 3]) == self._expected_hash([1, 2, 3])

    def test_hash_empty_dict(self):
        assert self.hasher.hash({}) == self._expected_hash({})

    def test_hash_different_inputs_differ(self):
        assert self.hasher.hash({"a": 1}) != self.hasher.hash({"a": 2})

    def test_hash_nested_dict_sorted(self):
        data_a = {"outer": {"z": 3, "a": 1}}
        data_b = {"outer": {"a": 1, "z": 3}}
        assert self.hasher.hash(data_a) == self.hasher.hash(data_b)

    def test_stateless_no_instance_fields(self):
        # ExecutionHasher must have no meaningful instance state
        h1 = ExecutionHasher()
        h2 = ExecutionHasher()
        assert h1.hash({"x": 1}) == h2.hash({"x": 1})


# ---------------------------------------------------------------------------
# ConsistencyComparator tests
# ---------------------------------------------------------------------------


class TestConsistencyComparator:
    def setup_method(self):
        self.comparator = ConsistencyComparator()

    def test_consistent_single_run(self):
        runs = [("run1", "ihash", "ohash")]
        result = self.comparator.compare("step1", runs)
        assert result.is_consistent is True
        assert result.observed_output_hashes == ["ohash"]

    def test_consistent_multiple_runs_same_output(self):
        runs = [
            ("run1", "ihash", "ohash_a"),
            ("run2", "ihash", "ohash_a"),
            ("run3", "ihash", "ohash_a"),
        ]
        result = self.comparator.compare("step1", runs)
        assert result.is_consistent is True
        assert result.observed_output_hashes == ["ohash_a"]

    def test_violation_divergent_outputs(self):
        runs = [
            ("run1", "ihash", "ohash_a"),
            ("run2", "ihash", "ohash_b"),
        ]
        result = self.comparator.compare("step1", runs)
        assert result.is_consistent is False
        assert "ohash_a" in result.observed_output_hashes
        assert "ohash_b" in result.observed_output_hashes
        assert len(result.observed_output_hashes) == 2

    def test_empty_runs(self):
        result = self.comparator.compare("step1", [])
        assert result.is_consistent is True
        assert result.observed_output_hashes == []

    def test_three_way_divergence(self):
        runs = [
            ("run1", "ih", "out1"),
            ("run2", "ih", "out2"),
            ("run3", "ih", "out3"),
        ]
        result = self.comparator.compare("step1", runs)
        assert result.is_consistent is False
        assert len(result.observed_output_hashes) == 3

    def test_stateless_no_instance_fields(self):
        c1 = ConsistencyComparator()
        c2 = ConsistencyComparator()
        runs = [("r1", "ih", "oh")]
        assert c1.compare("s", runs).is_consistent == c2.compare("s", runs).is_consistent


# ---------------------------------------------------------------------------
# DeterminismEventWriter tests
# ---------------------------------------------------------------------------


class TestDeterminismEventWriter:
    def _make_log(self, tmp_path: Path) -> ImmutableEventLog:
        return ImmutableEventLog(tmp_path / "events.jsonl")

    def test_write_check_passed_happy_path(self, tmp_path):
        log = self._make_log(tmp_path)
        writer = DeterminismEventWriter(log)
        writer.write_check_passed(
            step_id="step_a",
            input_hash="ihash123",
            run_id="run_001",
            output_hash="ohash456",
        )
        events = log.get_events(trace_id="determinism")
        assert len(events) == 1
        ev = events[0]
        assert ev.event_type == "determinism_check_passed"
        assert ev.payload["step_id"] == "step_a"
        assert ev.payload["input_hash"] == "ihash123"
        assert ev.payload["run_id"] == "run_001"
        assert ev.payload["output_hash"] == "ohash456"
        assert "checked_at" in ev.payload

    def test_write_violation_happy_path(self, tmp_path):
        log = self._make_log(tmp_path)
        writer = DeterminismEventWriter(log)
        writer.write_violation(
            step_id="step_b",
            input_hash="ihash999",
            run_ids=["run_x", "run_y"],
            observed_output_hashes=["out1", "out2"],
        )
        events = log.get_events(trace_id="determinism")
        assert len(events) == 1
        ev = events[0]
        assert ev.event_type == "determinism_violation"
        assert ev.payload["step_id"] == "step_b"
        assert ev.payload["input_hash"] == "ihash999"
        assert ev.payload["run_ids"] == ["run_x", "run_y"]
        assert ev.payload["observed_output_hashes"] == ["out1", "out2"]
        assert "detected_at" in ev.payload

    def test_write_check_passed_suppresses_exception(self):
        mock_log = MagicMock()
        mock_log.append_event.side_effect = RuntimeError("log unavailable")
        writer = DeterminismEventWriter(mock_log)
        # Must not raise
        writer.write_check_passed(
            step_id="s",
            input_hash="ih",
            run_id="r",
            output_hash="oh",
        )

    def test_write_violation_suppresses_exception(self):
        mock_log = MagicMock()
        mock_log.append_event.side_effect = RuntimeError("log unavailable")
        writer = DeterminismEventWriter(mock_log)
        # Must not raise
        writer.write_violation(
            step_id="s",
            input_hash="ih",
            run_ids=["r1"],
            observed_output_hashes=["o1", "o2"],
        )

    def test_constructor_injection_never_constructs_log(self):
        # Writer must not construct ImmutableEventLog itself — verify it uses the injected one
        mock_log = MagicMock()
        writer = DeterminismEventWriter(mock_log)
        writer.write_check_passed(
            step_id="s", input_hash="ih", run_id="r", output_hash="oh"
        )
        assert mock_log.append_event.called

    def test_multiple_events_written(self, tmp_path):
        log = self._make_log(tmp_path)
        writer = DeterminismEventWriter(log)
        writer.write_check_passed(
            step_id="step1", input_hash="ih1", run_id="r1", output_hash="oh1"
        )
        writer.write_violation(
            step_id="step2",
            input_hash="ih2",
            run_ids=["r2", "r3"],
            observed_output_hashes=["ohA", "ohB"],
        )
        events = log.get_events(trace_id="determinism")
        assert len(events) == 2
        types = {ev.event_type for ev in events}
        assert types == {"determinism_check_passed", "determinism_violation"}
