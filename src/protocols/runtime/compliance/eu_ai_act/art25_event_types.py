# coding: utf-8
# WQ-UNI-3114
"""
runtime/compliance/eu_ai_act/art25_event_types.py -- WQ-UNI-3114-A

EU AI Act Article 25 substantial-modification event-type strings + payload
field constants. Mirrors art16_29_event_types.py shape.

Authority: WQ-UNI-3114 architect design (2026-05-01)
Plan reference: docs/superpowers/plans/2026-05-01-3114-art25-substantial-modification.md
"""

from __future__ import annotations


# ---------------------------------------------------------------------------
# Event-type strings (raw strings; ImmutableEventLog accepts raw strings per
# Art-72 precedent — no EventType enum mutation required).
# ---------------------------------------------------------------------------

# --- category: action ---
art25_change_classified = "art25_change_classified"
    # A change has been classified against the Art 25 substantial-modification
    # threshold scheme.
    # Required payload fields: decision_id, change_id, system_id,
    #   provider_name, classification, dimension_bands, severity_max,
    #   prior_cert_id, decided_at, entry_hash.

art25_reclassification_emitted = "art25_reclassification_emitted"
    # A SUBSTANTIAL classification has fired a drift-signal-shaped
    # reclassification event for downstream (3114-C) consumption.
    # Required payload fields: decision_id, agent_id, dimension, severity,
    #   divergence, baseline, observed, evidence_refs, detected_at,
    #   art25_anchor.

art25_gate_response_recorded = "art25_gate_response_recorded"
    # A gate response (BLOCK / RE_ASSESS / NOTIFY_ONLY) has been recorded
    # against a SUBSTANTIAL classification.
    # Required payload fields: decision_id, response, recorded_at,
    #   grace_window_iso, notify_targets.

# --- category: violation ---
art25_conformity_voided = "art25_conformity_voided"
    # The prior conformity assessment for the AI system has been voided as a
    # consequence of a SUBSTANTIAL modification.
    # Required payload fields: decision_id, prior_cert_id, system_id,
    #   provider_name, voided_at, art25_anchor.


# ---------------------------------------------------------------------------
# Category assignment helper
# ---------------------------------------------------------------------------

def art25_category(event_type: str) -> str:
    """
    Return the category for a WQ-UNI-3114 Art 25 event type.

    Returns one of: "action", "violation", "unknown".
    """
    _action = {
        art25_change_classified,
        art25_reclassification_emitted,
        art25_gate_response_recorded,
    }
    _violation = {art25_conformity_voided}

    if event_type in _action:
        return "action"
    if event_type in _violation:
        return "violation"
    return "unknown"


# ---------------------------------------------------------------------------
# Required payload-field constants per event type
# ---------------------------------------------------------------------------

ART25_CHANGE_CLASSIFIED_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "decision_id",
    "change_id",
    "system_id",
    "provider_name",
    "classification",
    "dimension_bands",
    "severity_max",
    "prior_cert_id",
    "decided_at",
    "entry_hash",
})

ART25_RECLASSIFICATION_EMITTED_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "decision_id",
    "agent_id",
    "dimension",
    "severity",
    "divergence",
    "baseline",
    "observed",
    "evidence_refs",
    "detected_at",
    "art25_anchor",
})

ART25_GATE_RESPONSE_RECORDED_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "decision_id",
    "response",
    "recorded_at",
    "grace_window_iso",
    "notify_targets",
})

ART25_CONFORMITY_VOIDED_PAYLOAD_FIELDS: frozenset[str] = frozenset({
    "decision_id",
    "prior_cert_id",
    "system_id",
    "provider_name",
    "voided_at",
    "art25_anchor",
})


# Anchor citation strings keyed by triggering dimension. Per Art 25 of
# Regulation (EU) 2024/1689.
ART25_ANCHORS: dict[str, str] = {
    "intended_purpose": "Reg(EU)2024/1689 Art 25(1)(b)",
    "performance": "Reg(EU)2024/1689 Art 25(1)(a) + Annex IV §2(b)",
    "training_data": "Reg(EU)2024/1689 Art 25(1)(a) + Art 10",
    "architecture": "Reg(EU)2024/1689 Art 25(1)(a)",
    "deployment_context": "Reg(EU)2024/1689 Art 25(1)(a)",
    "action": "Reg(EU)2024/1689 Art 25(1)(a)",
    "target": "Reg(EU)2024/1689 Art 25(1)(a) + Art 10",
    "temporal": "Reg(EU)2024/1689 Art 25(1)(a)",
    "outcome": "Reg(EU)2024/1689 Art 25(1)(a) + Annex IV §2(b)",
    "semantic": "Reg(EU)2024/1689 Art 25(1)(a) + Art 10",
}

# DriftSignal-superset of permitted ChangeDescriptor.dimension values.
ART25_VALID_DIMENSIONS: frozenset[str] = frozenset(ART25_ANCHORS.keys())
