"""
WQ-UNI-3473 — DPA 2018 Part 3 §50A-50D Law Enforcement ADM Engine.

Orchestrates law enforcement ADM compliance assessment: scope determination
(§50A), special category data restrictions (§50B), mandatory safeguards
(§50C), and Secretary of State powers (§50D).

Mirrors DUAAEngine pattern (WQ-UNI-454) for the DPA 2018 Part 3 limb of
DUAA Section 80.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.uk.duaa.schema import (
    Art22BAssessment,
    CompetentAuthority,
    DecisionType,
    DPA2018Part3ScopeResult,
    DPA2018Part3SpecialData,
    DUAAAssessmentResult,
    DUAAAssessmentVerdict,
    DUAAError,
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


def _resolve_competent_authority(value: str | CompetentAuthority | None) -> Optional[CompetentAuthority]:
    if value is None:
        return None
    if isinstance(value, CompetentAuthority):
        return value
    try:
        return CompetentAuthority(value.lower())
    except ValueError:
        return None


def _assess_part3_scope(system_context: dict[str, Any]) -> DPA2018Part3ScopeResult:
    """Determine whether a decision falls within DPA 2018 Part 3 §50A scope."""
    competent_auth = _resolve_competent_authority(
        system_context.get("competent_authority")
    )
    law_enforcement_purpose = system_context.get("law_enforcement_purpose", False)
    meaningful_human = system_context.get("meaningful_human_involvement", False)

    if competent_auth is None:
        return DPA2018Part3ScopeResult(
            in_scope=False,
            law_enforcement_purpose=law_enforcement_purpose,
            meaningful_human_involvement=meaningful_human,
            details="Not a recognised competent authority under DPA 2018 Schedule 7",
        )

    if not law_enforcement_purpose:
        return DPA2018Part3ScopeResult(
            in_scope=False,
            competent_authority=competent_auth,
            law_enforcement_purpose=False,
            meaningful_human_involvement=meaningful_human,
            details="Processing does not have a law enforcement purpose",
        )

    if meaningful_human:
        return DPA2018Part3ScopeResult(
            in_scope=False,
            competent_authority=competent_auth,
            law_enforcement_purpose=True,
            meaningful_human_involvement=True,
            details="Meaningful human involvement removes decision from ADM scope",
        )

    decision_type = system_context.get("decision_type", "solely_automated")
    try:
        dt = DecisionType(decision_type) if isinstance(decision_type, str) else decision_type
    except ValueError:
        dt = DecisionType.solely_automated

    return DPA2018Part3ScopeResult(
        in_scope=True,
        competent_authority=competent_auth,
        law_enforcement_purpose=True,
        decision_type=dt,
        is_significant_decision=system_context.get("is_significant_decision", True),
        meaningful_human_involvement=False,
        details=f"DPA 2018 Part 3 ADM in scope: competent authority {competent_auth.value}, law enforcement purpose",
    )


def _assess_part3_special_data(system_context: dict[str, Any]) -> DPA2018Part3SpecialData:
    """Assess special category data restrictions under DPA 2018 Part 3 §50B.

    DPA 2018 Part 3 uses Schedule 8 conditions rather than UK GDPR Art 9 /
    Schedule 1 Part 2 conditions used in the general UK GDPR limb.
    """
    has_special_data = system_context.get("has_special_data", False)
    if not has_special_data:
        return DPA2018Part3SpecialData(
            restriction=SpecialCategoryRestriction.not_applicable,
            has_special_data=False,
            details="No special category data involved",
        )

    schedule8_condition = system_context.get("schedule8_condition", "")
    has_consent = system_context.get("has_explicit_consent", False)
    has_public_interest = system_context.get("has_public_interest_basis", False)

    if schedule8_condition or has_consent:
        return DPA2018Part3SpecialData(
            restriction=SpecialCategoryRestriction.permitted_explicit_consent,
            has_special_data=True,
            schedule8_condition=schedule8_condition,
            details=f"Special category data processing permitted under Schedule 8: {schedule8_condition or 'explicit consent'}",
        )

    if has_public_interest:
        return DPA2018Part3SpecialData(
            restriction=SpecialCategoryRestriction.permitted_public_interest,
            has_special_data=True,
            details="Special category data processing permitted: substantial public interest",
        )

    return DPA2018Part3SpecialData(
        restriction=SpecialCategoryRestriction.prohibited,
        has_special_data=True,
        details="Special category data ADM prohibited: no Schedule 8 condition or consent basis",
    )


class DPA2018Part3Engine:
    """
    Compliance assessment engine for DPA 2018 Part 3 §§50A-50D.

    Law enforcement limb of DUAA Section 80. Assesses automated
    decision-making by competent authorities for law enforcement purposes.

    Responsibilities:
      - assess(): Run full pipeline: scope → special data → safeguards.
      - check_compliance(): Boolean verdict for compliance gate logic.
      - ControlViolationWriter integration for non-compliance events.

    Usage::

        engine = DPA2018Part3Engine()
        result = engine.assess({
            "competent_authority": "nca",
            "law_enforcement_purpose": True,
            "meaningful_human_involvement": False,
        })
        if result.verdict == DUAAAssessmentVerdict.compliant:
            ...
    """

    FRAMEWORK_ID = "DPA2018_PART3"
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
        Run full DPA 2018 Part 3 ADM compliance assessment.

        Pipeline:
          1. Scope determination (§50A)
          2. Special category data assessment (§50B) — only if in scope
          3. Safeguards assessment (§50C) — only if in scope
          4. Secretary of State regulations check (§50D)
          5. Overall verdict

        Args:
            system_context: Dict with assessment inputs. Required:
                - competent_authority: str or CompetentAuthority
                - law_enforcement_purpose: bool
                Optional:
                - meaningful_human_involvement: bool
                - has_special_data: bool
                - schedule8_condition: str
                - has_explicit_consent: bool
                - has_public_interest_basis: bool
                - safeguard_information/representations/human_intervention/contest: bool
                - safeguard_*_details: str

        Returns:
            DUAAAssessmentResult with full assessment details.

        Raises:
            DUAAError: If assessment fails due to invalid inputs.
        """
        scope = _assess_part3_scope(system_context)

        if not scope.in_scope:
            return DUAAAssessmentResult(
                verdict=DUAAAssessmentVerdict.out_of_scope,
                summary=f"Decision out of scope: {scope.details}",
            )

        # §50B: Special category data
        special_data = _assess_part3_special_data(system_context)

        # §50C: Safeguards (reuse UK GDPR safeguard assessors)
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

        # §50D: Secretary of State regulations
        regulations = load_active_regulations()
        regulation_safeguards_missing = _check_regulation_safeguards(regulations, system_context)

        # Overall verdict
        special_data_blocked = special_data.restriction.value == "prohibited"
        safeguards_complete = check_safeguards_complete(safeguards)

        if special_data_blocked:
            verdict = DUAAAssessmentVerdict.non_compliant
            summary = "Non-compliant: special category data ADM without Schedule 8 basis (§50B)"
        elif not safeguards_complete:
            verdict = DUAAAssessmentVerdict.non_compliant
            missing = [
                s.safeguard_type.value for s in safeguards
                if s.status.value != "implemented"
            ]
            summary = f"Non-compliant: missing safeguards - {', '.join(missing)} (§50C)"
        elif regulation_safeguards_missing:
            verdict = DUAAAssessmentVerdict.non_compliant
            summary = f"Non-compliant: missing regulation-mandated safeguards - {', '.join(regulation_safeguards_missing)} (§50D)"
        else:
            verdict = DUAAAssessmentVerdict.compliant
            summary = "Compliant: all DPA 2018 Part 3 §50A-50D requirements satisfied"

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
        """Return True only if DPA 2018 Part 3 ADM compliant."""
        result = self.assess(system_context)
        return result.verdict == DUAAAssessmentVerdict.compliant

    def _emit_violation(
        self,
        result: DUAAAssessmentResult,
    ) -> None:
        """Emit a ControlViolationRecord for DPA 2018 Part 3 non-compliance."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=f"UCL-DPA2018P3-{uuid.uuid4().hex[:8]}",
            rule_id="dpa2018-part3-non-compliance",
            actor_id=f"dpa2018p3-{result.assessment_id}",
            violation_type="dpa2018_part3_adm_violation",
            detected_at=result.assessed_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="WQ-UNI-3473: DPA 2018 Part 3 §50A-50D engine compliance violation",
        )
        trace_id = f"dpa2018p3-violation-{uuid.uuid4().hex[:8]}"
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
    """Collect additional safeguard requirements from active SIs (§50D)."""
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
