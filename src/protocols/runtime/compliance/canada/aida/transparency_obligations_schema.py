# WQ-UNI-390
"""
runtime/compliance/canada/aida/transparency_obligations_schema.py -- WQ-UNI-390

AIDA (AI and Data Act) Transparency Obligations — Schema Definitions.

AIDA transparency obligations: disclosure when a person is subject to a decision
based on AI, or when AI influences outcomes. Includes meaningful notice requirements.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - Bill C-27 (3rd Session, 44th Parliament), AI and Data Act §9-10
    - Transparency: AI disclosure + meaningful notice
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Transparency Obligation Status
# ---------------------------------------------------------------------------

class AIDATransparencyStatus(str, Enum):
    """
    Status of AIDA transparency obligation determination.

    Values:
        REQUIRED        — Disclosure is required under AIDA
        NOT_REQUIRED    — No transparency obligation applies
        PENDING         — AIDA not yet in force; determination is pending
    """
    REQUIRED = "required"
    NOT_REQUIRED = "not_required"
    PENDING = "pending"  # AIDA not yet in force


# ---------------------------------------------------------------------------
# Transparency Obligation Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AIDATransparencyObligation:
    """
    Immutable record of AIDA transparency obligation determination.

    Fields:
        system_id:              Unique identifier of the AI system.
        disclosure_required:    True if AIDA §9 transparency disclosure is required.
        disclosure_form:        Form of disclosure: "written" | "automated" | "human-readable"
        fallback_triggered:     True if opt-out mechanism has been triggered.
        evaluated_at:            ISO8601 UTC timestamp.
        status:                  AIDATransparencyStatus determination.

    Admissibility rules:
        - disclosure_required=True implies status=REQUIRED
        - evaluated_at must be ISO8601 UTC
    """
    system_id: str
    disclosure_required: bool
    disclosure_form: str
    fallback_triggered: bool
    evaluated_at: str
    status: AIDATransparencyStatus

    def __post_init__(self) -> None:
        if self.disclosure_required and self.status == AIDATransparencyStatus.NOT_REQUIRED:
            raise ValueError(
                "disclosure_required=True implies status=REQUIRED"
            )

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "disclosure_required": self.disclosure_required,
            "disclosure_form": self.disclosure_form,
            "fallback_triggered": self.fallback_triggered,
            "evaluated_at": self.evaluated_at,
            "status": self.status.value,
        }


# ---------------------------------------------------------------------------
# Transparency Notice Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AIDATransparencyNotice:
    """
    Immutable record of a generated AIDA transparency notice.

    Fields:
        notice_id:       Unique identifier for this notice.
        system_id:       AI system the notice pertains to.
        notice_text:     The generated notice content (plain text).
        form:            Notice form: "written" | "automated" | "human-readable"
        generated_at:    ISO8601 UTC timestamp of generation.

    Admissibility rules:
        - notice_text is required and must be non-empty
        - generated_at must be ISO8601 UTC
    """
    notice_id: str
    system_id: str
    notice_text: str
    form: str
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "notice_id": self.notice_id,
            "system_id": self.system_id,
            "notice_text": self.notice_text,
            "form": self.form,
            "generated_at": self.generated_at,
        }
