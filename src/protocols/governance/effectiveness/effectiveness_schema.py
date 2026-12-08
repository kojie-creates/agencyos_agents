"""
Governance Effectiveness Schema — WQ-UNI-049.

Schema definitions for governance effectiveness validation.
Effectiveness data comes from validated governance observables,
not raw runtime traces.

Schema:
    ControlEffectivenessScore — aggregated effectiveness for a control
    EffectivenessEvaluation — per-evaluation record with evidence and gaps

Effectiveness score computation rules:
    - evidence_count >= 3 AND no gaps → score = 1.0
    - evidence_count >= 1 AND gaps present → score = 0.5
    - evidence_count == 0 → score = 0.0

Gap types:
    - "no_execution_evidence"
    - "control_superseded"
    - "authority_expired"
    - "scope_mismatch"
    - "external_grounding_missing"
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Final

SCHEMA_VERSION: Final[str] = "1.0.0"

VALID_GAP_TYPES: Final[tuple[str, ...]] = (
    "no_execution_evidence",
    "control_superseded",
    "authority_expired",
    "scope_mismatch",
    "external_grounding_missing",
)


@dataclass(frozen=True)
class ControlEffectivenessScore:
    """Aggregated effectiveness score for a single control."""

    control_id: str
    effectiveness_score: float  # 0.0 to 1.0
    evidence_count: int
    last_evaluated: str  # ISO8601
    gaps: list[str]


@dataclass(frozen=True)
class EffectivenessEvaluation:
    """Per-evaluation record for a control's effectiveness validation."""

    evaluation_id: str
    control_id: str
    score: float
    evidence: list[str]
    gaps: list[str]
    evaluated_at: str  # ISO8601
    evaluated_by: str  # "governance_validation_engine"


def compute_effectiveness_score(evidence_count: int, gaps: list[str]) -> float:
    """
    Compute effectiveness score from evidence count and gap list.

    Rules:
        - evidence_count >= 3 AND no gaps → 1.0
        - evidence_count >= 1 AND gaps present → 0.5
        - evidence_count == 0 → 0.0
    """
    if evidence_count == 0:
        return 0.0
    if evidence_count >= 3 and not gaps:
        return 1.0
    if evidence_count >= 1 and gaps:
        return 0.5
    # evidence_count >= 1 but no gaps (but < 3) — partial
    if gaps:
        return 0.5
    return 0.0


def validate_gap_type(gap: str) -> bool:
    """Return True if gap is a known valid gap type."""
    return gap in VALID_GAP_TYPES


def validate_gap_types(gaps: list[str]) -> list[str]:
    """Return list of invalid gaps found in the input list."""
    return [g for g in gaps if not validate_gap_type(g)]


def utc_now_iso() -> str:
    """Return current UTC time in ISO8601 format."""
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------- #
# Module-level constants for score thresholds
# --------------------------------------------------------------------------- #

SCORE_FULLY_EFFECTIVE: Final[float] = 1.0
SCORE_PARTIALLY_EFFECTIVE: Final[float] = 0.5
SCORE_INEFFECTIVE: Final[float] = 0.0

EVIDENCE_THRESHOLD_FULL: Final[int] = 3
EVIDENCE_THRESHOLD_PARTIAL: Final[int] = 1
