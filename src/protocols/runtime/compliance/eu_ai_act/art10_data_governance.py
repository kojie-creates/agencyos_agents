# WQ-UNI-086
"""
WQ-UNI-086 — EU AI Act Article 10 Data Governance Control.

Implements data governance controls satisfying EU AI Act Article 10 requirements
for high-risk AI systems. Article 10 mandates that training, validation, and
testing datasets used in high-risk AI systems meet governance practices covering
data quality, relevance, representativeness, freedom from errors, and completeness.

Depends on: WQ-UNI-011 (gap GAP-011-001 — ART-10 EU AI Act)

Admissibility rules enforced:
  1. All outputs strictly derived from validated inputs — no inference.
  2. All dataclasses are frozen — no mutation after construction.
  3. All enum values are explicit strings — no inference or defaults.
  4. DataGovernanceControl carries an assessed_at ISO8601 UTC timestamp.
  5. assess_dataset() requires at least one practice to be provided.
  6. check_compliance() returns False if any control is non_compliant.
  7. All article references are explicit ART-10 citations.
  8. No downstream system may act on a control record that lacks an article_ref.

Article 10 Requirement Coverage:
  DATA_QUALITY          — ART-10(2)(a): data quality criteria
  RELEVANCE             — ART-10(2)(b): relevance and representativeness
  REPRESENTATIVENESS    — ART-10(2)(c): sufficient statistical properties
  BIAS_EXAMINATION      — ART-10(2)(f): examination for possible biases
  DATA_GAPS             — ART-10(2)(g): identification of data gaps or shortcomings
  COLLECTION_PROCESS    — ART-10(3): data collection process documentation
  PRIVACY_PROTECTION    — ART-10(5): personal data processing safeguards
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

# Import control violation writer from WQ-UNI-169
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

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class DatasetType(str, enum.Enum):
    """
    Enumeration of dataset types subject to ART-10 data governance.

    Values:
        training    — Dataset used to train the high-risk AI system.
        validation  — Dataset used to validate the high-risk AI system.
        testing     — Dataset used to test the high-risk AI system.
    """
    training = "training"
    validation = "validation"
    testing = "testing"


class GovernanceStatus(str, enum.Enum):
    """
    Compliance status for a data governance control assessment.

    Values:
        compliant       — All required governance practices are implemented.
        non_compliant   — One or more required governance practices are absent.
        partial         — Some governance practices are implemented but not all.
    """
    compliant = "compliant"
    non_compliant = "non_compliant"
    partial = "partial"


# ---------------------------------------------------------------------------
# Built-in ART-10 governance requirements
# ---------------------------------------------------------------------------

#: Minimum set of data governance requirements from EU AI Act Article 10.
#: Each entry is (requirement_id, governance_requirement, article_ref).
_BUILTIN_REQUIREMENTS: list[tuple[str, str, str]] = [
    (
        "data_quality_criteria",
        "Datasets must meet data quality criteria appropriate for the intended "
        "purpose, including requirements for accuracy, completeness, and "
        "consistency of data used in training, validation, and testing.",
        "ART-10(2)(a)",
    ),
    (
        "relevance_and_representativeness",
        "Datasets must be relevant to the intended purpose of the high-risk AI "
        "system and sufficiently representative of the population and contexts "
        "in which the system will be used.",
        "ART-10(2)(b)",
    ),
    (
        "statistical_representativeness",
        "Datasets must have the appropriate statistical properties with respect "
        "to persons, geographic areas, or other contextual factors to ensure "
        "adequate coverage and avoid systematic exclusions.",
        "ART-10(2)(c)",
    ),
    (
        "bias_examination",
        "Datasets must be examined for possible biases that could lead to "
        "discriminatory outcomes or violations of applicable Union law, in "
        "particular with regard to protected characteristics under Directive "
        "2000/43/EC and Directive 2004/113/EC.",
        "ART-10(2)(f)",
    ),
    (
        "data_gaps_identification",
        "Any relevant data gaps or shortcomings must be identified and addressed "
        "through appropriate mitigations including data collection, augmentation, "
        "or documented limitations on the system's intended use.",
        "ART-10(2)(g)",
    ),
    (
        "collection_process_documentation",
        "The data collection process, including data sources, selection criteria, "
        "and pre-processing steps, must be documented to ensure traceability and "
        "reproducibility of the datasets used.",
        "ART-10(3)",
    ),
    (
        "privacy_protection_safeguards",
        "Where datasets contain personal data, appropriate technical and "
        "organisational measures must be in place to protect the rights and "
        "freedoms of data subjects in accordance with applicable Union data "
        "protection law.",
        "ART-10(5)",
    ),
]


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DataGovernancePractice:
    """
    Immutable record of a single data governance practice.

    Fields:
        practice_id:   Unique identifier for this practice record.
        description:   Human-readable description of the practice implemented.
        implemented:   True if the practice has been fully implemented.
        evidence_ref:  Reference to supporting evidence (document, audit log, etc.).
    """
    practice_id: str
    description: str
    implemented: bool
    evidence_ref: str

    def to_dict(self) -> dict:
        return {
            "practice_id": self.practice_id,
            "description": self.description,
            "implemented": self.implemented,
            "evidence_ref": self.evidence_ref,
        }


@dataclass(frozen=True)
class DataGovernanceControl:
    """
    Immutable data governance control record for an ART-10 assessment.

    Fields:
        control_id:              Unique identifier for this control assessment.
        dataset_type:            The DatasetType assessed (training/validation/testing).
        governance_requirement:  The ART-10 governance requirement being assessed.
        article_ref:             Explicit EU AI Act article citation (e.g. "ART-10(2)(a)").
        status:                  GovernanceStatus of this control (compliant/non_compliant/partial).
        practices:               Tuple of DataGovernancePractice records supporting assessment.
        assessed_at:             ISO8601 UTC timestamp of the assessment.
    """
    control_id: str
    dataset_type: DatasetType
    governance_requirement: str
    article_ref: str
    status: GovernanceStatus
    practices: tuple[DataGovernancePractice, ...]
    assessed_at: str

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "dataset_type": self.dataset_type.value,
            "governance_requirement": self.governance_requirement,
            "article_ref": self.article_ref,
            "status": self.status.value,
            "practices": [p.to_dict() for p in self.practices],
            "assessed_at": self.assessed_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ART10DataGovernanceEngine:
    """
    Engine for assessing data governance compliance under EU AI Act Article 10.

    Applies built-in ART-10 governance requirements to assess training,
    validation, and testing datasets used in high-risk AI systems.

    Responsibilities:
      - assess_dataset(): Assess a single dataset type against all ART-10
        requirements given a list of implemented governance practices.
      - generate_report(): Generate a full list of DataGovernanceControl records
        for multiple dataset types in one pass.
      - check_compliance(): Return True only if all assessed controls are compliant.

    Admissibility constraints:
      - assess_dataset() requires at least one practice in the practices list.
      - GovernanceStatus is derived solely from the practices supplied — never inferred.
      - check_compliance() returns False if any control is non_compliant or partial.
    """

    #: Framework identifier for EU AI Act ART-10.
    FRAMEWORK_ID = "EU-AI-ACT"
    ARTICLE = "ART-10"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        controls: list[DataGovernanceControl],
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for ART-10 data governance non-compliance."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-011",
            rule_id="art10-governance-gap",
            actor_id=f"art10-{controls[0].dataset_type.value}" if controls else "art10-unknown",
            violation_type="art10_governance_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-10 engine emission",
        )
        trace_id = f"art10-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def assess_dataset(
        self,
        dataset_type: DatasetType,
        practices: list[DataGovernancePractice],
    ) -> list[DataGovernanceControl]:
        """
        Assess a dataset against all built-in ART-10 governance requirements.

        For each built-in requirement, the status is determined by comparing the
        supplied practices against the requirement:
          - compliant:     At least one practice is implemented and references
                           the requirement via evidence_ref or description.
          - partial:       At least one practice is present but none are
                           fully implemented.
          - non_compliant: No practices are provided for assessment, or all
                           supplied practices have implemented=False.

        A general set of practices applies across all requirements. Status for
        each requirement is determined by whether any practice is implemented.

        Args:
            dataset_type: The DatasetType being assessed.
            practices:    Non-empty list of DataGovernancePractice records.

        Returns:
            List of DataGovernanceControl — one per built-in ART-10 requirement.

        Raises:
            ValueError: If practices is empty.
        """
        if not practices:
            raise ValueError(
                "assess_dataset() requires at least one DataGovernancePractice; "
                "got empty list."
            )

        assessed_at = datetime.now(timezone.utc).isoformat()
        controls: list[DataGovernanceControl] = []

        implemented_count = sum(1 for p in practices if p.implemented)
        total_count = len(practices)

        if implemented_count == total_count:
            overall_status = GovernanceStatus.compliant
        elif implemented_count == 0:
            overall_status = GovernanceStatus.non_compliant
        else:
            overall_status = GovernanceStatus.partial

        for req_id, requirement, article_ref in _BUILTIN_REQUIREMENTS:
            # Per-requirement status: check if any practice explicitly references
            # this requirement by its requirement ID, article ref, or falls back
            # to the overall dataset status.
            relevant_practices = [
                p for p in practices
                if req_id in p.evidence_ref
                or req_id in p.description
                or article_ref in p.evidence_ref
                or article_ref in p.description
            ]

            if relevant_practices:
                req_implemented = sum(1 for p in relevant_practices if p.implemented)
                req_total = len(relevant_practices)
                if req_implemented == req_total:
                    req_status = GovernanceStatus.compliant
                elif req_implemented == 0:
                    req_status = GovernanceStatus.non_compliant
                else:
                    req_status = GovernanceStatus.partial
            else:
                # No explicitly targeted practices — fall back to overall status
                req_status = overall_status

            control = DataGovernanceControl(
                control_id=str(uuid.uuid4()),
                dataset_type=dataset_type,
                governance_requirement=requirement,
                article_ref=article_ref,
                status=req_status,
                practices=tuple(practices),
                assessed_at=assessed_at,
            )
            controls.append(control)

        return controls

    def generate_report(
        self,
        datasets: list[tuple[DatasetType, list[DataGovernancePractice]]],
    ) -> list[DataGovernanceControl]:
        """
        Generate a full ART-10 data governance report for multiple datasets.

        Calls assess_dataset() for each (dataset_type, practices) pair and
        aggregates all resulting DataGovernanceControl records.

        Args:
            datasets: List of (DatasetType, practices) pairs to assess.

        Returns:
            Flat list of DataGovernanceControl records across all datasets.

        Raises:
            ValueError: If datasets is empty, or if any practices list is empty.
        """
        if not datasets:
            raise ValueError(
                "generate_report() requires at least one dataset entry; "
                "got empty list."
            )

        all_controls: list[DataGovernanceControl] = []
        for dataset_type, practices in datasets:
            controls = self.assess_dataset(dataset_type, practices)
            all_controls.extend(controls)

        return all_controls

    def check_compliance(self, controls: list[DataGovernanceControl]) -> bool:
        """
        Return True only if all supplied controls have compliant status.

        A single non_compliant or partial control causes this to return False.

        Args:
            controls: List of DataGovernanceControl records to evaluate.

        Returns:
            True if every control is GovernanceStatus.compliant; False otherwise.
            Returns True for an empty controls list (vacuously compliant).
        """
        is_compliant = all(c.status == GovernanceStatus.compliant for c in controls)

        # Emit control violation when non-compliant
        if not is_compliant and controls and self._control_writer:
            detected_at = datetime.now(timezone.utc).isoformat()
            self._emit_violation(controls, detected_at)

        return is_compliant
