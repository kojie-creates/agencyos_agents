# coding: utf-8
# WQ-UNI-3114
"""
runtime/compliance/eu_ai_act/art25_substantial_modification_schema.py

EU AI Act Article 25 substantial-modification schema definitions.

Frozen dataclasses + enums consumed by Art25SubstantialModificationEngine.
Mirrors art42_49_conformity_schema and art72_post_market_monitoring_schema
shape conventions.

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 25 — substantial
      modifications to high-risk AI systems.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Classification, gate response, engine state taxonomies (closed)
# ---------------------------------------------------------------------------

class Classification(str, Enum):
    """Outcome of the threshold scheme in plan §4."""
    NOT_SUBSTANTIAL = "NOT_SUBSTANTIAL"
    BORDERLINE = "BORDERLINE"
    SUBSTANTIAL = "SUBSTANTIAL"


class Band(str, Enum):
    """Per-dimension severity band derived from numeric severity."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class GateResponse(str, Enum):
    """Response selected when classification is SUBSTANTIAL."""
    BLOCK = "BLOCK"
    RE_ASSESS = "RE_ASSESS"
    NOTIFY_ONLY = "NOTIFY_ONLY"
    NONE = "NONE"


class EngineState(str, Enum):
    """Engine-level state recorded after a gate response."""
    STABLE = "STABLE"
    VOIDED = "VOIDED"
    RE_ASSESS_PENDING = "RE_ASSESS_PENDING"
    NOTIFIED = "NOTIFIED"


# ---------------------------------------------------------------------------
# ChangeDescriptor — DriftSignal-superset input contract
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ChangeDescriptor:
    """
    Caller-supplied descriptor of a candidate change.

    Field ordering and semantics mirror runtime.reflect.drift_detector.DriftSignal
    so 3114-C can map mechanically.

    Fields:
        change_id:      Caller-supplied stable id (non-empty).
        dimension:      One of ART25_VALID_DIMENSIONS (5 Art-25 dimensions
                        plus DriftSignal's 5 dimensions).
        severity:       Normalized severity in [0.0, 1.0].
        divergence:     Mirrors DriftSignal.divergence.
        baseline:       Opaque dict; mirrors DriftSignal.baseline.
        observed:       Opaque dict; mirrors DriftSignal.observed.
        evidence_refs:  Tuple of evidence reference ids.
        detected_at:    ISO8601 UTC timestamp string.
        prior_cert_id:  Optional Art 42-49 cert id this change voids.
    """
    change_id: str
    dimension: str
    severity: float
    divergence: float
    baseline: dict
    observed: dict
    evidence_refs: tuple[str, ...]
    detected_at: str
    prior_cert_id: Optional[str] = None


# ---------------------------------------------------------------------------
# SubstantialModificationThresholds — frozen, caller-overridable
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubstantialModificationThresholds:
    """
    Severity-band boundaries per dimension. Defaults match plan §4 table.

    A severity strictly less than `low_max` is LOW. A severity in
    [low_max, high_min) is MEDIUM. A severity >= high_min is HIGH.

    Defaults:
        low_max  = 0.40
        high_min = 0.75
    """
    low_max: float = 0.40
    high_min: float = 0.75


# ---------------------------------------------------------------------------
# SubstantialModificationDecision
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SubstantialModificationDecision:
    """
    Outcome record of one classify_change call.

    Fields:
        decision_id:     UUID4 hex.
        change_id:       From caller's ChangeDescriptor.
        classification:  Classification enum.
        dimension_bands: Sorted tuple of (dimension, band) pairs reflecting
                         the per-dimension band assignments. For a single
                         caller-supplied dimension this is length 1.
        severity_max:    Max severity across recorded dimensions.
        prior_cert_id:   Empty string if none (mirrors plan §5.1).
        decided_at:      ISO8601 UTC.
        entry_hash:      SHA-256 hex of the record (Art-72 precedent).
    """
    decision_id: str
    change_id: str
    classification: Classification
    dimension_bands: tuple[tuple[str, str], ...]
    severity_max: float
    prior_cert_id: str
    decided_at: str
    entry_hash: str = field(default="")


# ---------------------------------------------------------------------------
# ReclassificationRecord — gate response audit record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ReclassificationRecord:
    """
    Records the gate-response action taken in reaction to a SUBSTANTIAL
    classification, or a `mark_conformity_voided` ack.

    Fields:
        decision_id:       Back-link to SubstantialModificationDecision.
        response:          GateResponse value (or NONE for void-only acks).
        recorded_at:       ISO8601 UTC.
        grace_window_iso:  Caller-supplied grace deadline (empty if N/A).
        notify_targets:    Tuple of notification target ids (empty if N/A).
        superseded_by:     decision_id of the superseding record, if any.
        entry_hash:        SHA-256 hex of the record.
    """
    decision_id: str
    response: GateResponse
    recorded_at: str
    grace_window_iso: str
    notify_targets: tuple[str, ...]
    superseded_by: Optional[str] = None
    entry_hash: str = field(default="")


# ---------------------------------------------------------------------------
# Art25ReclassificationPackage — regulator-readable export
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art25ReclassificationPackage:
    """
    Regulator-readable snapshot of all active reclassifications.

    Fields:
        package_id:        UUID4 hex.
        provider_name:     Engine binding.
        system_id:         Engine binding.
        decisions:         Tuple of all SubstantialModificationDecision
                           records, in insertion order.
        active_records:    Tuple of all non-superseded ReclassificationRecord
                           entries.
        engine_state:      Current EngineState.
        generated_at:      ISO8601 UTC.
    """
    package_id: str
    provider_name: str
    system_id: str
    decisions: tuple[SubstantialModificationDecision, ...]
    active_records: tuple[ReclassificationRecord, ...]
    engine_state: EngineState
    generated_at: str
