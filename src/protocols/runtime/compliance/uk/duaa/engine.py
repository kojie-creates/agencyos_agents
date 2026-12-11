"""
WQ-UNI-454 — UK DUAA Section 80 Assessment Engine.

Orchestrates the full DUAA compliance assessment: scope determination (Art 22A),
special category data restrictions (Art 22B), mandatory safeguards (Art 22C),
and Secretary of State powers (Art 22D).

Produces a DUAAAssessmentResult with overall verdict and individual component
assessments.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.uk.duaa.schema import (
    Art22BAssessment,
    DUAAAssessmentResult,
    DUAAAssessmentVerdict,
    DUAAError,
    SafeguardAssessment,
    ScopeDetermination,
)
from src.protocols.runtime.compliance.uk.duaa.scope import is_duaa_in_scope
from src.protocols.runtime.compliance.uk.duaa.special_data import assess_special_category
from src.protocols.runtime.compliance.uk.duaa.safeguards import (
    assess_safeguards,
    check_safeguards_complete,
)
from src.protocols.runtime.compliance.uk.duaa.secretary_powers import load_active_regulations

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


class DUAAEngine:
    """
    Compliance assessment engine for UK DUAA Section 80 (Articles 22A-22D).

    Responsibilities:
      - assess(): Run full assessment pipeline: scope → special data → safeguards.
      - check_compliance(): Boolean verdict for compliance gate logic.
      - ControlViolationWriter integration for non-compliance events.

    Usage::

        engine = DUAAEngine()
        result = engine.assess({
            "decision_type": "solely_automated",
            "meaningful_human_involvement": False,
            "decision_categories": ["financial_capacity"],
        })
        if result.verdict == DUAAAssessmentVerdict.compliant:
            ...
    """

    FRAMEWORK_ID = "UK_DUAA"
    FRAMEWORK_VERSION = "2025"

    def __init__(
        self,
        control_writer: Optional[ControlViolationWriter] = None,
        incident_engine=None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def assess(
        self,
        system_context: dict[str, Any],
    ) -> DUAAAssessmentResult:
        """
        Run full DUAA compliance assessment.

        Pipeline:
          1. Scope determination (Art 22A)
          2. Special category data assessment (Art 22B) — only if in scope
          3. Safeguards assessment (Art 22C) — only if in scope
          4. Secretary of State regulations check (Art 22D)
          5. Overall verdict

        Args:
            system_context: Dict with assessment inputs. Required fields:
                - decision_type: str or DecisionType
                - meaningful_human_involvement: bool
                Optional:
                - decision_categories: list[str]
                - is_significant_decision: bool
                - has_special_data: bool
                - has_explicit_consent: bool
                - has_public_interest_basis: bool
                - lawful_basis: str
                - safeguard_* (individual safeguard bool flags)

        Returns:
            DUAAAssessmentResult with full assessment details.

        Raises:
            DUAAError: If assessment fails due to invalid inputs.
        """
        try:
            scope = is_duaa_in_scope(system_context)
        except ValueError as e:
            raise DUAAError(str(e)) from e

        if not scope.in_scope:
            return DUAAAssessmentResult(
                scope=scope,
                verdict=DUAAAssessmentVerdict.out_of_scope,
                summary=f"Decision out of scope: {scope.details}",
            )

        # Art 22B: Special category data
        special_data = assess_special_category(
            has_special_data=system_context.get("has_special_data", False),
            has_explicit_consent=system_context.get("has_explicit_consent", False),
            has_public_interest_basis=system_context.get("has_public_interest_basis", False),
            lawful_basis=system_context.get("lawful_basis", ""),
        )

        # Art 22C: Safeguards
        safeguards = assess_safeguards(
            information_provided=system_context.get("safeguard_information", False),
            representations_enabled=system_context.get("safeguard_representations", False),
            human_intervention_available=system_context.get("safeguard_human_intervention", False),
            contest_mechanism_enabled=system_context.get("safeguard_contest", False),
            information_details=system_context.get("safeguard_information_details", ""),
            representations_details=system_context.get("safeguard_representations_details", ""),
            human_intervention_details=system_context.get("safeguard_human_intervention_details", ""),
            contest_details=system_context.get("safeguard_contest_details", ""),
        )

        # Art 22D: Secretary of State regulations
        regulations = load_active_regulations()

        # Check SI-mandated additional safeguards
        regulation_safeguards_missing = _check_regulation_safeguards(regulations, system_context)

        # Overall verdict
        special_data_blocked = special_data.restriction.value == "prohibited"
        safeguards_complete = check_safeguards_complete(safeguards)

        if special_data_blocked:
            verdict = DUAAAssessmentVerdict.non_compliant
            summary = "Non-compliant: special category data ADM without lawful basis (Art 22B)"
        elif not safeguards_complete:
            verdict = DUAAAssessmentVerdict.non_compliant
            missing = [
                s.safeguard_type.value for s in safeguards
                if s.status.value != "implemented"
            ]
            summary = f"Non-compliant: missing safeguards - {', '.join(missing)} (Art 22C)"
        elif regulation_safeguards_missing:
            verdict = DUAAAssessmentVerdict.non_compliant
            summary = f"Non-compliant: missing regulation-mandated safeguards - {', '.join(regulation_safeguards_missing)} (Art 22D)"
        else:
            verdict = DUAAAssessmentVerdict.compliant
            summary = "Compliant: all DUAA Section 80 requirements satisfied"

        result = DUAAAssessmentResult(
            scope=scope,
            special_data=special_data,
            safeguards=safeguards,
            secretary_regulations=tuple(regulations),
            verdict=verdict,
            summary=summary,
        )

        # Emit violation if non-compliant
        if verdict == DUAAAssessmentVerdict.non_compliant:
            self._emit_violation(result)

        return result

    def check_compliance(
        self,
        system_context: dict[str, Any],
    ) -> bool:
        """
        Convenience method — return True only if DUAA compliant.

        Args:
            system_context: Same as assess().

        Returns:
            True if verdict is compliant, False otherwise.
        """
        result = self.assess(system_context)
        return result.verdict == DUAAAssessmentVerdict.compliant

    # -----------------------------------------------------------------------
    # Control violation emission
    # -----------------------------------------------------------------------

    def _emit_violation(
        self,
        result: DUAAAssessmentResult,
    ) -> None:
        """Emit a ControlViolationRecord for DUAA non-compliance."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=f"UCL-DUAA-{uuid.uuid4().hex[:8]}",
            rule_id="duaa-section80-non-compliance",
            actor_id=f"duaa-{result.assessment_id}",
            violation_type="uk_duaa_compliance_violation",
            detected_at=result.assessed_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="WQ-UNI-454: UK DUAA Section 80 engine compliance violation",
        )
        trace_id = f"duaa-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)


def _check_regulation_safeguards(
    regulations: list,
    system_context: dict[str, Any],
) -> list[str]:
    """
    Collect additional safeguard requirements from active SIs.

    Iterates regulatory instruments, extracts safeguard_specifications
    ["additional_safeguards"] from each, and returns names of any that
    are not present (or not truthy) in system_context.

    Args:
        regulations: List of SecretaryOfStateRegulations from the loader.
        system_context: Dict of assessment inputs.

    Returns:
        List of missing safeguard names (empty = all satisfied).
    """
    missing: list[str] = []
    for reg in regulations:
        specs = reg.safeguard_specifications
        if not specs:
            continue
        additional = specs.get("additional_safeguards", [])
        for spec_name in additional:
            if not system_context.get(spec_name, False):
                missing.append(spec_name)
    return missing
