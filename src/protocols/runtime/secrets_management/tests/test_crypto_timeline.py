"""
runtime/secrets/tests/test_crypto_timeline.py -- WQ-UNI-018

Unit tests for the Cryptographic Timeline & Deprecation Engine.

Coverage:
- CryptoAlgorithmRecord construction and validation
- AlgorithmPhase.phase_at() for all three phases
- AlgorithmRegistry register/get/all_records
- DeprecationEngine.enforce() for all key states and algorithm phases
- DeprecationEngine.timeline_report() determinism and temporal context
- Failure states: unregistered algorithm, naive datetime
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.secrets_management.key_lifecycle import KeyLifecycleManager
from src.protocols.runtime.secrets_management.key_schema import KeyState, SecretKey
from src.protocols.runtime.secrets_management.crypto_timeline import (
    AlgorithmPhase,
    AlgorithmRegistry,
    CryptoAlgorithmRecord,
    DeprecationEngine,
    DeprecationEnforcementError,
    EnforcementResult,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)


def make_record(
    algorithm_id: str = "TEST-ALGO",
    activation: datetime = datetime(2000, 1, 1, tzinfo=timezone.utc),
    sunset: datetime = datetime(2030, 1, 1, tzinfo=timezone.utc),
    hard: datetime = datetime(2031, 1, 1, tzinfo=timezone.utc),
) -> CryptoAlgorithmRecord:
    return CryptoAlgorithmRecord(
        algorithm_id=algorithm_id,
        display_name=algorithm_id,
        activation_date=activation,
        sunset_date=sunset,
        hard_deadline=hard,
    )


def make_active_key(
    key_id: str = "key-001",
    key_type: str = "TEST-ALGO",
    created_at: datetime = EPOCH,
) -> SecretKey:
    return SecretKey(
        key_id=key_id,
        key_type=key_type,
        state=KeyState.ACTIVE,
        created_at=created_at,
    )


def make_lifecycle_with_key(key: SecretKey) -> KeyLifecycleManager:
    mgr = KeyLifecycleManager()
    mgr._keys[key.key_id] = key
    return mgr


# ---------------------------------------------------------------------------
# CryptoAlgorithmRecord
# ---------------------------------------------------------------------------

class TestCryptoAlgorithmRecord:
    def test_valid_record_created(self):
        r = make_record()
        assert r.algorithm_id == "TEST-ALGO"

    def test_sunset_before_activation_raises(self):
        with pytest.raises(ValueError, match="sunset_date must be after activation_date"):
            CryptoAlgorithmRecord(
                algorithm_id="BAD",
                display_name="BAD",
                activation_date=datetime(2030, 1, 1, tzinfo=timezone.utc),
                sunset_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
                hard_deadline=datetime(2031, 1, 1, tzinfo=timezone.utc),
            )

    def test_hard_before_sunset_raises(self):
        with pytest.raises(ValueError, match="hard_deadline must be after sunset_date"):
            CryptoAlgorithmRecord(
                algorithm_id="BAD",
                display_name="BAD",
                activation_date=datetime(2000, 1, 1, tzinfo=timezone.utc),
                sunset_date=datetime(2030, 1, 1, tzinfo=timezone.utc),
                hard_deadline=datetime(2025, 1, 1, tzinfo=timezone.utc),
            )

    def test_phase_at_active(self):
        r = make_record()
        now = datetime(2025, 6, 1, tzinfo=timezone.utc)
        assert r.phase_at(now) == AlgorithmPhase.ACTIVE

    def test_phase_at_deprecated(self):
        r = make_record()
        now = datetime(2030, 6, 1, tzinfo=timezone.utc)
        assert r.phase_at(now) == AlgorithmPhase.DEPRECATED

    def test_phase_at_forbidden(self):
        r = make_record()
        now = datetime(2031, 6, 1, tzinfo=timezone.utc)
        assert r.phase_at(now) == AlgorithmPhase.FORBIDDEN

    def test_phase_at_exact_sunset_boundary(self):
        r = make_record()
        assert r.phase_at(r.sunset_date) == AlgorithmPhase.DEPRECATED

    def test_phase_at_exact_hard_deadline_boundary(self):
        r = make_record()
        assert r.phase_at(r.hard_deadline) == AlgorithmPhase.FORBIDDEN


# ---------------------------------------------------------------------------
# AlgorithmRegistry
# ---------------------------------------------------------------------------

class TestAlgorithmRegistry:
    def test_register_and_get(self):
        reg = AlgorithmRegistry()
        record = make_record()
        reg.register(record)
        assert reg.get("TEST-ALGO") is record

    def test_get_unregistered_returns_none(self):
        reg = AlgorithmRegistry()
        assert reg.get("UNKNOWN") is None

    def test_duplicate_registration_raises(self):
        reg = AlgorithmRegistry()
        reg.register(make_record())
        with pytest.raises(ValueError, match="already registered"):
            reg.register(make_record())

    def test_all_records_sorted(self):
        reg = AlgorithmRegistry()
        reg.register(make_record("Z-ALGO"))
        reg.register(make_record("A-ALGO"))
        ids = [r.algorithm_id for r in reg.all_records()]
        assert ids == ["A-ALGO", "Z-ALGO"]


# ---------------------------------------------------------------------------
# DeprecationEngine.enforce()
# ---------------------------------------------------------------------------

class TestDeprecationEngineEnforce:
    def _make_engine(self, record: CryptoAlgorithmRecord, key: SecretKey):
        reg = AlgorithmRegistry()
        reg.register(record)
        mgr = make_lifecycle_with_key(key)
        return DeprecationEngine(registry=reg, lifecycle=mgr)

    def test_active_algorithm_no_action(self):
        key = make_active_key()
        engine = self._make_engine(make_record(), key)
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        results = engine.enforce([key], now=now)
        assert len(results) == 1
        r = results[0]
        assert r.succeeded
        assert r.phase == AlgorithmPhase.ACTIVE
        assert r.action_taken == "no_action: algorithm is active"
        assert r.new_key_state == KeyState.ACTIVE

    def test_deprecated_algorithm_flags_key(self):
        key = make_active_key()
        engine = self._make_engine(make_record(), key)
        now = datetime(2030, 6, 1, tzinfo=timezone.utc)
        results = engine.enforce([key], now=now)
        r = results[0]
        assert r.succeeded
        assert r.phase == AlgorithmPhase.DEPRECATED
        assert "flagged" in r.action_taken
        assert r.new_key_state == KeyState.ACTIVE  # not expired yet

    def test_forbidden_algorithm_expires_key(self):
        key = make_active_key()
        engine = self._make_engine(make_record(), key)
        now = datetime(2031, 6, 1, tzinfo=timezone.utc)
        results = engine.enforce([key], now=now)
        r = results[0]
        assert r.succeeded
        assert r.phase == AlgorithmPhase.FORBIDDEN
        assert "expired" in r.action_taken
        assert r.new_key_state == KeyState.EXPIRED

    def test_already_expired_key_skipped(self):
        key = SecretKey(
            key_id="key-expired",
            key_type="TEST-ALGO",
            state=KeyState.EXPIRED,
            created_at=EPOCH,
        )
        reg = AlgorithmRegistry()
        reg.register(make_record())
        mgr = KeyLifecycleManager()
        mgr._keys[key.key_id] = key
        engine = DeprecationEngine(registry=reg, lifecycle=mgr)
        now = datetime(2031, 6, 1, tzinfo=timezone.utc)
        results = engine.enforce([key], now=now)
        r = results[0]
        assert r.succeeded
        assert "terminal" in r.action_taken

    def test_already_revoked_key_skipped(self):
        key = SecretKey(
            key_id="key-revoked",
            key_type="TEST-ALGO",
            state=KeyState.REVOKED,
            created_at=EPOCH,
        )
        reg = AlgorithmRegistry()
        reg.register(make_record())
        mgr = KeyLifecycleManager()
        mgr._keys[key.key_id] = key
        engine = DeprecationEngine(registry=reg, lifecycle=mgr)
        now = datetime(2031, 6, 1, tzinfo=timezone.utc)
        results = engine.enforce([key], now=now)
        r = results[0]
        assert r.succeeded
        assert "terminal" in r.action_taken

    def test_unregistered_algorithm_is_failure_state(self):
        key = make_active_key(key_type="UNKNOWN-ALGO")
        reg = AlgorithmRegistry()
        mgr = make_lifecycle_with_key(key)
        engine = DeprecationEngine(registry=reg, lifecycle=mgr)
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        results = engine.enforce([key], now=now)
        r = results[0]
        assert not r.succeeded
        assert r.failure_reason is not None
        assert "not registered" in r.failure_reason

    def test_naive_datetime_raises(self):
        key = make_active_key()
        engine = self._make_engine(make_record(), key)
        with pytest.raises(DeprecationEnforcementError, match="timezone-aware"):
            engine.enforce([key], now=datetime(2025, 1, 1))  # naive

    def test_enforce_empty_list_returns_empty(self):
        reg = AlgorithmRegistry()
        mgr = KeyLifecycleManager()
        engine = DeprecationEngine(registry=reg, lifecycle=mgr)
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        assert engine.enforce([], now=now) == []

    def test_enforcement_result_temporal_context(self):
        key = make_active_key()
        engine = self._make_engine(make_record(), key)
        now = datetime(2025, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        results = engine.enforce([key], now=now)
        assert results[0].enforced_at == now

    def test_deterministic_output_identical_inputs(self):
        key = make_active_key()
        engine = self._make_engine(make_record(), key)
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        r1 = engine.enforce([key], now=now)
        r2 = engine.enforce([key], now=now)
        assert r1[0].action_taken == r2[0].action_taken
        assert r1[0].phase == r2[0].phase


# ---------------------------------------------------------------------------
# DeprecationEngine.timeline_report()
# ---------------------------------------------------------------------------

class TestDeprecationEngineTimelineReport:
    def test_report_contains_all_algorithms(self):
        reg = AlgorithmRegistry()
        reg.register(make_record("ALGO-A"))
        reg.register(make_record("ALGO-B"))
        engine = DeprecationEngine(registry=reg, lifecycle=KeyLifecycleManager())
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        report = engine.timeline_report(now=now)
        ids = [r["algorithm_id"] for r in report]
        assert "ALGO-A" in ids
        assert "ALGO-B" in ids

    def test_report_sorted_by_algorithm_id(self):
        reg = AlgorithmRegistry()
        reg.register(make_record("Z-ALGO"))
        reg.register(make_record("A-ALGO"))
        engine = DeprecationEngine(registry=reg, lifecycle=KeyLifecycleManager())
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        report = engine.timeline_report(now=now)
        assert report[0]["algorithm_id"] == "A-ALGO"
        assert report[1]["algorithm_id"] == "Z-ALGO"

    def test_report_includes_temporal_context(self):
        reg = AlgorithmRegistry()
        reg.register(make_record())
        engine = DeprecationEngine(registry=reg, lifecycle=KeyLifecycleManager())
        now = datetime(2025, 3, 10, tzinfo=timezone.utc)
        report = engine.timeline_report(now=now)
        assert report[0]["evaluated_at"] == now.isoformat()

    def test_report_correct_phase_active(self):
        reg = AlgorithmRegistry()
        reg.register(make_record())
        engine = DeprecationEngine(registry=reg, lifecycle=KeyLifecycleManager())
        now = datetime(2025, 1, 1, tzinfo=timezone.utc)
        report = engine.timeline_report(now=now)
        assert report[0]["current_phase"] == AlgorithmPhase.ACTIVE.value

    def test_report_correct_phase_deprecated(self):
        reg = AlgorithmRegistry()
        reg.register(make_record())
        engine = DeprecationEngine(registry=reg, lifecycle=KeyLifecycleManager())
        now = datetime(2030, 6, 1, tzinfo=timezone.utc)
        report = engine.timeline_report(now=now)
        assert report[0]["current_phase"] == AlgorithmPhase.DEPRECATED.value

    def test_report_correct_phase_forbidden(self):
        reg = AlgorithmRegistry()
        reg.register(make_record())
        engine = DeprecationEngine(registry=reg, lifecycle=KeyLifecycleManager())
        now = datetime(2031, 6, 1, tzinfo=timezone.utc)
        report = engine.timeline_report(now=now)
        assert report[0]["current_phase"] == AlgorithmPhase.FORBIDDEN.value

    def test_report_naive_datetime_raises(self):
        reg = AlgorithmRegistry()
        engine = DeprecationEngine(registry=reg, lifecycle=KeyLifecycleManager())
        with pytest.raises(DeprecationEnforcementError, match="timezone-aware"):
            engine.timeline_report(now=datetime(2025, 1, 1))
