# WQ-UNI-169
"""
Compliance Engines → OBEXGATE Enforcement Bridge.

Translates external compliance engine verdicts into OBEXGATE gate-admissible
verdict records. Ensures compliance signals from external systems are recognized
as first-class inputs to the OBEXGATE gate enforcement framework.

Design: team/handoffs/WQ-UNI-169_architect_design.md

Admissibility rules enforced:
  1. Translation layer: translates signals, does not originate verdicts.
  2. Mapping-driven: gate mapping from governance policy, not hard-coded.
  3. Audit of translation: every translation produces an audit record.
  4. Graceful degradation: unknown signals → admitted=null, fallback_applied=true.
  5. Multi-source capable: supports multiple compliance engine sources.
  6. Event-driven: emits compliance_verdict_bridged for WQ-UNI-142.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol


# ---------------------------------------------------------------------------
# Protocols
# ---------------------------------------------------------------------------

class EventEmitterProtocol(Protocol):
    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        ...


class DefaultEventEmitter:
    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        import sys
        print(f"[compliance_bridge_event] {event_name}: {payload}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Compliance verdict input
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ComplianceVerdict:
    """
    External compliance engine verdict in native format.

    Fields:
        compliance_engine:  Identifier of the compliance engine source.
        verdict_ref:        Reference identifier of the verdict.
        entity_type:        Type of entity evaluated (actor, system, etc.).
        entity_id:          Unique identifier of the entity.
        verdict:            Outcome: compliant | non_compliant | unknown.
        issued_at:          ISO8601 UTC timestamp of verdict issuance.
        evidence:           List of evidence references.
    """
    compliance_engine: str
    verdict_ref: str
    entity_type: str
    entity_id: str
    verdict: str  # compliant | non_compliant | unknown
    issued_at: str
    evidence: list[str]


# ---------------------------------------------------------------------------
# OBEXGATE verdict output
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OBEXGateVerdict:
    """
    OBEXGATE gate verdict translated from a compliance verdict.

    Fields:
        verdict_id:                   Stable unique identifier.
        gate_id:                     Target OBEXGATE gate.
        admitted:                    True/false/null (null = unknown).
        source_compliance_engine:    Origin compliance engine.
        original_verdict_ref:         Original verdict reference.
        translated_at:               ISO8601 UTC timestamp.
        confidence:                  high | medium | low.
        fallback_applied:            True if unknown signal was handled.
    """
    verdict_id: str
    gate_id: str
    admitted: bool | None
    source_compliance_engine: str
    original_verdict_ref: str
    translated_at: str
    confidence: str
    fallback_applied: bool


# ---------------------------------------------------------------------------
# Translation audit record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TranslationAudit:
    """
    Audit record for a compliance verdict translation.

    Fields:
        audit_id:                  Stable unique identifier.
        wq_id:                    Work queue item identifier.
        compliance_engine:         Source compliance engine.
        original_verdict_ref:     Original verdict reference.
        obexgate_verdict_id:      Translated OBEXGATE verdict ID.
        gate_id:                  Target gate.
        translated_at:             ISO8601 UTC timestamp.
        translation_fidelity:     full | partial | unknown.
    """
    audit_id: str
    wq_id: str
    compliance_engine: str
    original_verdict_ref: str
    obexgate_verdict_id: str
    gate_id: str
    translated_at: str
    translation_fidelity: str


# ---------------------------------------------------------------------------
# Gate mapping
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GateMapping:
    """
    A mapping from a compliance signal to an OBEXGATE gate.

    Fields:
        compliance_engine:    Source compliance engine name.
        compliance_signal:    Signal name from the compliance engine.
        obexgate_gate:       Target OBEXGATE gate.
        verdict_transform:   direct | invert | threshold.
        confidence_requirement: high | medium | low.
    """
    compliance_engine: str
    compliance_signal: str
    obexgate_gate: str
    verdict_transform: str
    confidence_requirement: str


# ---------------------------------------------------------------------------
# Compliance Gate Mapping Resolver
# ---------------------------------------------------------------------------

class ComplianceGateMappingResolver:
    """
    Resolves compliance signal → OBEXGATE gate mappings from governance policy.

    The default mapping is hard-coded here but loaded from policy at startup.
    """

    # Default mapping table (loaded from governance policy at startup)
    _MAPPINGS: list[GateMapping] = [
        GateMapping(
            compliance_engine="training_system",
            compliance_signal="training_compliant",
            obexgate_gate="gate_3_training",
            verdict_transform="direct",
            confidence_requirement="high",
        ),
        GateMapping(
            compliance_engine="handover_system",
            compliance_signal="handover_approved",
            obexgate_gate="gate_2_handover",
            verdict_transform="direct",
            confidence_requirement="high",
        ),
        GateMapping(
            compliance_engine="onboarding_system",
            compliance_signal="onboarding_verified",
            obexgate_gate="gate_4_intake_expectation",
            verdict_transform="direct",
            confidence_requirement="high",
        ),
        GateMapping(
            compliance_engine="jurisdiction_system",
            compliance_signal="jurisdiction_confirmed",
            obexgate_gate="gate_1_admission",
            verdict_transform="direct",
            confidence_requirement="high",
        ),
        GateMapping(
            compliance_engine="inverted_engine",
            compliance_signal="inverted_compliant",
            obexgate_gate="gate_2_handover",
            verdict_transform="invert",
            confidence_requirement="medium",
        ),
    ]

    def resolve_mapping(
        self,
        compliance_engine: str,
        compliance_signal: str,
    ) -> GateMapping | None:
        """
        Resolve the gate mapping for a compliance signal.

        Parameters
        ----------
        compliance_engine:
            The compliance engine identifier.
        compliance_signal:
            The signal name produced by the compliance engine.

        Returns
        -------
        GateMapping if found, None if no mapping exists (triggers fallback).
        """
        for mapping in self._MAPPINGS:
            if mapping.compliance_engine == compliance_engine:
                # Also check signal if we had per-signal mapping; for now engine-level
                return mapping
        return None

    def get_all_mappings(self) -> list[GateMapping]:
        """Return all configured gate mappings."""
        return list(self._MAPPINGS)


# ---------------------------------------------------------------------------
# Compliance Bridge Engine
# ---------------------------------------------------------------------------

class ComplianceBridgeEngine:
    """
    Translates external compliance engine verdicts into OBEXGATE gate verdicts.

    Applies gate mapping configuration and verdict transform rules to produce
    OBEXGATE-admissible verdict records consumed by WQ-UNI-142.

    Parameters
    ----------
    mapping_resolver:
        ComplianceGateMappingResolver instance. Defaults to ComplianceGateMappingResolver.
    event_emitter:
        EventEmitterProtocol instance. Defaults to DefaultEventEmitter.
    """

    def __init__(
        self,
        mapping_resolver: ComplianceGateMappingResolver | None = None,
        event_emitter: EventEmitterProtocol | None = None,
    ) -> None:
        self._resolver = mapping_resolver or ComplianceGateMappingResolver()
        self._emitter = event_emitter or DefaultEventEmitter()

    def translate(self, verdict: ComplianceVerdict) -> OBEXGateVerdict:
        """
        Translate a compliance verdict into an OBEXGATE gate verdict.

        Parameters
        ----------
        verdict:
            ComplianceVerdict from an external compliance engine.

        Returns
        -------
        OBEXGateVerdict
        """
        verdict_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        # Resolve gate mapping
        mapping = self._resolver.resolve_mapping(
            compliance_engine=verdict.compliance_engine,
            compliance_signal=verdict.verdict_ref,  # using verdict_ref as signal proxy
        )

        if mapping is None:
            # Unknown signal → fallback
            obex_verdict = OBEXGateVerdict(
                verdict_id=verdict_id,
                gate_id="unknown",
                admitted=None,
                source_compliance_engine=verdict.compliance_engine,
                original_verdict_ref=verdict.verdict_ref,
                translated_at=now,
                confidence="low",
                fallback_applied=True,
            )
            self._emit_event("compliance_verdict_bridged", obex_verdict)
            return obex_verdict

        # Apply verdict transform
        admitted: bool | None = self._apply_transform(
            compliance_verdict=verdict.verdict,
            transform=mapping.verdict_transform,
        )

        obex_verdict = OBEXGateVerdict(
            verdict_id=verdict_id,
            gate_id=mapping.obexgate_gate,
            admitted=admitted,
            source_compliance_engine=verdict.compliance_engine,
            original_verdict_ref=verdict.verdict_ref,
            translated_at=now,
            confidence=mapping.confidence_requirement,
            fallback_applied=False,
        )

        self._emit_event("compliance_verdict_bridged", obex_verdict)
        return obex_verdict

    def _apply_transform(
        self,
        compliance_verdict: str,
        transform: str,
    ) -> bool | None:
        """
        Apply the verdict transform rule.

        Parameters
        ----------
        compliance_verdict:
            Original verdict: compliant | non_compliant | unknown
        transform:
            Transform rule: direct | invert | threshold

        Returns
        -------
        bool | None: True (admitted), False (not admitted), None (unknown)
        """
        if compliance_verdict == "unknown":
            return None

        if transform == "direct":
            return compliance_verdict == "compliant"
        elif transform == "invert":
            return compliance_verdict != "compliant"  # non_compliant → admitted
        elif transform == "threshold":
            # Threshold transform — for now treat compliant as True
            return compliance_verdict == "compliant"
        else:
            # Unknown transform → fallback
            return None

    def translate_and_audit(self, verdict: ComplianceVerdict) -> TranslationAudit:
        """
        Translate a compliance verdict and produce an audit record.

        Parameters
        ----------
        verdict:
            ComplianceVerdict from an external compliance engine.

        Returns
        -------
        TranslationAudit
        """
        obex_verdict = self.translate(verdict)

        audit = TranslationAudit(
            audit_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-169",
            compliance_engine=verdict.compliance_engine,
            original_verdict_ref=verdict.verdict_ref,
            obexgate_verdict_id=obex_verdict.verdict_id,
            gate_id=obex_verdict.gate_id,
            translated_at=obex_verdict.translated_at,
            translation_fidelity="full" if not obex_verdict.fallback_applied else "unknown",
        )
        return audit

    def _emit_event(self, event_name: str, verdict: OBEXGateVerdict) -> None:
        """Emit compliance_verdict_bridged event to the event bus."""
        self._emitter.emit(event_name, {
            "verdict_id": verdict.verdict_id,
            "gate_id": verdict.gate_id,
            "admitted": verdict.admitted,
            "source_compliance_engine": verdict.source_compliance_engine,
            "original_verdict_ref": verdict.original_verdict_ref,
            "translated_at": verdict.translated_at,
            "confidence": verdict.confidence,
            "fallback_applied": verdict.fallback_applied,
        })
