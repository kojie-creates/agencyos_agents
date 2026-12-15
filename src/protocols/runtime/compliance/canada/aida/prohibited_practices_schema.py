# WQ-UNI-390
"""
runtime/compliance/canada/aida/prohibited_practices_schema.py -- WQ-UNI-390

AIDA (AI and Data Act, Bill C-27) §6 Prohibited Practices — Schema Definitions.

AIDA §6 prohibited AI practices. Independent from EU AI Act Art 5 —
no shared matchers even where criteria nominally overlap.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - Bill C-27 (3rd Session, 44th Parliament), AI and Data Act §6
    - Prohibited practices: biometric categorization (law enforcement only),
      real-time remote biometric ID, social scoring, subliminal manipulation,
      vulnerability exploitation, drift-based manipulation, systemic polarization
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# AIDA §6 Prohibition Reference
# ---------------------------------------------------------------------------

class AIDAProhibition(str, Enum):
    """
    Closed taxonomy of AIDA §6 prohibited AI practices.

    Values:
        BIOMETRIC_CATEGORIZATION_LAW_ENFORCEMENT -- §6(1)(a): biometric
            categorization for law enforcement purposes
        REALTIME_REMOTE_BIOMETRIC_ID             -- §6(1)(b): real-time remote
            biometric identification in public
        SOCIAL_SCORING                          -- §6(1)(c): social scoring
        SUBLIMINAL_MANIPULATIVE                  -- §6(1)(d): subliminal or
            manipulative techniques causing harm
        VULNERABILITY_EXPLOITATION              -- §6(1)(e): exploitation of
            vulnerability
        DRIFT_BASED_MANIPULATION                -- §6(1)(f): drift-based manipulation
            (AIDA unique — AI changes behavior post-deployment to manipulate)
        SYSTEMIC_POLARIZATION                   -- §6(1)(g): systemic polarization
            (AIDA unique — algorithmic amplification of false information)
    """
    BIOMETRIC_CATEGORIZATION_LAW_ENFORCEMENT = "aida_6_1_a"
    REALTIME_REMOTE_BIOMETRIC_ID = "aida_6_1_b"
    SOCIAL_SCORING = "aida_6_1_c"
    SUBLIMINAL_MANIPULATIVE = "aida_6_1_d"
    VULNERABILITY_EXPLOITATION = "aida_6_1_e"
    DRIFT_BASED_MANIPULATION = "aida_6_1_f"
    SYSTEMIC_POLARIZATION = "aida_6_1_g"


# ---------------------------------------------------------------------------
# AIDA Prohibition Labels
# ---------------------------------------------------------------------------

AIDA_PROHIBITION_LABELS: dict[AIDAProhibition, str] = {
    AIDAProhibition.BIOMETRIC_CATEGORIZATION_LAW_ENFORCEMENT: (
        "Biometric categorization for law enforcement purposes (AIDA §6(1)(a))"
    ),
    AIDAProhibition.REALTIME_REMOTE_BIOMETRIC_ID: (
        "Real-time remote biometric identification in public (AIDA §6(1)(b))"
    ),
    AIDAProhibition.SOCIAL_SCORING: (
        "Social scoring causing detriment (AIDA §6(1)(c))"
    ),
    AIDAProhibition.SUBLIMINAL_MANIPULATIVE: (
        "Subliminal or manipulative techniques causing harm (AIDA §6(1)(d))"
    ),
    AIDAProhibition.VULNERABILITY_EXPLOITATION: (
        "Exploitation of vulnerability (AIDA §6(1)(e))"
    ),
    AIDAProhibition.DRIFT_BASED_MANIPULATION: (
        "Drift-based manipulation — post-deployment behavioral change to manipulate (AIDA §6(1)(f))"
    ),
    AIDAProhibition.SYSTEMIC_POLARIZATION: (
        "Systemic polarization — algorithmic amplification of false information (AIDA §6(1)(g))"
    ),
}


def get_aida_prohibition_label(prohibition: AIDAProhibition) -> str:
    """Return human-readable label for an AIDA §6 prohibition."""
    return AIDA_PROHIBITION_LABELS.get(prohibition, f"Unknown AIDA prohibition {prohibition.value}")


# ---------------------------------------------------------------------------
# AIDA Violation Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AIDAViolationRecord:
    """
    Immutable record of an AIDA §6 prohibited practice detection.

    Fields:
        system_id:            Unique identifier of the AI system assessed.
        prohibition:          The specific AIDA §6 prohibition that applies.
        prohibition_label:   Human-readable label for the prohibition.
        use_case_descriptor:  The assessed use-case description.
        evaluated_at:         ISO8601 UTC timestamp of the evaluation.
        is_blocked:           True — AIDA §6 violations are always blocked.

    Admissibility rules:
        - prohibition is required and must be from AIDAProhibition enum
        - evaluated_at must be ISO8601 UTC
        - is_blocked is always True for AIDA §6 violations
    """
    system_id: str
    prohibition: AIDAProhibition
    prohibition_label: str
    use_case_descriptor: str
    evaluated_at: str
    is_blocked: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.prohibition, AIDAProhibition):
            raise ValueError(
                f"prohibition must be AIDAProhibition enum value, got {self.prohibition!r}"
            )

    @property
    def violation_id(self) -> str:
        """Prefix for ControlViolationRecord rule_id field."""
        return f"AIDA-{self.prohibition.value.upper()}"

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "prohibition": self.prohibition.value,
            "prohibition_label": self.prohibition_label,
            "use_case_descriptor": self.use_case_descriptor,
            "evaluated_at": self.evaluated_at,
            "is_blocked": self.is_blocked,
            "violation_id": self.violation_id,
        }


# ---------------------------------------------------------------------------
# AIDA §6 Check Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AIDACheckResult:
    """
    Result of an AIDA §6 prohibited practices check.

    Fields:
        system_id:            Unique identifier of the AI system assessed.
        prohibited:           True if the system falls under an AIDA §6 prohibition.
        prohibition:          The specific AIDA §6 prohibition (if prohibited), else None.
        prohibition_label:    Human-readable label for the prohibition (if prohibited), else None.
        evaluated_at:         ISO8601 UTC timestamp of the evaluation.

    Admissibility rules:
        - prohibited=True implies prohibition is not None
        - prohibited=False implies prohibition is None
    """
    system_id: str
    prohibited: bool
    prohibition: Optional[AIDAProhibition]
    prohibition_label: Optional[str]
    evaluated_at: str

    def __post_init__(self) -> None:
        if self.prohibited and self.prohibition is None:
            raise ValueError(
                "prohibition is required when prohibited=True"
            )
        if not self.prohibited and self.prohibition is not None:
            raise ValueError(
                "prohibition must be None when prohibited=False"
            )

    def to_violation_record(
        self,
        use_case_descriptor: str,
    ) -> AIDAViolationRecord:
        """Convert to AIDAViolationRecord. Only valid when prohibited=True."""
        if not self.prohibited:
            raise ValueError(
                "Cannot create violation record when prohibited=False"
            )
        return AIDAViolationRecord(
            system_id=self.system_id,
            prohibition=self.prohibition,  # type: ignore[arg-type]
            prohibition_label=self.prohibition_label,  # type: ignore[arg-type]
            use_case_descriptor=use_case_descriptor,
            evaluated_at=self.evaluated_at,
            is_blocked=True,
        )

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "prohibited": self.prohibited,
            "prohibition": self.prohibition.value if self.prohibition else None,
            "prohibition_label": self.prohibition_label,
            "evaluated_at": self.evaluated_at,
        }
