# coding: utf-8
# WQ-UNI-328
"""
runtime/compliance/eu_ai_act/art5_prohibited_practices_schema.py -- WQ-UNI-328

EU AI Act Article 5 Prohibited Practices — Schema Definitions.

Dataclasses for Art 5 prohibited AI practices enforcement results.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 5 (prohibited practices)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Article 5 Prohibition Reference
# ---------------------------------------------------------------------------

class Art5Prohibition(str, Enum):
    """
    Closed taxonomy of Article 5 prohibited AI practices.

    Values:
        SUBLIMINAL_MANIPULATIVE    -- Art 5(1)(a): subliminal or manipulative techniques
        VULNERABILITY_EXPLOITATION -- Art 5(1)(b): exploitation of vulnerabilities
        BIOMETRIC_CATEGORISATION   -- Art 5(1)(c): biometric categorisation for sensitive categories
        SOCIAL_SCORING             -- Art 5(1)(d): social scoring by public authorities
        RISK_ASSESSMENT_PROFILING   -- Art 5(1)(e): risk assessment for criminal offences based on profiling
        EMOTION_RECOGNITION_WORK_ED -- Art 5(1)(f): emotion recognition in workplace/education
        REALTIME_BIOMETRIC_ID       -- Art 5(1)(g): real-time remote biometric identification in public spaces
    """
    SUBLIMINAL_MANIPULATIVE = "art5_1_a"
    VULNERABILITY_EXPLOITATION = "art5_1_b"
    BIOMETRIC_CATEGORISATION = "art5_1_c"
    SOCIAL_SCORING = "art5_1_d"
    RISK_ASSESSMENT_PROFILING = "art5_1_e"
    EMOTION_RECOGNITION_WORK_ED = "art5_1_f"
    REALTIME_BIOMETRIC_ID = "art5_1_g"


# ---------------------------------------------------------------------------
# Art 5 Violation Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art5ViolationRecord:
    """
    Immutable record of an EU AI Act Article 5 prohibited practice detection.

    Fields:
        system_id:            Unique identifier of the AI system assessed.
        prohibition:          The specific Art 5 prohibition that applies.
        prohibition_label:    Human-readable label for the prohibition.
        use_case_descriptor:  The assessed use-case description.
        evaluated_at:         ISO8601 UTC timestamp of the evaluation.
        is_blocked:           True — Art 5 violations are always blocked.

    Admissibility rules:
        - prohibition is required and must be from Art5Prohibition enum
        - evaluated_at must be ISO8601 UTC
        - is_blocked is always True for Art 5 violations
    """
    system_id: str
    prohibition: Art5Prohibition
    prohibition_label: str
    use_case_descriptor: str
    evaluated_at: str
    is_blocked: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.prohibition, Art5Prohibition):
            raise ValueError(
                f"prohibition must be Art5Prohibition enum value, got {self.prohibition!r}"
            )

    @property
    def violation_id(self) -> str:
        """Prefix for ControlViolationRecord rule_id field."""
        return f"EU-AI-ACT-ART5-{self.prohibition.value.upper()}"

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
# Art 5 Check Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art5CheckResult:
    """
    Result of an Article 5 prohibited practices check.

    Fields:
        system_id:            Unique identifier of the AI system assessed.
        prohibited:           True if the system falls under an Art 5 prohibition.
        prohibition:         The specific Art 5 prohibition (if prohibited), else None.
        prohibition_label:    Human-readable label for the prohibition (if prohibited), else None.
        evaluated_at:         ISO8601 UTC timestamp of the evaluation.

    Admissibility rules:
        - prohibited=True implies prohibition is not None
        - prohibited=False implies prohibition is None
    """
    system_id: str
    prohibited: bool
    prohibition: Optional[Art5Prohibition]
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
    ) -> Art5ViolationRecord:
        """Convert to Art5ViolationRecord. Only valid when prohibited=True."""
        if not self.prohibited:
            raise ValueError(
                "Cannot create violation record when prohibited=False"
            )
        return Art5ViolationRecord(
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
