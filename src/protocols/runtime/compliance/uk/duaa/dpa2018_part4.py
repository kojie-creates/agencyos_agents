"""
WQ-UNI-3472 -- DPA 2018 Part 4 ss.96-97 Intelligence Services ADM Engine.

Orchestrates intelligence services ADM compliance assessment: scope
determination (s.96), special category data restrictions (ss.97/110),
mandatory safeguards (Art 22C via DUAA Section 80), and Secretary of State
powers (Art 22D).

Mirrors DPA2018Part3Engine pattern (WQ-UNI-3473) for the DPA 2018 Part 4
limb of DUAA Section 80.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.uk.duaa.schema import (
    Art22BAssessment,
    DecisionType,
    DPA2018Part4ScopeResult,
    DPA2018Part4SpecialData,
    DUAAAssessmentResult,
    DUAAAssessmentVerdict,
    DUAAError,
    IntelligenceService,
    SafeguardAssessment,
    ScopeDetermination,
    SpecialCategoryRestriction,
)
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


def _resolve_intelligence_service(
    value: str | IntelligenceService | None,
) -> Optional[IntelligenceService]:
    if value is None:
        return None
    if isinstance(value, IntelligenceService):
        return value
    try:
        return IntelligenceService(value.lower())
    except ValueError:
        return None


def _assess_part4_scope(
    system_context: dict[str, Any],
) -> DPA2018Part4ScopeResult:
    """Determine whether a decision falls within DPA 2018 Part 4 s.96 scope."""
    intelligence_svc = _resolve_intelligence_service(
        system_context.get("intelligence_service")
    )
    national_security_purpose = system_context.get(
        "national_security_purpose", False
    )
    meaningful_human = system_context.get("meaningful_human_involvement", False)

    if intelligence_svc is None:
        return DPA2018Part4ScopeResult(
            in_scope=False,
            national_security_purpose=national_security_purpose,
            meaningful_human_involvement=meaningful_human,
            details="Not a recognised intelligence service under DPA 2018 s.82(1)",
        )

    if not national_security_purpose:
        return DPA2018Part4ScopeResult(
            in_scope=False,
            intelligence_service=intelligence_svc,
            national_security_purpose=False,
            meaningful_human_involvement=meaningful_human,
            details="Processing does not have a national security purpose",
        )

    if meaningful_human:
        return DPA2018Part4ScopeResult(
            in_scope=False,
            intelligence_service=intelligence_svc,
            national_security_purpose=True,
            meaningful_human_involvement=True,
            details="Meaningful human involvement removes decision from ADM scope",
        )

    decision_type = system_context.get("decision_type", "solely_automated")
    try:
        dt = (
            DecisionType(decision_type)
            if isinstance(decision_type, str)
            else decision_type
        )
    except ValueError:
        dt = DecisionType.solely_automated

    return DPA2018Part4ScopeResult(
        in_scope=True,
        intelligence_service=intelligence_svc,
        national_security_purpose=True,
        decision_type=dt,
        is_significant_decision=system_context.get("is_significant_decision", True),
        meaningful_human_involvement=False,
        details=(
            f"DPA 2018 Part 4 ADM in scope: intelligence service "
            f"{intelligence_svc.value}, national security purpose"
        ),
    )


def _assess_part4_special_data(
    system_context: dict[str, Any],
) -> DPA2018Part4SpecialData:
    """Assess special category data restrictions under DPA 2018 Part 4 ss.97/110.

    DPA 2018 Part 4 uses a national security derogation (s.110) rather than
    the Schedule 8 conditions used in Part 3 law enforcement processing.
    """
    has_special_data = system_context.get("has_special_data", False)
    if not has_special_data:
        return DPA2018Part4SpecialData(
            restriction=SpecialCategoryRestriction.not_applicable,
            has_special_data=False,
            details="No special category data involved",
        )

    national_security_exemption = system_context.get(
        "national_security_exemption", ""
    )
    section_110_safeguards = system_context.get("section_110_safeguards", False)
    has_consent = system_context.get("has_explicit_consent", False)
    has_public_interest = system_context.get("has_public_interest_basis", False)

    if national_security_exemption:
        return DPA2018Part4SpecialData(
            restriction=SpecialCategoryRestriction.permitted_explicit_consent,
            has_special_data=True,
            national_security_exemption=national_security_exemption,
            section_110_safeguards=section_110_safeguards,
            details=(
                f"Special category data processing permitted under "
                f"national security exemption: {national_security_exemption}"
            ),
        )

    if section_110_safeguards and has_consent:
        return DPA2018Part4SpecialData(
            restriction=SpecialCategoryRestriction.permitted_explicit_consent,
            has_special_data=True,
            section_110_safeguards=True,
            details="Special category data processing permitted: s.110(2) safeguards + explicit consent",
        )

    if has_public_interest:
        return DPA2018Part4SpecialData(
            restriction=SpecialCategoryRestriction.permitted_public_interest,
            has_special_data=True,
            details="Special category data processing permitted: substantial public interest",
        )

    return DPA2018Part4SpecialData(
        restriction=SpecialCategoryRestriction.prohibited,
        has_special_data=True,
        details="Special category data ADM prohibited: no s.110 exemption, safeguards, or consent basis",
    )


class DPA2018Part4Engine:
    """
    Compliance assessment engine for DPA 2018 Part 4 ss.96-97.

    Intelligence services limb of DUAA Section 80. Assesses automated
    decision-making by intelligence services (MI5, MI6, GCHQ) for national
    security purposes.

    Responsibilities:
      - assess(): Run full pipeline: scope -> special data -> safeguards.
      - check_compliance(): Boolean verdict for compliance gate logic.
      - ControlViolationWriter integration for non-compliance events.

    Usage::

        engine = DPA2018Part4Engine()
        result = engine.assess({
            "intelligence_service": "mi5",
            "national_security_purpose": True,
            "meaningful_human_involvement": False,
        })
        if result.verdict == DUAAAssessmentVerdict.compliant:
            ...
    """

    FRAMEWORK_ID = "DPA2018_PART4"
    FRAMEWORK_VERSION = "2018"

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
        Run full DPA 2018 Part 4 ADM compliance assessment.

        Pipeline:
          1. Scope determination (s.96)
          2. Special category data assessment (ss.97/110) -- only if in scope
          3. Safeguards assessment (Art 22C via DUAA Section 80) -- only if in scope
          4. Secretary of State regulations check (Art 22D)
          5. Overall verdict

        Args:
            system_context: Dict with assessment inputs. Required:
                - intelligence_service: str or IntelligenceService
                - national_security_purpose: bool
                Optional:
                - meaningful_human_involvement: bool
                - has_special_data: bool
                - national_security_exemption: str
                - section_110_safeguards: bool
                - has_explicit_consent: bool
                - has_public_interest_basis: bool
                - safeguard_information/representations/human_intervention/contest: bool
                - safeguard_*_details: str

        Returns:
            DUAAAssessmentResult with full assessment details.

        Raises:
            DUAAError: If assessment fails due to invalid inputs.
        """
        scope = _assess_part4_scope(system_context)

        if not scope.in_scope:
            return DUAAAssessmentResult(
                verdict=DUAAAssessmentVerdict.out_of_scope,
                summary=f"Decision out of scope: {scope.details}",
            )

        # ss.97/110: Special category data
        special_data = _assess_part4_special_data(system_context)

        # Safeguards (reuse UK GDPR safeguard assessors)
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

        # Secretary of State regulations
        regulations = load_active_regulations()
        regulation_safeguards_missing = _check_regulation_safeguards(
            regulations, system_context
        )

        # Overall verdict
        special_data_blocked = special_data.restriction.value == "prohibited"
        safeguards_complete = check_safeguards_complete(safeguards)

        if special_data_blocked:
            verdict = DUAAAssessmentVerdict.non_compliant
            summary = (
                "Non-compliant: special category data ADM without "
                "s.110 exemption or safeguards basis (ss.97/110)"
            )
        elif not safeguards_complete:
            verdict = DUAAAssessmentVerdict.non_compliant
            missing = [
                s.safeguard_type.value
                for s in safeguards
                if s.status.value != "implemented"
            ]
            summary = (
                f"Non-compliant: missing safeguards - {', '.join(missing)} "
                f"(DUAA Section 80 / Art 22C)"
            )
        elif regulation_safeguards_missing:
            verdict = DUAAAssessmentVerdict.non_compliant
            summary = (
                f"Non-compliant: missing regulation-mandated safeguards - "
                f"{', '.join(regulation_safeguards_missing)} (Art 22D)"
            )
        else:
            verdict = DUAAAssessmentVerdict.compliant
            summary = "Compliant: all DPA 2018 Part 4 ss.96-97 requirements satisfied"

        scope_determination = ScopeDetermination(
            in_scope=True,
            decision_type=scope.decision_type,
            is_significant_decision=scope.is_significant_decision,
            meaningful_human_involvement=scope.meaningful_human_involvement,
            details=scope.details,
        )
        special_data_assessment = Art22BAssessment(
            restriction=special_data.restriction,
            has_special_data=special_data.has_special_data,
            details=special_data.details,
        )

        result = DUAAAssessmentResult(
            scope=scope_determination,
            special_data=special_data_assessment,
            safeguards=safeguards,
            secretary_regulations=tuple(regulations),
            verdict=verdict,
            summary=summary,
        )

        if verdict == DUAAAssessmentVerdict.non_compliant:
            self._emit_violation(result)

        return result

    def check_compliance(
        self,
        system_context: dict[str, Any],
    ) -> bool:
        """Return True only if DPA 2018 Part 4 ADM compliant."""
        result = self.assess(system_context)
        return result.verdict == DUAAAssessmentVerdict.compliant

    def _emit_violation(
        self,
        result: DUAAAssessmentResult,
    ) -> None:
        """Emit a ControlViolationRecord for DPA 2018 Part 4 non-compliance."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=f"UCL-DPA2018P4-{uuid.uuid4().hex[:8]}",
            rule_id="dpa2018-part4-non-compliance",
            actor_id=f"dpa2018p4-{result.assessment_id}",
            violation_type="dpa2018_part4_adm_violation",
            detected_at=result.assessed_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "WQ-UNI-3472: DPA 2018 Part 4 ss.96-97 engine compliance violation"
            ),
        )
        trace_id = f"dpa2018p4-violation-{uuid.uuid4().hex[:8]}"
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
    """Collect additional safeguard requirements from active SIs (Art 22D)."""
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
