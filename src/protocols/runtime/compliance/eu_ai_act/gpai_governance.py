"""
WQ-UNI-441 — GPAI Arts 50–54 Governance Framework.

Implements governance evaluation for General-Purpose AI (GPAI) models under
Articles 50–54 of Regulation (EU) 2024/1689 (EU AI Act). Providers of GPAI
models must maintain model cards and incident reports meeting minimum field
requirements defined in this module.

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs (no inference).
  2. Required fields are enumerated as frozensets — no implicit assumptions
     about optional fields.
  3. ComplianceResult is imported from art52_transparency (same ticket family,
     same result contract).
  4. Violation path calls control_writer.write() when writer is provided;
     writer=None is a valid no-op configuration.
  5. No speculative language in reason fields.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING

from src.protocols.runtime.compliance.eu_ai_act.art52_transparency import ComplianceResult

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter, canonical_incident_emit

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore

_MODEL_CARD_REQUIRED_FIELDS = frozenset(
    {"model_name", "training_data_summary", "copyright_policy", "capability_description"}
)

_INCIDENT_REPORT_REQUIRED_FIELDS = frozenset(
    {"incident_id", "severity", "description", "reported_at"}
)


class GPAIGovernanceEngine:
    """
    Evaluates GPAI model card and incident report compliance under Arts 50–54.

    Constructor args:
        control_writer — optional ControlViolationWriter; violations are written
                         to the immutable event log when provided. None is valid.

    Usage::

        engine = GPAIGovernanceEngine()
        result = engine.evaluate_model_card("model-x", {"model_name": "X", ...})
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    # ------------------------------------------------------------------
    # Public evaluation methods
    # ------------------------------------------------------------------

    def evaluate_model_card(
        self, model_id: str, card: dict
    ) -> ComplianceResult:
        """
        Evaluate a GPAI model card for required field completeness.

        Required fields: model_name, training_data_summary, copyright_policy,
        capability_description.

        Args:
            model_id — identifier of the GPAI model being evaluated.
            card     — dict containing the model card fields.

        Returns:
            ComplianceResult(compliant=True) if all required fields are present.
            ComplianceResult(compliant=False, reason=...) listing missing fields.
        """
        return self._evaluate_fields(
            model_id=model_id,
            document=card,
            required_fields=_MODEL_CARD_REQUIRED_FIELDS,
            document_type="model_card",
            rule_id="gpai-art52-model-card-fields",
            control_id="EU-AI-ACT-ART52-GPAI-MODEL-CARD",
            reason_prefix="EU AI Act Arts 50–54 GPAI model card",
        )

    def evaluate_incident_report(
        self, model_id: str, report: dict
    ) -> ComplianceResult:
        """
        Evaluate a GPAI incident report for required field completeness.

        Required fields: incident_id, severity, description, reported_at.

        Args:
            model_id — identifier of the GPAI model involved in the incident.
            report   — dict containing the incident report fields.

        Returns:
            ComplianceResult(compliant=True) if all required fields are present.
            ComplianceResult(compliant=False, reason=...) listing missing fields.
        """
        return self._evaluate_fields(
            model_id=model_id,
            document=report,
            required_fields=_INCIDENT_REPORT_REQUIRED_FIELDS,
            document_type="incident_report",
            rule_id="gpai-art54-incident-report-fields",
            control_id="EU-AI-ACT-ART54-GPAI-INCIDENT-REPORT",
            reason_prefix="EU AI Act Arts 50–54 GPAI incident report",
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _evaluate_fields(
        self,
        model_id: str,
        document: dict,
        required_fields: frozenset,
        document_type: str,
        rule_id: str,
        control_id: str,
        reason_prefix: str,
    ) -> ComplianceResult:
        missing = sorted(required_fields - document.keys())
        if not missing:
            return ComplianceResult(compliant=True)

        reason = (
            f"{reason_prefix} for model '{model_id}' is missing required "
            f"fields: {missing}."
        )
        self._emit_violation(
            model_id=model_id,
            control_id=control_id,
            rule_id=rule_id,
            reason=reason,
        )
        return ComplianceResult(compliant=False, reason=reason)

    def _emit_violation(
        self,
        model_id: str,
        control_id: str,
        rule_id: str,
        reason: str,
    ) -> None:
        """Write a ControlViolationRecord when writer is configured."""
        if self._control_writer is None:
            return

        try:
            from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord, canonical_incident_emit
        except ImportError:
            return

        import uuid

        record = ControlViolationRecord(
            control_id=control_id,
            rule_id=rule_id,
            actor_id=model_id,
            violation_type="gpai_governance_field_missing",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns EU AI Act GPAI governance "
                "implementation; violation fires when required fields are absent "
                "from model card or incident report submissions."
            ),
        )
        trace_id = f"gpai-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)
