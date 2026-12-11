"""
Tests for WQ-UNI-278: CryptoWaveOrchestrator
============================================
100% coverage target.
"""

import hashlib
import pytest

from src.protocols.runtime.compliance.invariant.wave_orchestrator import (
    WaveTier,
    WaveGateError,
    WaveDefinition,
    WaveEvidenceBundle,
    CryptoWaveOrchestrator,
    _default_graduation_hook,
    _CBOM_AVAILABLE,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_wave(wave_id: str, tier: WaveTier = WaveTier.HIGH, control_ids=None):
    return WaveDefinition(
        wave_id=wave_id,
        tier=tier,
        control_ids=control_ids or ["UCL-001", "UCL-002"],
    )


ROLLBACK_PLAN = "roll back by reverting migration script v1"
ROLLBACK_EVIDENCE = "all rollback tests passed; verified in staging"


# ---------------------------------------------------------------------------
# WaveTier
# ---------------------------------------------------------------------------

class TestWaveTier:
    def test_values(self):
        assert WaveTier.CRITICAL == "CRITICAL"
        assert WaveTier.HIGH == "HIGH"
        assert WaveTier.MEDIUM == "MEDIUM"


# ---------------------------------------------------------------------------
# WaveDefinition
# ---------------------------------------------------------------------------

class TestWaveDefinition:
    def test_basic(self):
        w = WaveDefinition(wave_id="W1", tier=WaveTier.CRITICAL, control_ids=["UCL-001"])
        assert w.wave_id == "W1"
        assert w.tier == WaveTier.CRITICAL
        assert w.control_ids == ["UCL-001"]
        assert w.cbom_entries == []

    def test_cbom_entries_default(self):
        w = WaveDefinition(wave_id="W1", tier=WaveTier.MEDIUM, control_ids=[])
        assert w.cbom_entries == []


# ---------------------------------------------------------------------------
# WaveEvidenceBundle
# ---------------------------------------------------------------------------

class TestWaveEvidenceBundle:
    def _make_bundle(self, **overrides):
        kwargs = dict(
            wave_id="W1",
            entry_ts="2026-01-01T00:00:00+00:00",
            exit_ts="2026-01-01T01:00:00+00:00",
            rollback_plan_sha256="abc123",
            rollback_test_result="passed",
            control_ids=["UCL-001"],
            graduation_records=[{"control_id": "UCL-001"}],
        )
        kwargs.update(overrides)
        return WaveEvidenceBundle(**kwargs)

    def test_to_dict_keys(self):
        b = self._make_bundle()
        d = b.to_dict()
        assert set(d.keys()) == {
            "wave_id", "entry_ts", "exit_ts",
            "rollback_plan_sha256", "rollback_test_result",
            "control_ids", "graduation_records", "wave_status", "cbom_available",
        }

    def test_to_dict_values(self):
        b = self._make_bundle()
        d = b.to_dict()
        assert d["wave_id"] == "W1"
        assert d["wave_status"] == "committed"
        assert d["cbom_available"] is False

    def test_to_dict_returns_copies(self):
        b = self._make_bundle()
        d = b.to_dict()
        d["control_ids"].append("UCL-EXTRA")
        # original should not be mutated
        assert "UCL-EXTRA" not in b.control_ids

    def test_cbom_available_field(self):
        b = self._make_bundle(cbom_available=True)
        assert b.to_dict()["cbom_available"] is True


# ---------------------------------------------------------------------------
# WaveGateError
# ---------------------------------------------------------------------------

class TestWaveGateError:
    def test_is_exception(self):
        err = WaveGateError("test")
        assert isinstance(err, Exception)
        assert str(err) == "test"


# ---------------------------------------------------------------------------
# _default_graduation_hook
# ---------------------------------------------------------------------------

class TestDefaultGraduationHook:
    def test_returns_dict(self):
        rec = _default_graduation_hook("W1", "UCL-001")
        assert isinstance(rec, dict)
        assert rec["wave_id"] == "W1"
        assert rec["control_id"] == "UCL-001"
        assert "graduated_at" in rec
        assert rec["source"] == "wave_orchestrator_default_hook"


# ---------------------------------------------------------------------------
# CryptoWaveOrchestrator — construction
# ---------------------------------------------------------------------------

class TestOrchestratorConstruction:
    def test_requires_at_least_one_wave(self):
        with pytest.raises(ValueError, match="at least one"):
            CryptoWaveOrchestrator(waves=[])

    def test_single_wave(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        assert o.wave_ids() == ["W1"]

    def test_multiple_waves_order_preserved(self):
        o = CryptoWaveOrchestrator(
            waves=[make_wave("W1"), make_wave("W2"), make_wave("W3")]
        )
        assert o.wave_ids() == ["W1", "W2", "W3"]

    def test_custom_graduation_hook(self):
        hook_called = []

        def my_hook(wave_id, control_id):
            hook_called.append((wave_id, control_id))
            return {"wave_id": wave_id, "control_id": control_id}

        o = CryptoWaveOrchestrator(waves=[make_wave("W1")], graduation_hook=my_hook)
        o.open_wave("W1")
        o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        assert ("W1", "UCL-001") in hook_called


# ---------------------------------------------------------------------------
# open_wave
# ---------------------------------------------------------------------------

class TestOpenWave:
    def test_open_unknown_wave_raises(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        with pytest.raises(WaveGateError, match="Unknown wave_id"):
            o.open_wave("W-UNKNOWN")

    def test_open_first_wave_succeeds(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        assert o.is_open("W1")

    def test_open_wave_idempotent(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        o.open_wave("W1")  # second call must not raise
        assert o.is_open("W1")

    def test_open_second_wave_before_first_committed_raises(self):
        o = CryptoWaveOrchestrator(
            waves=[make_wave("W1"), make_wave("W2")]
        )
        o.open_wave("W1")
        with pytest.raises(WaveGateError, match="predecessor wave"):
            o.open_wave("W2")

    def test_open_second_wave_after_first_committed_succeeds(self):
        o = CryptoWaveOrchestrator(
            waves=[make_wave("W1"), make_wave("W2")]
        )
        o.open_wave("W1")
        o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        o.open_wave("W2")  # should not raise
        assert o.is_open("W2")

    def test_open_already_committed_wave_raises(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        with pytest.raises(WaveGateError, match="already been committed"):
            o.open_wave("W1")

    def test_third_wave_requires_first_two_committed(self):
        o = CryptoWaveOrchestrator(
            waves=[make_wave("W1"), make_wave("W2"), make_wave("W3")]
        )
        o.open_wave("W1")
        o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        # W2 not yet committed
        with pytest.raises(WaveGateError, match="predecessor wave"):
            o.open_wave("W3")


# ---------------------------------------------------------------------------
# commit_wave
# ---------------------------------------------------------------------------

class TestCommitWave:
    def test_commit_not_open_wave_raises(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        with pytest.raises(WaveGateError, match="not open"):
            o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)

    def test_commit_unknown_wave_raises(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        with pytest.raises(WaveGateError, match="Unknown wave_id"):
            o.commit_wave("W-UNKNOWN", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)

    def test_commit_without_rollback_plan_raises(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        with pytest.raises(WaveGateError, match="rollback_plan"):
            o.commit_wave("W1", "", ROLLBACK_EVIDENCE)

    def test_commit_whitespace_rollback_plan_raises(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        with pytest.raises(WaveGateError, match="rollback_plan"):
            o.commit_wave("W1", "   ", ROLLBACK_EVIDENCE)

    def test_commit_without_rollback_evidence_raises(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        with pytest.raises(WaveGateError, match="rollback_test_evidence"):
            o.commit_wave("W1", ROLLBACK_PLAN, "")

    def test_commit_whitespace_evidence_raises(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        with pytest.raises(WaveGateError, match="rollback_test_evidence"):
            o.commit_wave("W1", ROLLBACK_PLAN, "   ")

    def test_commit_returns_bundle(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        bundle = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        assert isinstance(bundle, WaveEvidenceBundle)
        assert bundle.wave_id == "W1"
        assert bundle.wave_status == "committed"

    def test_bundle_rollback_sha256_correct(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        bundle = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        expected = hashlib.sha256(ROLLBACK_PLAN.encode()).hexdigest()
        assert bundle.rollback_plan_sha256 == expected

    def test_bundle_control_ids_snapshot(self):
        wave = make_wave("W1", control_ids=["UCL-010", "UCL-011"])
        o = CryptoWaveOrchestrator(waves=[wave])
        o.open_wave("W1")
        bundle = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        assert bundle.control_ids == ["UCL-010", "UCL-011"]

    def test_bundle_graduation_records_per_control(self):
        wave = make_wave("W1", control_ids=["UCL-001", "UCL-002"])
        o = CryptoWaveOrchestrator(waves=[wave])
        o.open_wave("W1")
        bundle = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        assert len(bundle.graduation_records) == 2

    def test_bundle_serialisable(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        bundle = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        d = bundle.to_dict()
        import json
        # Must not raise
        json.dumps(d)

    def test_commit_marks_wave_as_not_open(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        assert not o.is_open("W1")

    def test_commit_marks_wave_as_committed(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        assert o.is_committed("W1")

    def test_get_bundle_after_commit(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        committed = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        retrieved = o.get_bundle("W1")
        assert retrieved is committed

    def test_get_bundle_before_commit_returns_none(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        assert o.get_bundle("W1") is None


# ---------------------------------------------------------------------------
# Graduation hook error resilience
# ---------------------------------------------------------------------------

class TestGraduationHookResilience:
    def test_failing_hook_does_not_block_commit(self):
        def bad_hook(wave_id, control_id):
            raise RuntimeError("hook exploded")

        o = CryptoWaveOrchestrator(
            waves=[make_wave("W1", control_ids=["UCL-001"])],
            graduation_hook=bad_hook,
        )
        o.open_wave("W1")
        bundle = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        # commit must succeed; error recorded in graduation_records
        assert bundle.wave_status == "committed"
        assert len(bundle.graduation_records) == 1
        assert "error" in bundle.graduation_records[0]


# ---------------------------------------------------------------------------
# is_open / is_committed on unknown wave_id
# ---------------------------------------------------------------------------

class TestStateQueries:
    def test_is_open_unknown_returns_false(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        assert not o.is_open("W-UNKNOWN")

    def test_is_committed_unknown_returns_false(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        assert not o.is_committed("W-UNKNOWN")


# ---------------------------------------------------------------------------
# CBOM availability flag
# ---------------------------------------------------------------------------

class TestCBOMFlag:
    def test_cbom_available_flag_in_bundle(self):
        o = CryptoWaveOrchestrator(waves=[make_wave("W1")])
        o.open_wave("W1")
        bundle = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)
        # Flag reflects _CBOM_AVAILABLE constant — either True or False is valid
        assert isinstance(bundle.cbom_available, bool)
        assert bundle.cbom_available is _CBOM_AVAILABLE


# ---------------------------------------------------------------------------
# Full two-wave sequence
# ---------------------------------------------------------------------------

class TestFullTwoWaveSequence:
    def test_complete_two_wave_migration(self):
        wave1 = make_wave("W1", tier=WaveTier.CRITICAL, control_ids=["UCL-001"])
        wave2 = make_wave("W2", tier=WaveTier.HIGH, control_ids=["UCL-002"])
        o = CryptoWaveOrchestrator(waves=[wave1, wave2])

        o.open_wave("W1")
        b1 = o.commit_wave("W1", ROLLBACK_PLAN, ROLLBACK_EVIDENCE)

        o.open_wave("W2")
        b2 = o.commit_wave("W2", "wave-2 rollback plan", "wave-2 tests passed")

        assert b1.wave_id == "W1"
        assert b2.wave_id == "W2"
        assert o.is_committed("W1")
        assert o.is_committed("W2")
