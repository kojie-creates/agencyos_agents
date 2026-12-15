"""
runtime/user_class/schema.py -- WQ-UNI-054

Schema types for the User Class Sensitivity Engine.

Design decisions:
- UserClass is a str Enum so values serialise cleanly to event payloads and
  governance audit records.
- UNKNOWN is not a valid classification outcome — it is a sentinel used only
  to represent an unresolved input state before classification. Any path that
  would produce UNKNOWN as a final output must raise UserClassificationError
  instead. Unknown class is a failure state, not a default.
- UserClassification is frozen: once produced it is immutable and safe to
  pass across module boundaries without defensive copying.
- classified_at carries an ISO 8601 UTC timestamp so downstream consumers can
  detect and reject stale classifications.
- basis records the field(s) from the input that drove the classification,
  supporting full input-to-output traceability.
- confidence is a float in [0.0, 1.0]; the engine requires confidence == 1.0
  for deterministic outputs. Sub-1.0 values are only emitted by callers that
  explicitly bypass determinism guarantees (not this engine).
- UserClassificationError is raised whenever the engine cannot produce a
  deterministic, fully-validated classification. It carries a reason string
  and the subject_id so callers can log a complete failure record.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class UserClass(str, Enum):
    """
    Sensitivity tier for a classified user.

    Tiers:
      STANDARD      -- General user; baseline governance controls apply.
      MINOR         -- User is under 18; heightened protections apply.
      VULNERABLE    -- User belongs to a declared vulnerable population
                       (e.g. mental health, addiction support context);
                       heightened protections apply.
      ENTERPRISE    -- Organisational / B2B user; governance controls are
                       adjusted for enterprise use-case expectations.
    """

    STANDARD = "standard"
    MINOR = "minor"
    VULNERABLE = "vulnerable"
    ENTERPRISE = "enterprise"


@dataclass(frozen=True)
class UserClassification:
    """
    Immutable record of a completed user classification.

    Fields:
      subject_id    -- Canonical identifier of the classified user (user_id).
      user_class    -- The UserClass assigned to this subject.
      classified_at -- ISO 8601 UTC timestamp of classification.
      basis         -- Human-readable description of the input field(s) that
                       drove the classification (for traceability).
      confidence    -- Float in [0.0, 1.0]. This engine always emits 1.0.
                       Sub-1.0 values signal a non-deterministic result and
                       must be treated as a failure by strict callers.
    """

    subject_id: str
    user_class: UserClass
    classified_at: str
    basis: str
    confidence: float

    def to_dict(self) -> dict:
        return {
            "subject_id": self.subject_id,
            "user_class": self.user_class.value,
            "classified_at": self.classified_at,
            "basis": self.basis,
            "confidence": self.confidence,
        }


class UserClassificationError(Exception):
    """
    Raised when the engine cannot produce a deterministic, fully-validated
    user classification.

    This occurs when:
      - Required input fields are missing or None.
      - Input values are ambiguous (match more than one tier with equal weight).
      - Input values are unverifiable (fail schema contract checks).
      - The subject_id itself is absent or empty.

    Attributes:
      subject_id  -- The identifier of the subject that failed classification,
                     or the empty string if subject_id itself was absent.
      reason      -- Machine-readable reason code (see REASON_* constants).
      detail      -- Human-readable explanation for logging.
    """

    REASON_MISSING_SUBJECT = "missing_subject_id"
    REASON_MISSING_INPUT = "missing_required_input"
    REASON_AMBIGUOUS_CLASS = "ambiguous_classification"
    REASON_UNVERIFIABLE_INPUT = "unverifiable_input"
    REASON_CONFLICTING_SIGNALS = "conflicting_classification_signals"

    def __init__(self, subject_id: str, reason: str, detail: str) -> None:
        self.subject_id = subject_id
        self.reason = reason
        self.detail = detail
        super().__init__(
            f"UserClassificationError [{reason}] subject='{subject_id}': {detail}"
        )
