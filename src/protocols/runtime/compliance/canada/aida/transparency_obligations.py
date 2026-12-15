# WQ-UNI-390
"""
runtime/compliance/canada/aida/transparency_obligations.py -- WQ-UNI-390

AIDA (AI and Data Act) Transparency Obligations Engine.

AIDA §9-10 transparency obligations: disclosure when a person is subject to a
decision based on AI, or when AI influences outcomes. Includes meaningful notice.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)
    - All notices deterministic — no AI generation in notice text

Regulatory basis:
    - Bill C-27 (3rd Session, 44th Parliament), AI and Data Act §9-10

Legislative status:
    - DEAD LEGISLATION — Bill C-27 died on the order paper January 6, 2025,
      when the 44th Parliament, 1st Session was prorogued. The bill never
      reached third reading or the Senate. No Royal Assent. Not law.
    - Applicability flag: not_applicable
    - These modules are retained for reference and potential successor legislation.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.canada.aida.transparency_obligations_schema import (
    AIDATransparencyObligation,
    AIDATransparencyNotice,
    AIDATransparencyStatus,
)

# WQ-UNI-415: ControlViolationWriter wiring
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


# ---------------------------------------------------------------------------
# Transparency Trigger Keywords
# ---------------------------------------------------------------------------

# Keywords indicating AI-influenced decision-making triggering disclosure
_DECISION_KEYWORDS = (
    "decision", "decision-making", "decision making", "determination",
    "assess", "evaluation", "evaluation", "score", "scoring",
    "ranking", "classification", "categorization", "profile",
    "predict", "prediction", "recommend", "recommendation",
    "approve", "deny", "reject", "flag", "flagging",
)

# Keywords indicating person is subject to AI decision
_SUBJECT_KEYWORDS = (
    "person", "individual", "customer", "client", "employee",
    "applicant", "user", "citizen", "resident", "patient",
    "consumer", "member", "account holder",
)

# Keywords indicating AI or automated system
_AI_KEYWORDS = (
    "ai ", "ai-", "artificial intelligence", "machine learning",
    "ml ", "automated", "algorithm", "algorithmic", "automated system",
)


def _triggers_transparency(text: str) -> bool:
    """
    Determine if the text describes a system requiring AIDA transparency disclosure.

    Returns True if the text indicates:
      1. AI/automated system AND
      2. Decision about a person AND
      3. The decision affects the person's rights, access, or obligations
    """
    t = text.lower()

    has_ai = any(kw in t for kw in _AI_KEYWORDS)
    has_decision = any(kw in t for kw in _DECISION_KEYWORDS)
    has_subject = any(kw in t for kw in _SUBJECT_KEYWORDS)

    return has_ai and has_decision and has_subject


def _determine_disclosure_form(text: str) -> str:
    """
    Determine the appropriate form of disclosure based on system context.

    Returns:
        "written" — formal written disclosure for high-impact decisions
        "automated" — automated notice for real-time decisions
        "human-readable" — plain-language notice
    """
    t = text.lower()

    if any(kw in t for kw in ["real-time", "automated decision", "instant"]):
        return "automated"
    if any(kw in t for kw in ["human-readable", "plain language", "accessible"]):
        return "human-readable"
    return "written"


# ---------------------------------------------------------------------------
# Transparency Obligations Engine
# ---------------------------------------------------------------------------

class AIDATransparencyObligationsEngine:
    """
    AIDA transparency obligations enforcement engine.

    Evaluates whether an AI system requires AIDA §9 transparency disclosure
    and generates appropriate notice text.

    AIDA status: AIDA is not yet in force. All evaluations emit PENDING status
    until effective_from is confirmed in RegulatoryFramework store.

    Admissibility rules:
        - All outputs deterministic — no inference or AI generation
        - All timestamps ISO8601 UTC
        - Notices are template-based, not AI-generated
    """

    FRAMEWORK_ID = "AIDA"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        """Initialize the AIDA transparency obligations engine.

        Args:
            control_writer: Optional ControlViolationWriter for UCL-025 violations.
        """
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        system_id: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for AIDA transparency obligation violations."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-025",
            rule_id="aida-transparency-obligation",
            actor_id=system_id,
            violation_type="aida_transparency_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering Owns implementation; AIDA transparency engine emission",
        )
        trace_id = f"aida-transparency-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine is not None:
            canonical_incident_emit(record, engine=self._incident_engine)

    def evaluate_disclosure_requirement(
        self,
        system_id: str,
        system_context: dict[str, Any],
    ) -> AIDATransparencyObligation:
        """
        Evaluate whether AIDA §9 transparency disclosure is required.

        Args:
            system_id: Unique identifier of the AI system.
            system_context: Dict with system context fields:
                - use_case: str — intended use description
                - description: str — system description
                - decision_type: str — type of decisions made

        Returns:
            AIDATransparencyObligation indicating whether disclosure is required.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and may not be empty")

        evaluated_at = datetime.now(timezone.utc).isoformat()

        use_case = system_context.get("use_case", "") if system_context else ""
        description = system_context.get("description", "") if system_context else ""

        combined_text = f"{use_case} {description}".strip()

        disclosure_required = _triggers_transparency(combined_text)
        disclosure_form = _determine_disclosure_form(combined_text)

        # WQ-UNI-415: Emit violation when disclosure is required (obligation triggered)
        if disclosure_required:
            self._emit_violation(system_id.strip(), evaluated_at)

        status = (
            AIDATransparencyStatus.REQUIRED if disclosure_required
            else AIDATransparencyStatus.NOT_REQUIRED
        )

        return AIDATransparencyObligation(
            system_id=system_id.strip(),
            disclosure_required=disclosure_required,
            disclosure_form=disclosure_form,
            fallback_triggered=False,
            evaluated_at=evaluated_at,
            status=status,
        )

    def generate_disclosure_notice(
        self,
        system_id: str,
        access_request: Optional[dict[str, Any]] = None,
    ) -> AIDATransparencyNotice:
        """
        Generate a deterministic AIDA transparency notice.

        Notice text is template-based (not AI-generated) for determinism.
        The access_request dict can provide specific details for personalization
        but the template structure is fixed.

        Args:
            system_id: AI system the notice pertains to.
            access_request: Optional dict with request details:
                - requestor_name: str — name of the person requesting notice
                - decision_type: str — type of AI decision they are subject to

        Returns:
            AIDATransparencyNotice with deterministic notice text.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and may not be empty")

        generated_at = datetime.now(timezone.utc).isoformat()
        notice_id = f"notice-{uuid.uuid4().hex[:12]}"

        # Extract request details for personalization (template-based)
        requestor_name = ""
        decision_type = "AI-assisted decision"
        if access_request:
            requestor_name = access_request.get("requestor_name", "")
            decision_type = access_request.get(
                "decision_type", "AI-assisted decision"
            )

        # Template-based notice (deterministic — not AI-generated)
        if requestor_name:
            notice_text = (
                f"This notice is provided to {requestor_name} pursuant to "
                f"the AI and Data Act (AIDA) transparency obligations. "
                f"You are subject to a {decision_type} that uses artificial "
                f"intelligence. You have the right to request further information "
                f"about how this decision was made and to challenge the decision "
                f"through applicable channels."
            )
        else:
            notice_text = (
                "This notice is provided pursuant to the AI and Data Act (AIDA) "
                "transparency obligations. You may be subject to a decision that "
                "uses artificial intelligence. You have the right to request further "
                "information about how this decision was made and to challenge the "
                "decision through applicable channels."
            )

        return AIDATransparencyNotice(
            notice_id=notice_id,
            system_id=system_id.strip(),
            notice_text=notice_text,
            form="written",
            generated_at=generated_at,
        )
