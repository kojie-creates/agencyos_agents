"""
WQ-UNI-440 / WQ-UNI-467 — EU AI Act Art 52 / Art 50 Transparency Labeling.

Implements transparency disclosure evaluation for AI systems covered by
Article 52 (now Article 50 in the final Regulation (EU) 2024/1689). Article 50
requires providers of certain AI systems — including interactive AI, emotion
recognition, biometric categorisation, deep-fake content generators, and
AI-generated public-interest text — to ensure that natural persons interacting
with those systems are informed of their nature.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. system_type must be one of the valid Art 50 categories; unknown types
     are rejected with a ValueError.
  3. ComplianceResult is immutable (frozen dataclass).
  4. Violation path calls control_writer.write() when writer is provided;
     writer=None is a valid no-op configuration.
  5. No speculative language in reason fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter, canonical_incident_emit

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

_VALID_SYSTEM_TYPES = frozenset(
    {
        "emotion_recognition",
        "biometric_categorisation",
        "deep_fake",
        "interactive_ai",
        "ai_public_interest_text",
    }
)

_REASONS: dict[str, str] = {
    "emotion_recognition": (
        "EU AI Act Art 52(1): Emotion recognition system deployed without "
        "required disclosure to natural persons."
    ),
    "biometric_categorisation": (
        "EU AI Act Art 52(2): Biometric categorisation system deployed without "
        "required disclosure to natural persons."
    ),
    "deep_fake": (
        "EU AI Act Art 52(3): Deep-fake content generated without required "
        "disclosure that content is artificially generated or manipulated."
    ),
    "interactive_ai": (
        "EU AI Act Art 50(1): AI system intended to interact with natural "
        "persons deployed without required disclosure that the interaction "
        "is with an AI system."
    ),
    "ai_public_interest_text": (
        "EU AI Act Art 50(4): AI-generated text published on public-interest "
        "matters without required disclosure that the text was artificially "
        "generated."
    ),
}


@dataclass(frozen=True)
class ComplianceResult:
    """
    Immutable result of an Art 52 transparency evaluation.

    Fields:
        compliant — True if disclosure requirement is satisfied.
        reason    — Human-readable explanation; empty string when compliant.
    """

    compliant: bool
    reason: str = ""


class Art52TransparencyEngine:
    """
    Evaluates Article 52 / Article 50 transparency disclosure requirements.

    Covers five system categories:
      - emotion_recognition         (Art 52(1) / Art 50(2))
      - biometric_categorisation    (Art 52(2) / Art 50(2))
      - deep_fake                   (Art 52(3) / Art 50(3))
      - interactive_ai              (Art 50(1))
      - ai_public_interest_text     (Art 50(4))

    Constructor args:
        control_writer — optional ControlViolationWriter; when provided,
                         violations are written to the immutable event log.
                         Passing None is valid (no-op on violation).

    Usage::

        engine = Art52TransparencyEngine()
        result = engine.evaluate("deep_fake", disclosure_provided=False)
        assert not result.compliant
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def evaluate(
        self,
        system_type: str,
        disclosure_provided: bool,
    ) -> ComplianceResult:
        """
        Evaluate Art 52 transparency compliance for a given system type.

        Args:
            system_type         — one of: "emotion_recognition",
                                  "biometric_categorisation", "deep_fake",
                                  "interactive_ai", "ai_public_interest_text"
            disclosure_provided — True if the required disclosure was made
                                  to natural persons before/during interaction.

        Returns:
            ComplianceResult(compliant=True) if disclosure_provided is True.
            ComplianceResult(compliant=False, reason=...) if disclosure absent.

        Raises:
            ValueError if system_type is not one of the valid categories.
        """
        if system_type not in _VALID_SYSTEM_TYPES:
            raise ValueError(
                f"Unknown system_type '{system_type}'. "
                f"Valid values: {sorted(_VALID_SYSTEM_TYPES)}"
            )

        if disclosure_provided:
            return ComplianceResult(compliant=True)

        reason = _REASONS[system_type]
        self._emit_violation(system_type=system_type, reason=reason)
        return ComplianceResult(compliant=False, reason=reason)

    def _emit_violation(self, system_type: str, reason: str) -> None:
        """Write a ControlViolationRecord when writer is configured."""
        if self._control_writer is None:
            return

        try:
            from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord, canonical_incident_emit
        except ImportError:
            return

        import uuid

        record = ControlViolationRecord(
            control_id="EU-AI-ACT-ART52",
            rule_id=f"art52-transparency-{system_type}",
            actor_id=system_type,
            violation_type="transparency_disclosure_absent",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns EU AI Act Art 52 "
                "transparency disclosure implementation; violation fires when "
                "disclosure_provided=False for a covered system type."
            ),
        )
        trace_id = f"art52-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)
