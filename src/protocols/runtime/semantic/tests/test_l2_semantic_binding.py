"""Tests for WQ-UNI-3063 L2 Semantic Binding Gate."""

from __future__ import annotations

import pytest

from src.protocols.runtime.semantic.binding import SemanticBindingGate, SemanticBindingResult, SemanticGateConfig
from src.protocols.runtime.semantic.consistency import CrossFieldConsistencyChecker
from src.protocols.runtime.semantic.semantic_register import (
    SemanticConflict,
    SemanticRegister,
    SemanticRegisterEntry,
    SemanticRegisterStore,
)
from src.protocols.runtime.semantic.types import SEMANTIC_TYPES, SemanticType, SemanticTypeRegistry
from src.protocols.runtime.semantic.validator import validate_semantic_types
from src.protocols.runtime.substrate.schema import GateVerdict, StageResult


# ═══════════════════════════════════════════════════════════════════
# SemanticType / SemanticTypeRegistry
# ═══════════════════════════════════════════════════════════════════

class TestSemanticType:
    def test_construct(self):
        st = SemanticType("test_type", "A test", str)
        assert st.name == "test_type"
        assert st.description == "A test"
        assert st.value_type is str

    def test_validate_pass(self):
        st = SEMANTIC_TYPES["patient_id"]
        assert st.validate("PAT123456") is None

    def test_validate_type_mismatch(self):
        st = SEMANTIC_TYPES["patient_id"]
        err = st.validate(12345)
        assert err is not None
        assert "Expected" in err

    def test_validate_enumeration(self):
        st = SEMANTIC_TYPES["governance_status"]
        assert st.validate("draft") is None
        assert st.validate("invalid_status") is not None

    def test_validate_regex(self):
        st = SEMANTIC_TYPES["patient_id"]
        assert st.validate("SHORT") is not None
        assert st.validate("VALID123456") is None  # matches ^[A-Z0-9]{6,12}$

    def test_risk_score_type(self):
        st = SEMANTIC_TYPES["risk_score"]
        assert st.validate(0.5) is None
        assert st.validate("0.5") is not None  # str not float

    def test_timestamp_iso8601(self):
        st = SEMANTIC_TYPES["timestamp_iso8601"]
        assert st.validate("2026-04-27T12:00:00Z") is None
        assert st.validate("not-a-timestamp") is not None


class TestSemanticTypeRegistry:
    def test_register_and_get(self):
        reg = SemanticTypeRegistry()
        st = SemanticType("custom_type", "Custom", str)
        reg.register(st)
        assert reg.get("custom_type") is st
        assert reg.has("custom_type")

    def test_not_found(self):
        reg = SemanticTypeRegistry()
        assert reg.get("nonexistent") is None
        assert not reg.has("nonexistent")

    def test_contains(self):
        reg = SemanticTypeRegistry(initial={"a": SEMANTIC_TYPES["patient_id"]})
        assert "a" in reg
        assert "b" not in reg

    def test_all(self):
        reg = SemanticTypeRegistry(initial=SEMANTIC_TYPES)
        types = reg.all()
        assert len(types) >= 7

    def test_initial_population(self):
        reg = SemanticTypeRegistry(initial={"test": SEMANTIC_TYPES["risk_score"]})
        assert reg.get("test") is SEMANTIC_TYPES["risk_score"]


# ═══════════════════════════════════════════════════════════════════
# SemanticRegister / SemanticRegisterStore
# ═══════════════════════════════════════════════════════════════════

class TestSemanticRegisterEntry:
    def test_construct(self):
        entry = SemanticRegisterEntry(
            agent_id="agent-a",
            field_id="patient_id",
            interpreted_value="PAT123456",
            semantic_type="patient_id",
            confidence="high",
            interpretation_timestamp="2026-04-27T12:00:00Z",
        )
        assert entry.agent_id == "agent-a"
        assert entry.field_id == "patient_id"
        assert entry.confidence == "high"

    def test_auto_entry_id(self):
        e1 = SemanticRegisterEntry("a", "f", "v", "t", "high", "ts")
        e2 = SemanticRegisterEntry("a", "f", "v", "t", "high", "ts")
        assert e1.entry_id != e2.entry_id


class TestSemanticRegister:
    def test_construct(self):
        reg = SemanticRegister(snapshot_id="snap-1")
        assert reg.snapshot_id == "snap-1"
        assert reg.entries == ()
        assert reg.conflicts == ()


class TestSemanticRegisterStore:
    def test_create(self):
        store = SemanticRegisterStore()
        reg = store.create("snap-1")
        assert reg.snapshot_id == "snap-1"
        assert store.get("snap-1") is reg

    def test_add_entry(self):
        store = SemanticRegisterStore()
        store.create("snap-1")
        reg = store.record_interpretation(
            snapshot_id="snap-1",
            agent_id="agent-a",
            field_id="risk_score",
            interpreted_value=0.3,
            semantic_type="risk_score",
            confidence="high",
        )
        assert len(reg.entries) == 1
        assert reg.entries[0].agent_id == "agent-a"

    def test_conflict_detection(self):
        store = SemanticRegisterStore()
        store.create("snap-1")
        store.record_interpretation(
            "snap-1", "agent-a", "risk_score", 0.3,
            "risk_score", "high",
        )
        reg = store.record_interpretation(
            "snap-1", "agent-b", "risk_score", 0.9,
            "risk_score", "high",
        )
        assert len(reg.conflicts) == 1
        assert reg.conflicts[0].field_id == "risk_score"

    def test_no_conflict_same_agent(self):
        store = SemanticRegisterStore()
        store.create("snap-1")
        store.record_interpretation(
            "snap-1", "agent-a", "risk_score", 0.3,
            "risk_score", "high",
        )
        reg = store.record_interpretation(
            "snap-1", "agent-a", "risk_score", 0.3,
            "risk_score", "high",
        )
        assert len(reg.conflicts) == 0

    def test_resolve_conflicts(self):
        store = SemanticRegisterStore()
        store.create("snap-1")
        store.record_interpretation("snap-1", "a", "f1", "x", "t", "high")
        store.record_interpretation("snap-1", "b", "f1", "y", "t", "high")
        reg = store.resolve_conflicts("snap-1", {"f1"})
        assert len(reg.conflicts) == 0

    def test_get_nonexistent(self):
        store = SemanticRegisterStore()
        assert store.get("nonexistent") is None

    def test_auto_create_on_add_entry(self):
        store = SemanticRegisterStore()
        reg = store.record_interpretation(
            "new-snap", "agent-a", "field_x", "val", "t", "low",
        )
        assert reg.snapshot_id == "new-snap"
        assert len(reg.entries) == 1


# ═══════════════════════════════════════════════════════════════════
# CrossFieldConsistencyChecker
# ═══════════════════════════════════════════════════════════════════

class TestCrossFieldConsistencyChecker:
    def test_no_domain_fields_passes(self):
        checker = CrossFieldConsistencyChecker()
        passed, issues = checker.check_intra_domain({}, SemanticTypeRegistry())
        assert passed
        assert issues == []

    def test_intra_domain_governance_violation(self):
        checker = CrossFieldConsistencyChecker()
        payload = {
            "status_a": "evaluated",
            "status_b": "draft",
        }
        domain_fields = {"governance": ("status_a", "status_b")}
        passed, issues = checker.check_intra_domain(
            payload, SemanticTypeRegistry(), domain_fields,
        )
        assert not passed
        assert any("order violation" in i for i in issues)

    def test_intra_domain_risk_divergence(self):
        checker = CrossFieldConsistencyChecker()
        payload = {"score_a": 0.9, "score_b": 0.1}
        domain_fields = {"risk": ("score_a", "score_b")}
        passed, issues = checker.check_intra_domain(
            payload, SemanticTypeRegistry(), domain_fields,
        )
        assert not passed
        assert any("diverge" in i for i in issues)

    def test_cross_domain_conflict(self):
        checker = CrossFieldConsistencyChecker()
        payload = {"status": "blocked", "approval": "approved"}
        dep_map = {"status": ["approval"]}
        passed, issues = checker.check_cross_domain(payload, dep_map)
        assert not passed

    def test_cross_domain_empty_map(self):
        checker = CrossFieldConsistencyChecker()
        passed, issues = checker.check_cross_domain({})
        assert passed

    def test_temporal_sequence_ok(self):
        checker = CrossFieldConsistencyChecker()
        payload = {"start": "2026-01-01", "end": "2026-06-01"}
        temporal = {"seq": ("start", "end")}
        passed, issues = checker.check_temporal_sequence(payload, temporal)
        assert passed

    def test_temporal_sequence_violation(self):
        checker = CrossFieldConsistencyChecker()
        payload = {"start": "2026-06-01", "end": "2026-01-01"}
        temporal = {"seq": ("start", "end")}
        passed, issues = checker.check_temporal_sequence(payload, temporal)
        assert not passed

    def test_check_all(self):
        checker = CrossFieldConsistencyChecker()
        payload = {"status_a": "evaluated", "status_b": "draft"}
        domain = {"governance": ("status_a", "status_b")}
        passed, issues = checker.check_all(
            payload, SemanticTypeRegistry(), domain_fields=domain,
        )
        assert not passed
        assert any("order violation" in i for i in issues)


# ═══════════════════════════════════════════════════════════════════
# SemanticBindingGate
# ═══════════════════════════════════════════════════════════════════

class TestSemanticBindingGate:
    def test_block_no_integrity_token(self):
        gate = SemanticBindingGate()
        result = gate.evaluate({}, "hash", integrity_token=None)
        assert result.verdict == GateVerdict.BLOCK
        assert result.blocked_at == "semantic_prerequisite"

    def test_pass_single_agent_no_field_map(self):
        gate = SemanticBindingGate()
        result = gate.evaluate({}, "hash", integrity_token="tok-123")
        assert result.verdict == GateVerdict.PASS
        assert result.binding_token is not None

    def test_semantic_type_unknown(self):
        gate = SemanticBindingGate()
        result = gate.evaluate(
            {"field_x": "value"},
            "hash",
            integrity_token="tok-123",
            field_semantic_types={"field_x": "nonexistent_type"},
        )
        assert result.verdict == GateVerdict.BLOCK
        assert "semantic_types" in str(result.blocked_at)

    def test_semantic_type_violation(self):
        gate = SemanticBindingGate()
        result = gate.evaluate(
            {"patient_id": 12345},
            "hash",
            integrity_token="tok-123",
            field_semantic_types={"patient_id": "patient_id"},
        )
        assert result.verdict == GateVerdict.BLOCK

    def test_semantic_type_pass(self):
        gate = SemanticBindingGate()
        result = gate.evaluate(
            {"patient_id": "PAT123456"},
            "hash",
            integrity_token="tok-123",
            field_semantic_types={"patient_id": "patient_id"},
        )
        assert result.verdict == GateVerdict.PASS
        assert result.binding_token is not None

    def test_mr_conflict_blocks(self):
        store = SemanticRegisterStore()
        store.create("snap-1")
        store.record_interpretation("snap-1", "agent-a", "risk_score", 0.3, "risk_score", "high")
        reg = store.record_interpretation("snap-1", "agent-b", "risk_score", 0.9, "risk_score", "high")

        gate = SemanticBindingGate(SemanticGateConfig(require_register=True))
        result = gate.evaluate(
            {"risk_score": 0.3},
            "hash",
            integrity_token="tok-123",
            semantic_register=reg,
        )
        assert result.verdict == GateVerdict.BLOCK
        assert "semantic_register" in str(result.blocked_at)

    def test_mr_no_register_skipped_no_require(self):
        gate = SemanticBindingGate()
        result = gate.evaluate({}, "hash", integrity_token="tok-123")
        assert result.verdict == GateVerdict.PASS

    def test_mr_require_register_missing_blocks(self):
        gate = SemanticBindingGate(SemanticGateConfig(require_register=True))
        result = gate.evaluate({}, "hash", integrity_token="tok-123")
        assert result.verdict == GateVerdict.BLOCK
        assert "semantic_register" in str(result.blocked_at)

    def test_flag_on_cf_issues(self):
        gate = SemanticBindingGate()
        payload = {"status_a": "evaluated", "status_b": "draft"}
        domain = {"governance": ("status_a", "status_b")}
        result = gate.evaluate(
            payload, "hash", integrity_token="tok-123",
            domain_fields=domain,
        )
        assert result.verdict == GateVerdict.FLAG
        assert result.binding_token is not None

    def test_binding_token_not_none_on_pass(self):
        gate = SemanticBindingGate()
        result = gate.evaluate({}, "hash", integrity_token="tok")
        assert result.binding_token is not None
        assert len(result.binding_token) > 0

    def test_binding_token_none_on_block(self):
        gate = SemanticBindingGate()
        result = gate.evaluate({}, "hash", integrity_token=None)
        assert result.binding_token is None

    def test_stage_results_present(self):
        gate = SemanticBindingGate()
        result = gate.evaluate({}, "hash", integrity_token="tok")
        assert len(result.stage_results) >= 2

    def test_evaluated_at_set(self):
        gate = SemanticBindingGate()
        result = gate.evaluate({}, "hash", integrity_token="tok")
        assert result.evaluated_at is not None

    def test_st004_unit_dimension_mismatch(self):
        """ST-004: currency unit prefix mismatch blocks."""
        reg = SemanticTypeRegistry()
        reg.register(SemanticType("cost_usd", "Cost in USD", str, unit="currency_USD"))
        gate = SemanticBindingGate(type_registry=reg)
        result = gate.evaluate(
            {"cost": "500"},
            "hash",
            integrity_token="tok-123",
            field_semantic_types={"cost": "cost_usd"},
        )
        assert result.verdict == GateVerdict.BLOCK
        assert "ST-004" in str(result.stage_results[0].context.get("issues", []))

    def test_st004_unit_dimension_match(self):
        """ST-004: currency prefix on value passes."""
        reg = SemanticTypeRegistry()
        reg.register(SemanticType("cost_usd", "Cost in USD", str, unit="currency_USD"))
        gate = SemanticBindingGate(type_registry=reg)
        result = gate.evaluate(
            {"cost": "$500"},
            "hash",
            integrity_token="tok-123",
            field_semantic_types={"cost": "cost_usd"},
        )
        assert result.verdict == GateVerdict.PASS

    def test_mr003_handoff_integrity_blocks(self):
        """MR-003: divergent interpretations across agent handoff blocks."""
        store = SemanticRegisterStore()
        store.create("snap-1")
        store.record_interpretation(
            "snap-1", "agent-a", "patient_status", "stable",
            "governance_status", "high",
        )
        reg = store.record_interpretation(
            "snap-1", "agent-b", "patient_status", "critical",
            "governance_status", "high",
        )
        gate = SemanticBindingGate(SemanticGateConfig(require_register=True))
        result = gate.evaluate(
            {"patient_status": "stable"},
            "hash",
            integrity_token="tok-123",
            semantic_register=reg,
        )
        assert result.verdict == GateVerdict.BLOCK
        assert "MR-003" in str(result.stage_results[-1].context.get("issues", []))

    def test_mr003_handoff_integrity_pass(self):
        """MR-003: matching interpretations pass."""
        store = SemanticRegisterStore()
        store.create("snap-1")
        store.record_interpretation(
            "snap-1", "agent-a", "patient_status", "stable",
            "governance_status", "high",
        )
        reg = store.record_interpretation(
            "snap-1", "agent-b", "patient_status", "stable",
            "governance_status", "high",
        )
        gate = SemanticBindingGate(SemanticGateConfig(require_register=True))
        result = gate.evaluate(
            {"patient_status": "stable"},
            "hash",
            integrity_token="tok-123",
            semantic_register=reg,
        )
        assert result.verdict == GateVerdict.PASS

    def test_mr004_null_interpretation_blocks(self):
        """MR-004: 'unknown' interpretation with block_on_low_confidence blocks."""
        store = SemanticRegisterStore()
        store.create("snap-1")
        reg = store.record_interpretation(
            "snap-1", "agent-a", "risk_score", "unknown",
            "risk_score", "low",
        )
        gate = SemanticBindingGate(SemanticGateConfig(
            require_register=True, block_on_low_confidence=True,
        ))
        result = gate.evaluate(
            {"risk_score": 0.5},
            "hash",
            integrity_token="tok-123",
            semantic_register=reg,
        )
        assert result.verdict == GateVerdict.BLOCK
        assert "MR-004" in str(result.stage_results[-1].context.get("issues", []))

    def test_mr004_null_interpretation_allowed(self):
        """MR-004: 'unknown' passes when block_on_low_confidence=False."""
        store = SemanticRegisterStore()
        store.create("snap-1")
        reg = store.record_interpretation(
            "snap-1", "agent-a", "risk_score", "unknown",
            "risk_score", "low",
        )
        gate = SemanticBindingGate(SemanticGateConfig(
            require_register=True, block_on_low_confidence=False,
        ))
        result = gate.evaluate(
            {"risk_score": 0.5},
            "hash",
            integrity_token="tok-123",
            semantic_register=reg,
        )
        assert result.verdict == GateVerdict.PASS


# ═══════════════════════════════════════════════════════════════════
# validate_semantic_types helper
# ═══════════════════════════════════════════════════════════════════

class TestValidateSemanticTypes:
    def test_no_violations(self):
        reg = SemanticTypeRegistry(initial=SEMANTIC_TYPES)
        violations = validate_semantic_types(
            {"patient_id": "PAT123456"},
            {"patient_id": "patient_id"},
            reg,
        )
        assert violations == []

    def test_unknown_type(self):
        violations = validate_semantic_types(
            {"f": "v"},
            {"f": "nonexistent"},
            SemanticTypeRegistry(),
        )
        assert len(violations) == 1
        assert "unknown semantic type" in violations[0]

    def test_type_mismatch(self):
        reg = SemanticTypeRegistry(initial=SEMANTIC_TYPES)
        violations = validate_semantic_types(
            {"patient_id": 123},
            {"patient_id": "patient_id"},
            reg,
        )
        assert len(violations) == 1

    def test_enumeration_violation(self):
        reg = SemanticTypeRegistry(initial=SEMANTIC_TYPES)
        violations = validate_semantic_types(
            {"status": "invalid"},
            {"status": "governance_status"},
            reg,
        )
        assert len(violations) == 1
