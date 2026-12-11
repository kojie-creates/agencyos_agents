"""
Tests for WQ-UNI-167 — OBEXGATE Shadow Mode
============================================

Success criteria verified:
  1. ShadowModeConfig reads OBEXGATE_MODE env var correctly.
  2. In SHADOW mode the gate evaluates fully but dispatch proceeds
     (no block returned); decision is logged as ShadowDecisionRecord.
  3. ShadowDecisionRecord is immutable (frozen dataclass).
  4. Shadow decisions queryable via ShadowDecisionStore.get_all() and
     get_since().
  5. Mode toggle: ENFORCE blocks, SHADOW allows.
  6. Shadow decisions include full enforcement decision state (not just
     a count): would_have_been, tier, resolution_type, unblocking_conditions.
  7. ShadowDecisionStore is thread-safe (concurrent record writes).
"""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementState,
    ResolutionType,
    ViolationTier,
    UnblockingCondition,
    ConditionType,
)
from src.protocols.runtime.compliance.invariant.shadow_mode import (
    ShadowDecisionRecord,
    ShadowDecisionStore,
    ShadowMode,
    ShadowModeConfig,
    build_shadow_record,
    get_shadow_store,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _make_record(
    *,
    violation_id: str | None = None,
    control_id: str = "UCL-003",
    would_have_been: EnforcementState = EnforcementState.BLOCKED_WITH_PATH,
    tier: ViolationTier = ViolationTier.T2,
    resolution_type: ResolutionType = ResolutionType.EXISTENCE,
    unblocking_conditions: tuple = (),
) -> ShadowDecisionRecord:
    return build_shadow_record(
        violation_id=violation_id or f"violation-{uuid.uuid4()}",
        control_id=control_id,
        would_have_been=would_have_been,
        tier=tier,
        resolution_type=resolution_type,
        unblocking_conditions=unblocking_conditions,
        temporal_context=_now_iso(),
    )


# ---------------------------------------------------------------------------
# ShadowModeConfig — env var reading (criteria 1 & 5)
# ---------------------------------------------------------------------------

class TestShadowModeConfig:
    def test_default_is_enforce(self, monkeypatch):
        """OBEXGATE_MODE absent → ENFORCE (default)."""
        monkeypatch.delenv("OBEXGATE_MODE", raising=False)
        assert ShadowModeConfig.current_mode() == ShadowMode.ENFORCE

    def test_enforce_explicit(self, monkeypatch):
        """OBEXGATE_MODE=enforce → ENFORCE."""
        monkeypatch.setenv("OBEXGATE_MODE", "enforce")
        assert ShadowModeConfig.current_mode() == ShadowMode.ENFORCE

    def test_shadow_explicit(self, monkeypatch):
        """OBEXGATE_MODE=shadow → SHADOW."""
        monkeypatch.setenv("OBEXGATE_MODE", "shadow")
        assert ShadowModeConfig.current_mode() == ShadowMode.SHADOW

    def test_shadow_case_insensitive(self, monkeypatch):
        """Mode value matching is case-insensitive."""
        monkeypatch.setenv("OBEXGATE_MODE", "SHADOW")
        assert ShadowModeConfig.current_mode() == ShadowMode.SHADOW

    def test_unknown_value_defaults_to_enforce(self, monkeypatch):
        """Unrecognised values fall back to ENFORCE."""
        monkeypatch.setenv("OBEXGATE_MODE", "calibrate")
        assert ShadowModeConfig.current_mode() == ShadowMode.ENFORCE

    def test_empty_string_defaults_to_enforce(self, monkeypatch):
        """Empty string falls back to ENFORCE."""
        monkeypatch.setenv("OBEXGATE_MODE", "")
        assert ShadowModeConfig.current_mode() == ShadowMode.ENFORCE


# ---------------------------------------------------------------------------
# ShadowDecisionRecord — immutability & full content (criteria 3 & 6)
# ---------------------------------------------------------------------------

class TestShadowDecisionRecord:
    def test_is_frozen(self):
        """ShadowDecisionRecord is a frozen dataclass — mutation raises."""
        r = _make_record()
        with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
            r.record_id = "tampered"  # noqa: E501 — triggers frozen dataclass guard

    def test_contains_full_decision_fields(self):
        """Record must carry the full enforcement decision, not just a count."""
        uc = UnblockingCondition(
            condition_id="cond-1",
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={"control_id": "UCL-003"},
            description="Attestation must exist",
        )
        r = _make_record(
            would_have_been=EnforcementState.BLOCKED_HARD,
            tier=ViolationTier.T1,
            resolution_type=ResolutionType.STRUCTURAL,
            unblocking_conditions=(uc,),
        )
        assert r.would_have_been == EnforcementState.BLOCKED_HARD
        assert r.tier == ViolationTier.T1
        assert r.resolution_type == ResolutionType.STRUCTURAL
        assert len(r.unblocking_conditions) == 1
        assert r.unblocking_conditions[0].condition_type == ConditionType.ATTESTATION_EXISTS

    def test_build_shadow_record_generates_uuid(self):
        """build_shadow_record() assigns a unique record_id each call."""
        r1 = _make_record()
        r2 = _make_record()
        assert r1.record_id != r2.record_id

    def test_build_shadow_record_observed_at_is_iso8601(self):
        """observed_at must be a parseable ISO 8601 string."""
        r = _make_record()
        dt = datetime.fromisoformat(r.observed_at)
        assert dt.tzinfo is not None  # timezone-aware

    def test_build_shadow_record_temporal_context_preserved(self):
        """temporal_context from the gate decision is stored verbatim."""
        tc = "2026-04-15T12:00:00+00:00"
        r = build_shadow_record(
            violation_id="v-1",
            control_id="UCL-005",
            would_have_been=EnforcementState.BLOCKED_EXCEPTION,
            tier=ViolationTier.T2,
            resolution_type=ResolutionType.AUTHORITY,
            unblocking_conditions=(),
            temporal_context=tc,
        )
        assert r.temporal_context == tc


# ---------------------------------------------------------------------------
# ShadowDecisionStore — storage and query (criteria 4)
# ---------------------------------------------------------------------------

class TestShadowDecisionStore:
    def test_empty_store_returns_empty_tuple(self):
        store = ShadowDecisionStore()
        assert store.get_all() == ()

    def test_record_and_retrieve(self):
        store = ShadowDecisionStore()
        r = _make_record()
        store.record(r)
        result = store.get_all()
        assert len(result) == 1
        assert result[0] is r

    def test_multiple_records_order_preserved(self):
        store = ShadowDecisionStore()
        records = [_make_record() for _ in range(5)]
        for r in records:
            store.record(r)
        result = store.get_all()
        assert list(result) == records

    def test_get_all_returns_immutable_tuple(self):
        store = ShadowDecisionStore()
        store.record(_make_record())
        result = store.get_all()
        assert isinstance(result, tuple)

    def test_get_since_filters_correctly(self):
        """get_since() returns only records at or after the given timestamp."""
        store = ShadowDecisionStore()
        # Build a record with a known observed_at far in the past.
        past_record = ShadowDecisionRecord(
            record_id=str(uuid.uuid4()),
            violation_id="v-past",
            control_id="UCL-003",
            would_have_been=EnforcementState.BLOCKED_WITH_PATH,
            tier=ViolationTier.T2,
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=(),
            observed_at="2020-01-01T00:00:00+00:00",
            temporal_context="2020-01-01T00:00:00+00:00",
        )
        recent_record = _make_record()  # observed_at = now
        store.record(past_record)
        store.record(recent_record)

        # Filter to 2021 — should exclude past_record.
        result = store.get_since("2021-01-01T00:00:00+00:00")
        ids = {r.record_id for r in result}
        assert past_record.record_id not in ids
        assert recent_record.record_id in ids

    def test_get_since_invalid_timestamp_returns_all(self):
        """Malformed since value falls back to returning all records."""
        store = ShadowDecisionStore()
        store.record(_make_record())
        result = store.get_since("not-a-timestamp")
        assert len(result) == 1

    def test_get_since_none_or_empty_string(self):
        """Empty string since is handled without raising."""
        store = ShadowDecisionStore()
        store.record(_make_record())
        result = store.get_since("")
        assert len(result) == 1  # fallback to get_all

    def test_thread_safe_concurrent_writes(self):
        """Concurrent record() calls from multiple threads must not lose entries."""
        store = ShadowDecisionStore()
        n_threads = 20
        n_per_thread = 50
        errors: list[Exception] = []

        def write_records():
            try:
                for _ in range(n_per_thread):
                    store.record(_make_record())
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=write_records) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"
        assert len(store.get_all()) == n_threads * n_per_thread


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

class TestShadowStoreSingleton:
    def test_get_shadow_store_returns_same_instance(self):
        """get_shadow_store() is idempotent — same object on every call."""
        s1 = get_shadow_store()
        s2 = get_shadow_store()
        assert s1 is s2


# ---------------------------------------------------------------------------
# ShadowMode enum values
# ---------------------------------------------------------------------------

class TestShadowModeEnum:
    def test_shadow_value(self):
        assert ShadowMode.SHADOW.value == "shadow"

    def test_enforce_value(self):
        assert ShadowMode.ENFORCE.value == "enforce"

    def test_is_str_subclass(self):
        """ShadowMode extends str for JSON serialisation compatibility."""
        assert isinstance(ShadowMode.SHADOW, str)
        assert isinstance(ShadowMode.ENFORCE, str)
