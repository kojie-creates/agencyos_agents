"""
WQ-UNI-3455 — NIST AI RMF Privacy Risk Register (Me2.10).

Implements the Me2.10 subcategory of the NIST AI Risk Management Framework
Measure function: a privacy risk register for AI systems with a soft bridge
into the GDPR Art 35 DPIA-required check.

NIST subcategory closed: Me2.10
UCL control / EVF instrument: nist-ai-rmf-privacy-v1
Regulatory basis: NIST AI RMF (2023), Measure subcategory Me2.10; GDPR Art 6,
Art 9, Art 35 referenced via read-only bridge.

The GDPR Art 35 module is imported softly. The bridge is read-only — no
writes are performed against GDPR module state.
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.gdpr.art35.triggers import (
        is_dpia_required,
        ProcessingActivity,
        DPIARequirementStatus,
    )
    _GDPR_ART35_AVAILABLE = True
except ImportError:
    _GDPR_ART35_AVAILABLE = False
    is_dpia_required = None  # type: ignore
    ProcessingActivity = None  # type: ignore
    DPIARequirementStatus = None  # type: ignore


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class PIICategory(str, enum.Enum):
    """Categories of personal information tracked by the privacy risk register."""
    NAME = "name"
    CONTACT = "contact"
    IDENTIFIER_GOV = "identifier_gov"
    BIOMETRIC = "biometric"
    HEALTH = "health"
    FINANCIAL = "financial"
    LOCATION = "location"
    BEHAVIORAL = "behavioral"
    SPECIAL_CATEGORY = "special_category"  # GDPR Art 9


class GDPRLegalBasis(str, enum.Enum):
    """GDPR Art 6(1) bases plus Art 9(2)(a) explicit consent for special category."""
    CONSENT = "consent"                                              # Art 6(1)(a)
    CONTRACT = "contract"                                            # Art 6(1)(b)
    LEGAL_OBLIGATION = "legal_obligation"                            # Art 6(1)(c)
    VITAL_INTEREST = "vital_interest"                                # Art 6(1)(d)
    PUBLIC_TASK = "public_task"                                      # Art 6(1)(e)
    LEGITIMATE_INTEREST = "legitimate_interest"                      # Art 6(1)(f)
    ART9_SPECIAL_CATEGORY_EXPLICIT_CONSENT = "art9_special_category_explicit_consent"  # Art 9(2)(a)


# ---------------------------------------------------------------------------
# Risk weights (deterministic)
# ---------------------------------------------------------------------------

_CATEGORY_WEIGHTS: dict[PIICategory, float] = {
    PIICategory.SPECIAL_CATEGORY: 0.4,
    PIICategory.BIOMETRIC: 0.25,
    PIICategory.HEALTH: 0.2,
    PIICategory.IDENTIFIER_GOV: 0.15,
    PIICategory.FINANCIAL: 0.1,
    PIICategory.LOCATION: 0.1,
    PIICategory.BEHAVIORAL: 0.05,
    PIICategory.CONTACT: 0.05,
    PIICategory.NAME: 0.0,
}

_CROSS_BORDER_INADEQUATE_BUMP: float = 0.2


# ---------------------------------------------------------------------------
# Local input type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TransferSpec:
    """A single cross-border data transfer description."""
    recipient_jurisdiction: str
    adequacy_decision: bool


# ---------------------------------------------------------------------------
# Privacy risk record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PrivacyRiskRecord:
    """
    Immutable record of a computed privacy risk for an AI system.

    Fields:
        system_id: Unique AI-system identifier.
        pii_categories: PII categories processed (tuple, deterministic order).
        cross_border_transfer: True if any transfer crosses borders.
        recipient_jurisdictions: Tuple of recipient jurisdiction strings.
        legal_basis: GDPR Art 6/Art 9 legal basis claimed.
        risk_score: Deterministic weighted score in [0.0, 1.0].
        dpia_ref: Opaque DPIA reference (set only when the soft GDPR Art 35
                  bridge indicates DPIA-required).
        computed_at: UTC tz-aware timestamp of computation.
    """
    system_id: str
    pii_categories: tuple[PIICategory, ...]
    cross_border_transfer: bool
    recipient_jurisdictions: tuple[str, ...]
    legal_basis: Optional[GDPRLegalBasis]
    risk_score: float
    dpia_ref: Optional[str]
    computed_at: datetime

    def __post_init__(self) -> None:
        if not (0.0 <= self.risk_score <= 1.0):
            raise ValueError(
                f"risk_score must be in [0.0, 1.0], got {self.risk_score}"
            )
        if self.computed_at.tzinfo is None:
            raise ValueError("computed_at must be UTC tz-aware")


# ---------------------------------------------------------------------------
# Core API
# ---------------------------------------------------------------------------

def _compute_score(
    pii_categories: tuple[PIICategory, ...],
    transfers: tuple[TransferSpec, ...],
) -> tuple[float, bool]:
    """Compute deterministic risk score and cross-border flag."""
    score = 0.0
    seen: set[PIICategory] = set()
    for cat in pii_categories:
        if cat in seen:
            continue
        seen.add(cat)
        score += _CATEGORY_WEIGHTS.get(cat, 0.0)

    cross_border = len(transfers) > 0
    inadequate_transfer = any(not t.adequacy_decision for t in transfers)
    if inadequate_transfer:
        score += _CROSS_BORDER_INADEQUATE_BUMP

    if score < 0.0:
        score = 0.0
    if score > 1.0:
        score = 1.0
    return score, cross_border


def _emit(
    writer: "ControlViolationWriter",
    rule_id: str,
    actor_id: str,
    detected_at_iso: str,
    incident_engine=None,
) -> None:
    """Emit a ControlViolationRecord via the writer (sibling pattern)."""
    if not _CONTROL_VIOLATION_AVAILABLE or writer is None:
        return
    record = ControlViolationRecord(
        control_id="Me2.10",
        rule_id=rule_id,
        actor_id=actor_id,
        violation_type="nist_rmf_privacy_violation",
        detected_at=detected_at_iso,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis=(
            "role_descriptions.md: Engineering §Owns — implementation; "
            "Me2.10 privacy register emission"
        ),
    )
    trace_id = f"privacy-violation-{uuid.uuid4().hex[:8]}"
    writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    if incident_engine is not None:
        canonical_incident_emit(violation=record, engine=incident_engine)


def _resolve_dpia_ref(
    system_id: str,
    pii_categories: tuple[PIICategory, ...],
    transfers: tuple[TransferSpec, ...],
) -> Optional[str]:
    """
    Read-only bridge into GDPR Art 35 trigger evaluation.

    Returns "art35:<system_id>" when DPIA is required; None otherwise or when
    the GDPR module is not importable.
    """
    if not _GDPR_ART35_AVAILABLE:
        return None

    cross_border = len(transfers) > 0
    inadequate = any(not t.adequacy_decision for t in transfers)
    transfer_adequacy = "inadequate" if (cross_border and inadequate) else (
        "adequate" if cross_border else None
    )

    activity = ProcessingActivity(
        processing_activity_id=system_id,
        data_categories=tuple(c.value for c in pii_categories),
        processing_operations=tuple(),
        is_systematic_monitoring=False,
        is_large_scale=False,
        involves_profiling=False,
        profiling_legal_significant_effect=False,
        uses_invisible_processing=False,
        involves_cross_border_transfer=cross_border,
        transfer_adequacy=transfer_adequacy,
        vulnerable_subjects=tuple(),
        purpose="nist_me210_privacy_register",
    )

    result = is_dpia_required(activity)
    if result.status == DPIARequirementStatus.REQUIRED:
        return f"art35:{system_id}"
    return None


def compute_privacy_risk(
    system_id: str,
    pii_inventory: Iterable[PIICategory],
    transfers: Iterable[TransferSpec],
    legal_basis: Optional[GDPRLegalBasis],
    *,
    threshold: float = 0.7,
    violation_writer: Optional["ControlViolationWriter"] = None,
    incident_engine=None,
) -> PrivacyRiskRecord:
    """
    Compute a deterministic privacy-risk record for an AI system under
    NIST AI RMF Me2.10.

    Args:
        system_id: Unique AI-system identifier.
        pii_inventory: PII categories the system processes.
        transfers: Cross-border transfer descriptions (may be empty).
        legal_basis: GDPR Art 6/Art 9 basis claimed (may be None).
        threshold: Risk-score threshold for violation emission (default 0.7).
        violation_writer: Optional ControlViolationWriter for violation emit.
        incident_engine: Optional incident engine for canonical promotion.

    Returns:
        A PrivacyRiskRecord with computed score and optional DPIA reference.
    """
    pii_tuple: tuple[PIICategory, ...] = tuple(pii_inventory)
    transfers_tuple: tuple[TransferSpec, ...] = tuple(transfers)

    risk_score, cross_border = _compute_score(pii_tuple, transfers_tuple)
    recipient_jurisdictions = tuple(
        t.recipient_jurisdiction for t in transfers_tuple
    )

    dpia_ref = _resolve_dpia_ref(system_id, pii_tuple, transfers_tuple)
    computed_at = datetime.now(timezone.utc)

    record = PrivacyRiskRecord(
        system_id=system_id,
        pii_categories=pii_tuple,
        cross_border_transfer=cross_border,
        recipient_jurisdictions=recipient_jurisdictions,
        legal_basis=legal_basis,
        risk_score=risk_score,
        dpia_ref=dpia_ref,
        computed_at=computed_at,
    )

    detected_at_iso = computed_at.isoformat()

    # Violation (a): cross-border transfer without legal basis
    if cross_border and legal_basis is None:
        _emit(
            violation_writer,
            rule_id="NIST_ME210_CROSS_BORDER_NO_BASIS",
            actor_id=system_id,
            detected_at_iso=detected_at_iso,
            incident_engine=incident_engine,
        )

    # Violation (b): special-category PII without explicit consent
    if (
        PIICategory.SPECIAL_CATEGORY in pii_tuple
        and legal_basis != GDPRLegalBasis.ART9_SPECIAL_CATEGORY_EXPLICIT_CONSENT
    ):
        _emit(
            violation_writer,
            rule_id="NIST_ME210_SPECIAL_CATEGORY_NO_EXPLICIT_CONSENT",
            actor_id=system_id,
            detected_at_iso=detected_at_iso,
            incident_engine=incident_engine,
        )

    # Violation (c): risk_score above threshold
    if risk_score > threshold:
        _emit(
            violation_writer,
            rule_id="NIST_ME210_RISK_THRESHOLD_EXCEEDED",
            actor_id=system_id,
            detected_at_iso=detected_at_iso,
            incident_engine=incident_engine,
        )

    return record
