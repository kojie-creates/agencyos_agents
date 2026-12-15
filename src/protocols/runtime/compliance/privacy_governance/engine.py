# WQ-UNI-108
"""
WQ-UNI-108 — SOC 2 Privacy Governance Engine.

Implements PrivacyGovernanceEngine with methods:
  - assess_scope(): Determine in/out of scope for each P1.x criterion
  - map_criteria(): Map internal controls to privacy criteria
  - generate_assessment(): Produce a complete PrivacyAssessment report

Depends on: WQ-UNI-090 (HIPAA NPP) for privacy alignment references

Admissibility rules enforced:
  1. Scope determination is explicit — no assumptions about in-scope status.
  2. References existing controls before new ones (per ticket constraints).
  3. All outputs derived from validated inputs — no inference.
  4. All dataclasses are frozen for determinism guarantee.
  5. HIPAA alignment documented via hipaa_alignment field (WQ-UNI-090).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from .schema import (
    ControlStatus,
    PrivacyAssessment,
    PrivacyControlMapping,
    PrivacyCriterion,
    PrivacyCriterionId,
    PrivacyScope,
    PrivacyScopeAssessment,
)

# Import control violation writer from WQ-UNI-007
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Privacy Criterion Definitions — SOC 2 TSC P1.x
# ---------------------------------------------------------------------------
#
# Each criterion includes:
#   - criterion_id: P1.x identifier
#   - title: Short name
#   - description: Full criterion description
#   - hipaa_ref: Reference to HIPAA Privacy Rule (45 CFR Part 164) where applicable
#   - existing_control_ref: Reference to existing control that addresses this

_PRIVACY_CRITERIA: Dict[PrivacyCriterionId, PrivacyCriterion] = {
    PrivacyCriterionId.P1_1: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_1,
        title="Notice",
        description=(
            "The entity provides notice to data subjects about its privacy "
            "practices and how it collects, uses, retains, and discloses personal information."
        ),
        hipaa_ref="45 CFR 164.520 (Notice of Privacy Practices)",
        existing_control_ref="hipaa_npp.py (WQ-UNI-090)",
    ),
    PrivacyCriterionId.P1_2: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_2,
        title="Choice and Consent",
        description=(
            "The entity obtains consent from data subjects regarding the collection, "
            "use, retention, and disclosure of personal information."
        ),
        hipaa_ref="45 CFR 164.506 (Uses and Disclosures)",
        existing_control_ref=None,
    ),
    PrivacyCriterionId.P1_3: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_3,
        title="Collection",
        description=(
            "The entity collects personal information only for purposes that are "
            "relevant and necessary to achieve the entity's business objectives."
        ),
        hipaa_ref="45 CFR 164.502(b) (Minimum Necessary)",
        existing_control_ref=None,
    ),
    PrivacyCriterionId.P1_4: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_4,
        title="Use, Retention, and Disposal",
        description=(
            "The entity uses, retains, and disposes of personal information only "
            "for the purposes agreed to by the data subject or as required by law."
        ),
        hipaa_ref="45 CFR 164.530(c) (Safeguards) & 164.310(d)(2)(iv) (Disposal)",
        existing_control_ref="hipaa_contingency.py (WQ-UNI-012)",
    ),
    PrivacyCriterionId.P1_5: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_5,
        title="Access",
        description=(
            "The entity provides data subjects with access to their personal "
            "information for review and correction upon request."
        ),
        hipaa_ref="45 CFR 164.524 (Access of Individuals to PHI)",
        existing_control_ref=None,
    ),
    PrivacyCriterionId.P1_6: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_6,
        title="Disclosure to Third Parties",
        description=(
            "The entity discloses personal information to third parties only "
            "with the consent of the data subject or as required by law."
        ),
        hipaa_ref="45 CFR 164.502 (Uses and Disclosures of PHI)",
        existing_control_ref="hipaa_npp.py (WQ-UNI-090)",
    ),
    PrivacyCriterionId.P1_7: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_7,
        title="Quality",
        description=(
            "The entity maintains personal information that is accurate, complete, "
            "and relevant for the purposes for which it is to be used."
        ),
        hipaa_ref="45 CFR 164.526 (Amendment of PHI)",
        existing_control_ref=None,
    ),
    PrivacyCriterionId.P1_8: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_8,
        title="Monitoring",
        description=(
            "The entity monitors its systems and processes to ensure compliance "
            "with its privacy practices and applicable laws and regulations."
        ),
        hipaa_ref="45 CFR 164.530(e) (Training) & 164.308(a)(1)(ii)(D) (Information System Activity Review)",
        existing_control_ref="compliance_monitor.py (WQ-327)",
    ),
    PrivacyCriterionId.P1_9: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P1_9,
        title="Enforcement",
        description=(
            "The entity has procedures in place to address privacy concerns, "
            "complaints, and disputes from data subjects."
        ),
        hipaa_ref="45 CFR 164.530(d) (Complaints and Sanctions)",
        existing_control_ref=None,
    ),
    PrivacyCriterionId.P5_1: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P5_1,
        title="Use, Retention, Disposal",
        description=(
            "The entity uses, retains, and disposes of personal information "
            "only for the purposes for which it was collected or as authorized "
            "by the data subject or required by law."
        ),
        hipaa_ref="45 CFR 164.530(c) (Safeguards) & 164.310(d)(2)(iv) (Disposal)",
        existing_control_ref=None,
    ),
    PrivacyCriterionId.P5_2: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P5_2,
        title="Retention",
        description=(
            "The entity retains personal information only for as long as "
            "necessary to fulfill the purposes for which it was collected, "
            "or as required by law or regulation."
        ),
        hipaa_ref="45 CFR 164.530(c) (Safeguards)",
        existing_control_ref=None,
    ),
    PrivacyCriterionId.P5_3: PrivacyCriterion(
        criterion_id=PrivacyCriterionId.P5_3,
        title="Disposal",
        description=(
            "The entity disposes of personal information securely when it is "
            "no longer needed, using appropriate destruction methods."
        ),
        hipaa_ref="45 CFR 164.310(d)(2)(i) (Final disposition) & 164.310(d)(2)(iv) (Disposal)",
        existing_control_ref=None,
    ),
}


# ---------------------------------------------------------------------------
# Built-in control catalogue for privacy mappings
# ---------------------------------------------------------------------------
#
# Key: (control_id, PrivacyCriterionId)
# Value: PrivacyControlMapping (frozen)
#
# This catalogue provides default mappings that can be overridden by
# explicit scope assessments.

_CONTROL_CATALOGUE: Dict[Tuple[str, PrivacyCriterionId], PrivacyControlMapping] = {
    # HIPAA NPP control maps to P1.1 (Notice)
    ("hipaa_npp", PrivacyCriterionId.P1_1): PrivacyControlMapping(
        control_id="hipaa_npp",
        criterion=PrivacyCriterionId.P1_1,
        scope=PrivacyScope.in_scope,
        status=ControlStatus.compliant,
        rationale="HIPAA NPP (WQ-UNI-090) satisfies notice requirement for covered entities.",
        hipaa_alignment="45 CFR 164.520",
    ),
    # HIPAA contingency maps to P1.4 (Use, Retention, Disposal)
    ("hipaa_contingency", PrivacyCriterionId.P1_4): PrivacyControlMapping(
        control_id="hipaa_contingency",
        criterion=PrivacyCriterionId.P1_4,
        scope=PrivacyScope.in_scope,
        status=ControlStatus.compliant,
        rationale="HIPAA contingency planning includes retention and disposal procedures.",
        hipaa_alignment="45 CFR 164.310(d)(2)(iv)",
    ),
    # Compliance monitor maps to P1.8 (Monitoring)
    ("compliance_monitor", PrivacyCriterionId.P1_8): PrivacyControlMapping(
        control_id="compliance_monitor",
        criterion=PrivacyCriterionId.P1_8,
        scope=PrivacyScope.in_scope,
        status=ControlStatus.compliant,
        rationale="Compliance monitoring system provides ongoing privacy practice monitoring.",
        hipaa_alignment="45 CFR 164.308(a)(1)(ii)(D)",
    ),
}


# Index by criterion for efficient lookup
_BY_CRITERION: Dict[PrivacyCriterionId, List[PrivacyControlMapping]] = {}
for (_cid, _crit), _mapping in _CONTROL_CATALOGUE.items():
    _BY_CRITERION.setdefault(_crit, []).append(_mapping)


# ---------------------------------------------------------------------------
# PrivacyGovernanceEngine
# ---------------------------------------------------------------------------

class PrivacyGovernanceEngine:
    """
    Orchestrates privacy governance assessments for SOC 2 TSC P1.x criteria.

    Provides:
      - assess_scope(): Determine in/out of scope for each P1.x criterion
      - map_criteria(): Map internal controls to privacy criteria
      - generate_assessment(): Produce a complete PrivacyAssessment report

    The engine maintains explicit scope determinations — no assumptions are
    made about whether a criterion is in scope. Each determination must be
    documented with rationale.

    HIPAA Alignment (WQ-UNI-090):
      Where HIPAA Privacy Rule requirements overlap with SOC 2 Privacy
      criteria, the engine documents the alignment via hipaa_alignment field.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._criteria = _PRIVACY_CRITERIA
        self._catalogue = _CONTROL_CATALOGUE
        self._scope_assessments: Dict[PrivacyCriterionId, PrivacyScopeAssessment] = {}
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )

    # ------------------------------------------------------------------
    # Core API: assess_scope()
    # ------------------------------------------------------------------

    def assess_scope(
        self,
        criterion_id: PrivacyCriterionId,
        scope: PrivacyScope,
        rationale: str,
        assessor_id: str,
    ) -> PrivacyScopeAssessment:
        """
        Determine and record the scope for a privacy criterion.

        Scope determination is explicit — no assumptions are made about
        whether a criterion is in scope. Each determination must include
        written rationale.

        Args:
            criterion_id: The PrivacyCriterionId being assessed.
            scope:        PrivacyScope determination (in_scope or out_of_scope).
            rationale:    Written justification for the scope determination.
            assessor_id:  Identifier of the assessor (e.g., agent ID).

        Returns:
            The created PrivacyScopeAssessment.

        Raises:
            ValueError: If scope is undetermined (must be explicit).
        """
        if scope == PrivacyScope.undetermined:
            raise ValueError(
                "assess_scope() requires explicit scope determination "
                "(in_scope or out_of_scope); undetermined is not admissible"
            )

        assessed_at = datetime.now(timezone.utc).isoformat()
        assessment = PrivacyScopeAssessment(
            criterion_id=criterion_id,
            scope=scope,
            rationale=rationale,
            assessed_at=assessed_at,
            assessor_id=assessor_id,
        )
        self._scope_assessments[criterion_id] = assessment
        return assessment

    def get_scope_assessment(
        self, criterion_id: PrivacyCriterionId
    ) -> Optional[PrivacyScopeAssessment]:
        """
        Return the scope assessment for a criterion, or None if not assessed.

        Args:
            criterion_id: The PrivacyCriterionId to look up.

        Returns:
            PrivacyScopeAssessment if one exists, None otherwise.
        """
        return self._scope_assessments.get(criterion_id)

    def list_scope_assessments(self) -> List[PrivacyScopeAssessment]:
        """Return all scope assessments recorded by this engine."""
        return list(self._scope_assessments.values())

    # ------------------------------------------------------------------
    # Core API: map_criteria()
    # ------------------------------------------------------------------

    def map_criteria(
        self,
        control_id: str,
        criterion_id: PrivacyCriterionId,
    ) -> PrivacyControlMapping:
        """
        Return the PrivacyControlMapping for a control and criterion.

        Args:
            control_id:    Internal control identifier.
            criterion_id:  The PrivacyCriterionId to map.

        Returns:
            The matching PrivacyControlMapping.

        Raises:
            KeyError: If no catalogue entry exists for (control_id, criterion_id).
        """
        key = (control_id, criterion_id)
        if key not in self._catalogue:
            raise KeyError(
                f"No mapping found for control_id={control_id!r} "
                f"for criterion={criterion_id.value!r}"
            )
        return self._catalogue[key]

    def list_mappings_for_criterion(
        self, criterion_id: PrivacyCriterionId
    ) -> List[PrivacyControlMapping]:
        """
        Return all catalogue mappings for a given criterion.

        Args:
            criterion_id: The PrivacyCriterionId to list.

        Returns:
            List of PrivacyControlMapping for that criterion (may be empty).
        """
        return list(_BY_CRITERION.get(criterion_id, []))

    def list_all_criteria(self) -> List[PrivacyCriterion]:
        """Return all defined privacy criteria (P1.1 through P1.9)."""
        return list(self._criteria.values())

    def get_criterion(self, criterion_id: PrivacyCriterionId) -> Optional[PrivacyCriterion]:
        """Return the PrivacyCriterion for a given ID, or None if not found."""
        return self._criteria.get(criterion_id)

    # ------------------------------------------------------------------
    # Core API: generate_assessment()
    # ------------------------------------------------------------------

    def generate_assessment(
        self,
        criterion_ids: Optional[List[PrivacyCriterionId]] = None,
    ) -> PrivacyAssessment:
        """
        Generate a PrivacyAssessment report.

        Collects all catalogue mappings for the specified criteria and
        includes all scope assessments recorded via assess_scope().

        overall_privacy_posture is derived from the mappings:
          - "compliant"       if all in-scope mappings are compliant
          - "non_compliant"   if any in-scope mapping is non_compliant
          - "partial"         if mix of compliant and partial (no non_compliant)
          - "scope_limited"   if most criteria are out of scope

        Args:
            criterion_ids: Optional list of PrivacyCriterionId to include.
                          If None, includes all criteria.

        Returns:
            A frozen PrivacyAssessment.
        """
        if criterion_ids is None:
            criterion_ids = list(PrivacyCriterionId)

        # Collect all mappings for requested criteria
        all_mappings: List[PrivacyControlMapping] = []
        for cid in criterion_ids:
            all_mappings.extend(_BY_CRITERION.get(cid, []))

        # Apply scope assessments to update mapping scope/status
        updated_mappings = self._apply_scope_to_mappings(all_mappings)

        # Get scope assessments
        scope_assessments = [
            self._scope_assessments.get(cid) or self._default_scope_assessment(cid)
            for cid in criterion_ids
        ]
        # Filter out None (shouldn't happen due to default)
        scope_assessments = [s for s in scope_assessments if s is not None]

        # Compute overall posture
        posture = _derive_overall_privacy_posture(updated_mappings, scope_assessments)
        generated_at = datetime.now(timezone.utc).isoformat()

        # Emit ControlViolationRecord when posture is non-compliant (WQ-UNI-173)
        if posture == "non_compliant" and self._control_writer is not None:
            # Resolve actor_id from the most recent explicit scope assessment
            actor_id = "system"
            if self._scope_assessments:
                last_assessment = max(
                    self._scope_assessments.values(),
                    key=lambda s: s.assessed_at,
                )
                actor_id = last_assessment.assessor_id or "system"
            violation = ControlViolationRecord(
                control_id="UCL-014",
                rule_id="privacy-governance-non-compliant",
                actor_id=actor_id,
                violation_type="privacy_governance_violation",
                detected_at=generated_at,
                blocked=False,
                consequence_owner="Engineering",
                accountable_role="Architect",
                ownership_basis="role_descriptions.md: Engineering §Owns — implementation; privacy governance engine emission",
            )
            trace_id = f"privacy-governance-{uuid.uuid4().hex[:8]}"
            self._control_writer.write(
                violation=violation,
                trace_id=trace_id,
                turn_number=1,
                sequence=1,
            )
            if self._incident_engine is not None:
                try:
                    canonical_incident_emit(violation, engine=self._incident_engine)
                except Exception:
                    pass  # Non-blocking

        return PrivacyAssessment(
            mappings=tuple(updated_mappings),
            scope_assessments=tuple(scope_assessments),
            generated_at=generated_at,
            overall_privacy_posture=posture,
        )

    def _apply_scope_to_mappings(
        self, mappings: List[PrivacyControlMapping]
    ) -> List[PrivacyControlMapping]:
        """
        Update mapping scope/status based on recorded scope assessments.

        If a criterion is assessed out_of_scope, the mapping status becomes
        not_applicable.
        """
        result = []
        for m in mappings:
            scope_assessment = self._scope_assessments.get(m.criterion)
            if scope_assessment and scope_assessment.scope == PrivacyScope.out_of_scope:
                # Create updated mapping with out-of-scope status
                result.append(PrivacyControlMapping(
                    control_id=m.control_id,
                    criterion=m.criterion,
                    scope=PrivacyScope.out_of_scope,
                    status=ControlStatus.not_applicable,
                    rationale=f"Out of scope: {scope_assessment.rationale}",
                    hipaa_alignment=m.hipaa_alignment,
                ))
            else:
                result.append(m)
        return result

    def _default_scope_assessment(
        self, criterion_id: PrivacyCriterionId
    ) -> PrivacyScopeAssessment:
        """
        Return a default scope assessment for a criterion that hasn't been
        explicitly assessed.

        Default is undetermined with a note requiring Product Steward review.
        """
        criterion = self._criteria.get(criterion_id)
        return PrivacyScopeAssessment(
            criterion_id=criterion_id,
            scope=PrivacyScope.undetermined,
            rationale=(
                f"Scope not yet determined for {criterion_id.value}. "
                f"Title: {criterion.title if criterion else 'Unknown'}. "
                "Requires Product Steward review per WQ-UNI-108 lifecycle rules."
            ),
            assessed_at=datetime.now(timezone.utc).isoformat(),
            assessor_id="system_default",
        )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _derive_overall_privacy_posture(
    mappings: List[PrivacyControlMapping],
    scope_assessments: List[PrivacyScopeAssessment],
) -> str:
    """
    Compute overall_privacy_posture from mappings and scope assessments.

    Returns:
        - "compliant"       if all in-scope mappings are compliant
        - "non_compliant"   if any in-scope mapping is non_compliant
        - "partial"         if mix of compliant/partial (no non_compliant)
        - "scope_limited"   if most criteria are out of scope
    """
    # Filter to in-scope mappings only
    in_scope_mappings = [
        m for m in mappings
        if m.scope == PrivacyScope.in_scope and m.status != ControlStatus.not_applicable
    ]

    # Count out-of-scope assessments
    out_of_scope_count = sum(
        1 for s in scope_assessments if s.scope == PrivacyScope.out_of_scope
    )
    total_criteria = len(scope_assessments)

    # If most criteria are out of scope, return scope_limited
    if total_criteria > 0 and out_of_scope_count > total_criteria / 2:
        return "scope_limited"

    if not in_scope_mappings:
        return "compliant"  # Vacuously true

    statuses = {m.status for m in in_scope_mappings}

    if ControlStatus.non_compliant in statuses:
        return "non_compliant"
    if statuses == {ControlStatus.compliant}:
        return "compliant"
    return "partial"
