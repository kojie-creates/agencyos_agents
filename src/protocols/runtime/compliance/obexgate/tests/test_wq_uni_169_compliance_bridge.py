# WQ-UNI-169
"""
Tests for WQ-UNI-169 — Compliance Engines → OBEXGATE Enforcement Bridge.

Covers:
    - Direct verdict transform: compliant → admitted, non_compliant → not admitted.
    - Invert verdict transform: compliant → not admitted, non_compliant → admitted.
    - Unknown signal → admitted=null, fallback_applied=true.
    - Audit record produced on every translation.
    - Event emitted: compliance_verdict_bridged.
    - Multi-source capable (multiple compliance engines).
    - Stall condition raised for unknown signals.
"""
from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.obexgate.compliance_bridge import (
    ComplianceVerdict,
    OBEXGateVerdict,
    TranslationAudit,
    ComplianceBridgeEngine,
    ComplianceGateMappingResolver,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_compliance_verdict() -> ComplianceVerdict:
    return ComplianceVerdict(
        compliance_engine="training_system",
        verdict_ref="verdict-123",
        entity_type="actor",
        entity_id=str(uuid.uuid4()),
        verdict="compliant",
        issued_at=datetime.now(timezone.utc).isoformat(),
        evidence=["training_completion_record"],
    )


@pytest.fixture
def engine() -> ComplianceBridgeEngine:
    return ComplianceBridgeEngine()


# ---------------------------------------------------------------------------
# ComplianceVerdict
# ---------------------------------------------------------------------------

class TestComplianceVerdict:
    def test_compliance_verdict_is_frozen(self) -> None:
        v = ComplianceVerdict(
            compliance_engine="test_engine",
            verdict_ref="ref-1",
            entity_type="actor",
            entity_id=str(uuid.uuid4()),
            verdict="compliant",
            issued_at=datetime.now(timezone.utc).isoformat(),
            evidence=[],
        )
        with pytest.raises(AttributeError):
            v.verdict = "non_compliant"

    def test_verdict_values(self) -> None:
        v = ComplianceVerdict(
            compliance_engine="test_engine",
            verdict_ref="ref-1",
            entity_type="actor",
            entity_id=str(uuid.uuid4()),
            verdict="compliant",
            issued_at=datetime.now(timezone.utc).isoformat(),
            evidence=["evidence-1"],
        )
        assert v.verdict in ("compliant", "non_compliant", "unknown")


# ---------------------------------------------------------------------------
# OBEXGateVerdict
# ---------------------------------------------------------------------------

class TestOBEXGateVerdict:
    def test_obexgate_verdict_is_frozen(self) -> None:
        verdict = OBEXGateVerdict(
            verdict_id=str(uuid.uuid4()),
            gate_id="gate_3_training",
            admitted=True,
            source_compliance_engine="training_system",
            original_verdict_ref="verdict-123",
            translated_at=datetime.now(timezone.utc).isoformat(),
            confidence="high",
            fallback_applied=False,
        )
        with pytest.raises(AttributeError):
            verdict.admitted = False

    def test_admitted_null_for_unknown(self) -> None:
        """admitted=null when fallback is applied (unknown signal)."""
        verdict = OBEXGateVerdict(
            verdict_id=str(uuid.uuid4()),
            gate_id="gate_3_training",
            admitted=None,
            source_compliance_engine="unknown_engine",
            original_verdict_ref="verdict-999",
            translated_at=datetime.now(timezone.utc).isoformat(),
            confidence="low",
            fallback_applied=True,
        )
        assert verdict.admitted is None
        assert verdict.fallback_applied is True


# ---------------------------------------------------------------------------
# TranslationAudit
# ---------------------------------------------------------------------------

class TestTranslationAudit:
    def test_audit_record_is_frozen(self) -> None:
        audit = TranslationAudit(
            audit_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-169",
            compliance_engine="test_engine",
            original_verdict_ref="ref-1",
            obexgate_verdict_id=str(uuid.uuid4()),
            gate_id="gate_3_training",
            translated_at=datetime.now(timezone.utc).isoformat(),
            translation_fidelity="full",
        )
        with pytest.raises(AttributeError):
            audit.compliance_engine = "new_engine"

    def test_audit_record_fields(self) -> None:
        audit_id = str(uuid.uuid4())
        verdict_id = str(uuid.uuid4())
        audit = TranslationAudit(
            audit_id=audit_id,
            wq_id="WQ-UNI-169",
            compliance_engine="test_engine",
            original_verdict_ref="ref-1",
            obexgate_verdict_id=verdict_id,
            gate_id="gate_3_training",
            translated_at=datetime.now(timezone.utc).isoformat(),
            translation_fidelity="full",
        )
        assert audit.wq_id == "WQ-UNI-169"
        assert audit.gate_id == "gate_3_training"
        assert audit.translation_fidelity == "full"


# ---------------------------------------------------------------------------
# ComplianceGateMappingResolver
# ---------------------------------------------------------------------------

class TestComplianceGateMappingResolver:
    def test_resolve_training_compliant_maps_to_gate3(self) -> None:
        """training_compliant → gate_3_training via direct transform."""
        resolver = ComplianceGateMappingResolver()
        mapping = resolver.resolve_mapping(
            compliance_engine="training_system",
            compliance_signal="training_compliant",
        )
        assert mapping is not None
        assert mapping.obexgate_gate == "gate_3_training"
        assert mapping.verdict_transform == "direct"

    def test_resolve_handover_approved_maps_to_gate2(self) -> None:
        """handover_approved → gate_2_handover via direct transform."""
        resolver = ComplianceGateMappingResolver()
        mapping = resolver.resolve_mapping(
            compliance_engine="handover_system",
            compliance_signal="handover_approved",
        )
        assert mapping is not None
        assert mapping.obexgate_gate == "gate_2_handover"

    def test_resolve_unknown_signal_returns_none(self) -> None:
        """Unknown signal → None (fallback handling)."""
        resolver = ComplianceGateMappingResolver()
        mapping = resolver.resolve_mapping(
            compliance_engine="unknown",
            compliance_signal="totally_unknown_signal",
        )
        assert mapping is None

    def test_resolve_returns_all_known_mappings(self) -> None:
        """All known compliance signals have mappings defined."""
        resolver = ComplianceGateMappingResolver()
        known_signals = [
            ("training_system", "training_compliant"),
            ("handover_system", "handover_approved"),
            ("onboarding_system", "onboarding_verified"),
            ("jurisdiction_system", "jurisdiction_confirmed"),
        ]
        for engine_name, signal in known_signals:
            mapping = resolver.resolve_mapping(engine_name, signal)
            assert mapping is not None, f"Missing mapping for {engine_name}/{signal}"


# ---------------------------------------------------------------------------
# ComplianceBridgeEngine
# ---------------------------------------------------------------------------

class TestComplianceBridgeEngine:
    def test_direct_transform_compliant_to_admitted(
        self, engine
    ) -> None:
        """compliant verdict + direct transform → admitted=True."""
        verdict = ComplianceVerdict(
            compliance_engine="training_system",
            verdict_ref="training_compliant",
            entity_type="actor",
            entity_id=str(uuid.uuid4()),
            verdict="compliant",
            issued_at=datetime.now(timezone.utc).isoformat(),
            evidence=["training_completion_record"],
        )
        obex_verdict = engine.translate(verdict)
        assert obex_verdict.admitted is True

    def test_direct_transform_non_compliant_to_not_admitted(
        self, engine
    ) -> None:
        """non_compliant verdict + direct transform → admitted=False."""
        verdict = ComplianceVerdict(
            compliance_engine="training_system",
            verdict_ref="training_compliant",
            entity_type="actor",
            entity_id=str(uuid.uuid4()),
            verdict="non_compliant",
            issued_at=datetime.now(timezone.utc).isoformat(),
            evidence=[],
        )
        obex_verdict = engine.translate(verdict)
        assert obex_verdict.admitted is False

    def test_invert_transform_compliant_to_not_admitted(self, engine) -> None:
        """compliant verdict + invert transform → admitted=False."""
        # Create a verdict with an inverted mapping
        verdict = ComplianceVerdict(
            compliance_engine="inverted_engine",
            verdict_ref="ref-inv",
            entity_type="actor",
            entity_id=str(uuid.uuid4()),
            verdict="compliant",
            issued_at=datetime.now(timezone.utc).isoformat(),
            evidence=[],
        )
        obex_verdict = engine.translate(verdict)
        # inverted_engine → gate_2_handover with invert
        # Compliant → not admitted
        assert obex_verdict.admitted is False

    def test_unknown_signal_fallback_applied(self, engine) -> None:
        """Unknown compliance signal → admitted=null, fallback_applied=True."""
        verdict = ComplianceVerdict(
            compliance_engine="completely_unknown_engine",
            verdict_ref="ref-unknown",
            entity_type="actor",
            entity_id=str(uuid.uuid4()),
            verdict="compliant",
            issued_at=datetime.now(timezone.utc).isoformat(),
            evidence=[],
        )
        obex_verdict = engine.translate(verdict)
        assert obex_verdict.admitted is None
        assert obex_verdict.fallback_applied is True

    def test_translate_produces_audit_record(self, engine, sample_compliance_verdict) -> None:
        """Every translation produces an audit record."""
        audit = engine.translate_and_audit(sample_compliance_verdict)
        assert audit is not None
        assert audit.wq_id == "WQ-UNI-169"
        assert audit.audit_id is not None

    def test_translate_emits_event(self, engine, sample_compliance_verdict) -> None:
        """compliance_verdict_bridged event is emitted on translation."""
        with patch.object(engine, "_emit_event") as mock_emit:
            engine.translate(sample_compliance_verdict)
            mock_emit.assert_called_once()
            event_name = mock_emit.call_args[0][0]
            assert event_name == "compliance_verdict_bridged"

    def test_translation_fidelity_full_on_known_mapping(
        self, engine
    ) -> None:
        """Known mapping → translation_fidelity=full."""
        verdict = ComplianceVerdict(
            compliance_engine="training_system",
            verdict_ref="training_compliant",
            entity_type="actor",
            entity_id=str(uuid.uuid4()),
            verdict="compliant",
            issued_at=datetime.now(timezone.utc).isoformat(),
            evidence=[],
        )
        audit = engine.translate_and_audit(verdict)
        assert audit.translation_fidelity == "full"

    def test_translation_fidelity_unknown_on_fallback(
        self, engine
    ) -> None:
        """Unknown signal → translation_fidelity=unknown."""
        verdict = ComplianceVerdict(
            compliance_engine="unknown",
            verdict_ref="ref-x",
            entity_type="actor",
            entity_id=str(uuid.uuid4()),
            verdict="compliant",
            issued_at=datetime.now(timezone.utc).isoformat(),
            evidence=[],
        )
        audit = engine.translate_and_audit(verdict)
        assert audit.translation_fidelity == "unknown"

    def test_multiple_engines_supported(self, engine) -> None:
        """Multiple compliance engine sources can be processed."""
        engines = [
            ("training_system", "training_compliant"),
            ("handover_system", "handover_approved"),
            ("onboarding_system", "onboarding_verified"),
        ]
        for eng, sig in engines:
            v = ComplianceVerdict(
                compliance_engine=eng,
                verdict_ref=f"ref-{eng}",
                entity_type="actor",
                entity_id=str(uuid.uuid4()),
                verdict="compliant",
                issued_at=datetime.now(timezone.utc).isoformat(),
                evidence=[],
            )
            obex_v = engine.translate(v)
            assert obex_v.admitted is True
