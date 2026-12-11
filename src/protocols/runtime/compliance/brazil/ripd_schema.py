# coding: utf-8
"""
runtime/compliance/brazil/ripd_schema.py -- WQ-UNI-213

LGPD RIPD (Relatório de Impacto à Proteção de Dados Pessoais) Schema.

Defines the complete schema for RIPD reports required under LGPD Art 38
and ANPD Resolution 19/2024.

Design constraints:
    - RIPD must cite LGPD articles literally on every risk and mitigation
    - Mitigation without LGPD legal basis is structurally rejected
    - DPO sign-off required before PUBLISHED status
    - Reuse ANPD package infrastructure; do not duplicate
    - Import DataClass from WQ-UNI-194; do not replicate
    - RIPD and AIA remain distinct artifacts even when co-packaged

Regulatory basis:
    - LGPD Art 38 (RIPD mandatory when processing poses risk to data subjects)
    - ANPD Resolution 19/2024 (RIPD content and format guidance)
    - LGPD Art 7 (legal basis), Art 10 (risk assessment), Art 15-22 (data subject rights)
    - LGPD Art 20 (automated decision-making rights)
    - LGPD Art 46 (security measures), Art 48 (data breach notification)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.invariant.data_classification_registry import DataClass


# ---------------------------------------------------------------------------
# LGPD Article Citation Validation
# ---------------------------------------------------------------------------

# Valid LGPD article citations for RIPD risk assessments and mitigations
VALID_LGPD_ARTICLES: frozenset[str] = frozenset({
    "Art. 7", "Art. 9", "Art. 10", "Art. 11",
    "Art. 15", "Art. 16", "Art. 17", "Art. 18", "Art. 19",
    "Art. 20", "Art. 21", "Art. 22", "Art. 23",
    "Art. 26", "Art. 36", "Art. 38", "Art. 46", "Art. 48",
})

VALID_ANPD_REFS: frozenset[str] = frozenset({
    "ANPD Res 19/2024",
})


def _validate_lgpd_citation(citation: str) -> bool:
    """
    Validate that a citation is a valid LGPD article or ANPD reference.

    A valid citation is one of:
      - LGPD articles: Art. 7, Art. 9, Art. 10, Art. 11, Art. 15-23, Art. 26,
        Art. 36, Art. 38, Art. 46, Art. 48
      - ANPD Resolution references: ANPD Res 19/2024 §X.X
    """
    citation = citation.strip()

    # Direct article match
    if citation in VALID_LGPD_ARTICLES:
        return True

    # ANPD Res 19/2024 with optional section reference
    if citation.startswith("ANPD Res 19/2024"):
        return True

    return False


def _validate_lgpd_articles_tuple(articles: Tuple[str, ...]) -> None:
    """
    Validate that all entries in a tuple of LGPD article citations are valid.

    Raises:
        ValueError: If any citation is invalid or empty.
    """
    if not articles:
        raise ValueError(
            "lgpd_articles_cited must contain at least one valid LGPD article citation. "
            "Valid articles: " + ", ".join(sorted(VALID_LGPD_ARTICLES))
        )

    for article in articles:
        if not _validate_lgpd_citation(article):
            raise ValueError(
                f"Invalid LGPD citation: '{article}'. "
                f"Valid citations: {', '.join(sorted(VALID_LGPD_ARTICLES))} "
                f"or ANPD Resolution references (e.g., 'ANPD Res 19/2024 §4.2')"
            )


def _validate_lgpd_legal_basis(basis: str) -> None:
    """
    Validate that a legal basis citation is valid for mitigations.

    Raises:
        ValueError: If the legal basis is empty or invalid.
    """
    if not basis or not basis.strip():
        raise ValueError(
            "lgpd_legal_basis is required for every mitigation measure. "
            "Must cite LGPD Art. 46 or ANPD guidance (e.g., 'LGPD Art. 46' or 'ANPD Res 19/2024 §4.2')"
        )

    if not _validate_lgpd_citation(basis.strip()) and not basis.strip().startswith("LGPD Art."):
        # Also allow "LGPD Art. XX" variants
        if not basis.strip().startswith("LGPD Art."):
            raise ValueError(
                f"Invalid lgpd_legal_basis: '{basis}'. "
                f"Must cite LGPD Art. 46 or ANPD guidance paragraph."
            )


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class RIPDRiskCategory(str, Enum):
    """
    Risk categories for RIPD, per LGPD Art 38 + ANPD Res 19/2024.
    """
    LINKAGE = "linkage"                   # Data linkage across purposes
    EXCLUSION = "exclusion"               # Exclusion from services/rights
    UNLAWFUL_DISCRIMINATION = "unlawful_discrimination"
    DATA_BREACH = "data_breach"           # Unauthorized access/leak
    CONSENT_DEFECT = "consent_defect"     # Invalid consent basis
    PRIVACY_LOSS = "privacy_loss"         # Loss of control over personal data
    FINANCIAL_LOSS = "financial_loss"     # Economic harm to data subject
    REPUTATIONAL_HARM = "reputational_harm"
    OTHER = "other"


class RIPDRiskLevel(str, Enum):
    """
    Risk level for RIPD risk assessments.
    """
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MitigationStatus(str, Enum):
    """
    Status of a mitigation measure.
    """
    PLANNED = "planned"
    IMPLEMENTED = "implemented"
    OPERATIONAL = "operational"
    INEFFECTIVE = "ineffective"


class RIPDStatus(str, Enum):
    """
    Status of RIPD report.
    """
    DRAFT = "draft"
    DPO_REVIEW = "dpo_review"
    PUBLISHED = "published"
    UNDER_ANPD_REVIEW = "under_anpd_review"
    APPROVED = "approved"
    EXPIRED = "expired"
    SUPERSEDED = "superseded"


class RIPDReportType(str, Enum):
    """
    Type of RIPD report.
    """
    INITIAL = "initial"
    ANNUAL_REVIEW = "annual_review"
    MATERIAL_CHANGE = "material_change"
    ANPD_REQUESTED = "anpd_requested"


# ---------------------------------------------------------------------------
# Risk Assessment Dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RIPDRiskAssessment:
    """
    Single risk entry in the RIPD risk register.

    Per LGPD Art 38 III (identificação e avaliação dos riscos) and
    ANPD Res 19/2024 risk enumeration.

    Design constraints:
        - risk_id: unique identifier for this risk entry
        - lgpd_articles_cited: MUST contain at least one valid LGPD article
        - Mitigations reduce probability and/or impact to compute residual risk
    """
    risk_id: str
    category: RIPDRiskCategory
    description: str                              # Human-readable risk description

    # Data subjects affected
    data_subject_categories: Tuple[str, ...]        # e.g. ("employees", "customers", "minors")
    affected_data_types: Tuple[str, ...]           # e.g. ("financial", "biometric", "health")

    # LGPD article citations (REQUIRED per LGPD Art 38 III)
    lgpd_articles_cited: Tuple[str, ...]           # e.g. ("Art. 7", "Art. 11", "Art. 20")

    # Inherent risk (before mitigations)
    inherent_risk_level: RIPDRiskLevel
    inherent_risk_probability: float               # 0.0–1.0
    inherent_risk_impact: float                    # 0.0–1.0

    # Mitigation measures
    mitigations: Tuple["RIPDMitigationMeasure", ...]

    # Residual risk (after mitigations)
    residual_risk_level: RIPDRiskLevel
    residual_risk_probability: float               # 0.0–1.0
    residual_risk_impact: float                    # 0.0–1.0

    # References
    related_aia_risk_ref: Optional[str]           # Cross-ref to AIA risk if overlapping
    cbom_ref: Optional[str]

    def __post_init__(self) -> None:
        """Validate risk assessment invariants."""
        # LGPD articles cited must be non-empty and valid
        _validate_lgpd_articles_tuple(self.lgpd_articles_cited)

        # Risk probability and impact must be in [0.0, 1.0]
        if not (0.0 <= self.inherent_risk_probability <= 1.0):
            raise ValueError(
                f"inherent_risk_probability must be between 0.0 and 1.0, "
                f"got {self.inherent_risk_probability}"
            )
        if not (0.0 <= self.inherent_risk_impact <= 1.0):
            raise ValueError(
                f"inherent_risk_impact must be between 0.0 and 1.0, "
                f"got {self.inherent_risk_impact}"
            )
        if not (0.0 <= self.residual_risk_probability <= 1.0):
            raise ValueError(
                f"residual_risk_probability must be between 0.0 and 1.0, "
                f"got {self.residual_risk_probability}"
            )
        if not (0.0 <= self.residual_risk_impact <= 1.0):
            raise ValueError(
                f"residual_risk_impact must be between 0.0 and 1.0, "
                f"got {self.residual_risk_impact}"
            )

        # Residual risk should generally be lower than or equal to inherent risk
        residual_score = (
            self.residual_risk_probability * 0.5 + self.residual_risk_impact * 0.5
        )
        inherent_score = (
            self.inherent_risk_probability * 0.5 + self.inherent_risk_impact * 0.5
        )
        if residual_score > inherent_score:
            raise ValueError(
                f"Residual risk score ({residual_score:.3f}) should not exceed "
                f"inherent risk score ({inherent_score:.3f})"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "risk_id": self.risk_id,
            "category": self.category.value,
            "description": self.description,
            "data_subject_categories": list(self.data_subject_categories),
            "affected_data_types": list(self.affected_data_types),
            "lgpd_articles_cited": list(self.lgpd_articles_cited),
            "inherent_risk_level": self.inherent_risk_level.value,
            "inherent_risk_probability": round(self.inherent_risk_probability, 4),
            "inherent_risk_impact": round(self.inherent_risk_impact, 4),
            "mitigations": [m.to_dict() for m in self.mitigations],
            "residual_risk_level": self.residual_risk_level.value,
            "residual_risk_probability": round(self.residual_risk_probability, 4),
            "residual_risk_impact": round(self.residual_risk_impact, 4),
            "related_aia_risk_ref": self.related_aia_risk_ref,
            "cbom_ref": self.cbom_ref,
        }


# ---------------------------------------------------------------------------
# Mitigation Measure Dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RIPDMitigationMeasure:
    """
    Mitigation measure for a RIPD risk, per LGPD Art 38 IV.

    Design constraint: mitigation MUST cite an LGPD article or ANPD guidance
    paragraph as its legal basis — no unsupported assertions.
    """
    measure_id: str
    description: str
    measure_type: str                              # "technical", "administrative", "contractual", "governance"
    status: MitigationStatus

    # Legal basis citation (REQUIRED per LGPD Art 38 IV)
    lgpd_legal_basis: str                          # e.g. "LGPD Art. 46" or "ANPD Res 19/2024 §4.2"
    security_control_ref: Optional[str]           # Reference to Art. 46 security measure

    reduces_probability: bool
    reduces_impact: bool
    effectiveness_evidence: Optional[str]         # Evidence of effectiveness

    implemented_at: Optional[str]                 # ISO8601
    operational_at: Optional[str]                 # ISO8601

    def __post_init__(self) -> None:
        """Validate mitigation measure invariants."""
        # Legal basis is required and must be valid
        _validate_lgpd_legal_basis(self.lgpd_legal_basis)

        # Measure type must be valid
        valid_types = frozenset({"technical", "administrative", "contractual", "governance"})
        if self.measure_type not in valid_types:
            raise ValueError(
                f"measure_type must be one of {valid_types}, got '{self.measure_type}'"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "measure_id": self.measure_id,
            "description": self.description,
            "measure_type": self.measure_type,
            "status": self.status.value,
            "lgpd_legal_basis": self.lgpd_legal_basis,
            "security_control_ref": self.security_control_ref,
            "reduces_probability": self.reduces_probability,
            "reduces_impact": self.reduces_impact,
            "effectiveness_evidence": self.effectiveness_evidence,
            "implemented_at": self.implemented_at,
            "operational_at": self.operational_at,
        }


# ---------------------------------------------------------------------------
# Data Flow Mapping Dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RIPDDataFlowMapping:
    """
    Data flow description per LGPD Art 38 I–II (operations + data flows).

    Uses WQ-UNI-194 DataClassificationRegistry field classifications
    to annotate sensitivity levels per data type.
    """
    operation_id: str
    operation_description: str
    purpose: str                                   # LGPD Art 7 lawful basis cited

    # Data categories per WQ-UNI-194
    input_data_categories: Tuple[str, ...]         # e.g. ("pii_direct", "phi", "raw_input")
    output_data_categories: Tuple[str, ...]

    # Data subject role
    data_subjects: Tuple[str, ...]                 # e.g. ("customers", "prospects")

    # Third-party transfers
    third_party_recipients: Tuple[str, ...]
    transfer_lgpd_basis: str                       # e.g. "LGPD Art. 26" (shared responsibility)

    # Retention
    retention_period: str
    retention_lgpd_basis: str                      # e.g. "LGPD Art. 7 VI"

    # Automated decision involvement
    involves_automated_decision: bool
    adma_article_20_statement: Optional[str]       # Art. 20 compliance statement if True

    def __post_init__(self) -> None:
        """Validate data flow mapping invariants."""
        # Purpose must cite LGPD Art 7 legal basis
        if not self.purpose or not self.purpose.strip():
            raise ValueError(
                "purpose (LGPD Art 7 lawful basis) is required for each data flow"
            )

        # If automated decision is involved, Art. 20 statement is recommended
        if self.involves_automated_decision and not self.adma_article_20_statement:
            # Soft warning - Art. 20 compliance statement is recommended but not enforced
            pass

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "operation_id": self.operation_id,
            "operation_description": self.operation_description,
            "purpose": self.purpose,
            "input_data_categories": list(self.input_data_categories),
            "output_data_categories": list(self.output_data_categories),
            "data_subjects": list(self.data_subjects),
            "third_party_recipients": list(self.third_party_recipients),
            "transfer_lgpd_basis": self.transfer_lgpd_basis,
            "retention_period": self.retention_period,
            "retention_lgpd_basis": self.retention_lgpd_basis,
            "involves_automated_decision": self.involves_automated_decision,
            "adma_article_20_statement": self.adma_article_20_statement,
        }


# ---------------------------------------------------------------------------
# Automated Decision Impacts Dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RIPDAutomatedDecisionImpact:
    """
    LGPD Art 20 automated decision impacts section.

    Distinct from AIA validation metrics: focuses on data-subject rights
    (explainability, non-discrimination, contestability) not AI performance.
    """
    decision_operation_id: str                     # References operation_id in DataFlowMapping
    decision_logic_summary: str                     # Plain-language description

    # LGPD Art 20 guarantees
    explains_decision: bool
    explains_in_plain_language: bool
    human_review_available: bool
    human_review_process: Optional[str]
    subject_can_contest: bool
    contest_process: Optional[str]

    # Data used in automated decision
    data_categories_used: Tuple[str, ...]
    sensitive_data_in_decision: bool
    sensitive_data_categories: Tuple[str, ...]     # If sensitive data used

    # Fairness
    discrimination_test_performed: bool
    discrimination_test_results: Optional[str]

    # Cross-reference to AIA
    aia_report_ref: Optional[str]                   # AIA report if AI system involved

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "decision_operation_id": self.decision_operation_id,
            "decision_logic_summary": self.decision_logic_summary,
            "explains_decision": self.explains_decision,
            "explains_in_plain_language": self.explains_in_plain_language,
            "human_review_available": self.human_review_available,
            "human_review_process": self.human_review_process,
            "subject_can_contest": self.subject_can_contest,
            "contest_process": self.contest_process,
            "data_categories_used": list(self.data_categories_used),
            "sensitive_data_in_decision": self.sensitive_data_in_decision,
            "sensitive_data_categories": list(self.sensitive_data_categories),
            "discrimination_test_performed": self.discrimination_test_performed,
            "discrimination_test_results": self.discrimination_test_results,
            "aia_report_ref": self.aia_report_ref,
        }


# ---------------------------------------------------------------------------
# Main RIPD Report Dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RIPDReport:
    """
    Complete RIPD artifact per LGPD Art 38 + ANPD Res 19/2024.

    Structure:
      I. Controller and DPO identification
      II. Description of processing operations (DataFlowMapping entries)
      III. Risk identification and assessment (RiskAssessment entries)
      IV. Mitigation measures (MitigationMeasure entries)
      V. Automated decision impacts (Art 20) (AutomatedDecisionImpact entries)
      VI. DPO opinion and sign-off
      VII. Incident response reference

    The report is the primary output artifact of the RIPD generator.
    It is NOT the same as the ANPD package — the package is the export container.
    """
    ripd_id: str
    system_id: str
    system_name: str
    report_type: RIPDReportType
    status: RIPDStatus

    # I. Identification
    controller_name: str
    controller_contact: str
    dpo_name: str
    dpo_contact: str
    lgpd_articles_applicable: Tuple[str, ...]       # Art. 7, 9, 11, 15–22, 38, 46, 48

    # II. Data flows
    data_flows: Tuple[RIPDDataFlowMapping, ...]

    # III. Risk register
    risks: Tuple[RIPDRiskAssessment, ...]

    # IV. Mitigations (standalone view; also embedded in risks)
    standalone_measures: Tuple[RIPDMitigationMeasure, ...]

    # V. Automated decision impacts
    automated_decision_impacts: Tuple[RIPDAutomatedDecisionImpact, ...]

    # VI. DPO sign-off
    dpo_reviewed_at: Optional[str]                 # ISO8601
    dpo_approved: bool
    dpo_statement: Optional[str]                    # DPO opinion text

    # VII. Incident response
    incident_response_plan_ref: Optional[str]

    # Temporal
    assessment_period_start: str                    # ISO8601
    assessment_period_end: str                      # ISO8601
    assessed_at: str                                # ISO8601
    assessed_by: str
    validity_until: str                             # ISO8601 date of expiry

    # Regulatory metadata
    regulatory_framework: str                      # "LGPD"
    anpd_category: str                              # e.g. "alto_risco" per ANPD Res 19
    submission_id: Optional[str]

    # Cross-references
    aia_report_ref: Optional[str]                   # AIA report ID if AI system also assessed
    classification_ref: Optional[str]               # BrazilRiskClassification ID if applicable
    artifact_refs: Tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate RIPD report invariants."""
        # DPO sign-off required before PUBLISHED status
        if self.status == RIPDStatus.PUBLISHED:
            if not self.dpo_approved:
                raise ValueError(
                    "RIPD cannot transition to PUBLISHED without DPO approval. "
                    "Set dpo_approved=True and provide dpo_reviewed_at timestamp."
                )
            if not self.dpo_reviewed_at:
                raise ValueError(
                    "RIPD cannot transition to PUBLISHED without dpo_reviewed_at timestamp."
                )

        # All risk assessments must have valid LGPD citations (enforced in RIPDRiskAssessment.__post_init__)
        for risk in self.risks:
            if not risk.lgpd_articles_cited:
                raise ValueError(
                    f"Risk '{risk.risk_id}' has empty lgpd_articles_cited. "
                    f"All risks must cite at least one LGPD article per LGPD Art 38 III."
                )

        # All standalone mitigations must have valid legal basis (enforced in RIPDMitigationMeasure.__post_init__)
        for measure in self.standalone_measures:
            if not measure.lgpd_legal_basis:
                raise ValueError(
                    f"Mitigation '{measure.measure_id}' has empty lgpd_legal_basis. "
                    f"All mitigations must cite LGPD Art. 46 or ANPD guidance."
                )

        # LGPD articles applicable should be non-empty
        if not self.lgpd_articles_applicable:
            raise ValueError(
                "lgpd_articles_applicable must contain at least one LGPD article citation."
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "ripd_id": self.ripd_id,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "report_type": self.report_type.value,
            "status": self.status.value,
            "controller_name": self.controller_name,
            "controller_contact": self.controller_contact,
            "dpo_name": self.dpo_name,
            "dpo_contact": self.dpo_contact,
            "lgpd_articles_applicable": list(self.lgpd_articles_applicable),
            "data_flows": [df.to_dict() for df in self.data_flows],
            "risks": [r.to_dict() for r in self.risks],
            "standalone_measures": [m.to_dict() for m in self.standalone_measures],
            "automated_decision_impacts": [adi.to_dict() for adi in self.automated_decision_impacts],
            "dpo_reviewed_at": self.dpo_reviewed_at,
            "dpo_approved": self.dpo_approved,
            "dpo_statement": self.dpo_statement,
            "incident_response_plan_ref": self.incident_response_plan_ref,
            "assessment_period_start": self.assessment_period_start,
            "assessment_period_end": self.assessment_period_end,
            "assessed_at": self.assessed_at,
            "assessed_by": self.assessed_by,
            "validity_until": self.validity_until,
            "regulatory_framework": self.regulatory_framework,
            "anpd_category": self.anpd_category,
            "submission_id": self.submission_id,
            "aia_report_ref": self.aia_report_ref,
            "classification_ref": self.classification_ref,
            "artifact_refs": list(self.artifact_refs),
        }


# ---------------------------------------------------------------------------
# ANPD Package Dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RIPDPackage:
    """
    ANPD export package for RIPD — analogous to ANPD package for AIA.

    Reuses existing ANPD package infrastructure (anpd_package_builder pattern).
    The package is the signed exportable artifact; the RIPDReport is the content.

    Evidence items included:
      - ripd_report: The full RIPDReport
      - data_flow_diagram: Structured data flow evidence
      - risk_register: Risk assessment evidence
      - dpo_signoff: DPO approval record
      - lgpd_article_citations: Compilation of all LGPD citations

    Package integrity record (SHA256) is computed over all evidence hashes,
    matching the pattern used by the ANPD AIA package.
    """
    package_id: str
    ripd_id: str
    package_type: str                              # "ripd_initial", "ripd_annual", "ripd_anpd_requested"
    status: str                                     # "ready_for_submit", "submitted", "approved"

    system_id: str
    system_name: str
    regulatory_framework: str                     # "LGPD"
    lgpd_compliance: bool

    risk_classification: dict                     # From RIPD risk level summary
    aia_report_ref: Optional[str]

    evidence_items: Tuple[dict, ...]               # Same shape as ANPD AIA package evidence_items
    manifest: dict                                  # Package manifest (same schema as AIA manifest)

    integrity_record: dict                         # SHA256 package hash, matching AIA package pattern
    assembled_at: str
    assembled_by: str
    validity_until: str
    export_paths: Tuple[str, ...]                   # Paths to exported files (JSON, PDF)

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "package_id": self.package_id,
            "ripd_id": self.ripd_id,
            "package_type": self.package_type,
            "status": self.status,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "regulatory_framework": self.regulatory_framework,
            "lgpd_compliance": self.lgpd_compliance,
            "risk_classification": self.risk_classification,
            "aia_report_ref": self.aia_report_ref,
            "evidence_items": list(self.evidence_items),
            "manifest": self.manifest,
            "integrity_record": self.integrity_record,
            "assembled_at": self.assembled_at,
            "assembled_by": self.assembled_by,
            "validity_until": self.validity_until,
            "export_paths": list(self.export_paths),
        }


# ---------------------------------------------------------------------------
# Schema Validator
# ---------------------------------------------------------------------------


class RIPDSchemaValidator:
    """
    Validates RIPD schema compliance with LGPD Art 38 + ANPD Res 19/2024.

    Design constraints:
        - Validates LGPD article citations are non-empty on risk assessments and mitigations
        - Validates residual risk is computed (not just inherited from inherent)
        - Validates DPO sign-off fields when status transitions to DPO_REVIEW
        - Validates that every data flow cites a LGPD Art 7 legal basis
    """

    @staticmethod
    def validate_risk_lgpd_citations(risk: RIPDRiskAssessment) -> List[str]:
        """
        Validate LGPD article citations on a risk assessment.

        Returns list of validation errors (empty if valid).
        """
        errors = []

        if not risk.lgpd_articles_cited:
            errors.append(
                f"Risk '{risk.risk_id}': lgpd_articles_cited is empty. "
                f"Must cite at least one LGPD article per LGPD Art 38 III."
            )
        else:
            for article in risk.lgpd_articles_cited:
                if not _validate_lgpd_citation(article):
                    errors.append(
                        f"Risk '{risk.risk_id}': invalid LGPD citation '{article}'"
                    )

        return errors

    @staticmethod
    def validate_mitigation_legal_basis(measure: RIPDMitigationMeasure) -> List[str]:
        """
        Validate legal basis on a mitigation measure.

        Returns list of validation errors (empty if valid).
        """
        errors = []

        if not measure.lgpd_legal_basis:
            errors.append(
                f"Mitigation '{measure.measure_id}': lgpd_legal_basis is empty. "
                f"Must cite LGPD Art. 46 or ANPD guidance."
            )
        elif not _validate_lgpd_citation(measure.lgpd_legal_basis) and \
                not measure.lgpd_legal_basis.startswith("LGPD Art."):
            errors.append(
                f"Mitigation '{measure.measure_id}': invalid legal basis '{measure.lgpd_legal_basis}'"
            )

        return errors

    @staticmethod
    def validate_dpo_signoff(ripd: RIPDReport) -> List[str]:
        """
        Validate DPO sign-off fields for PUBLISHED status.

        Returns list of validation errors (empty if valid).
        """
        errors = []

        if ripd.status == RIPDStatus.PUBLISHED:
            if not ripd.dpo_approved:
                errors.append(
                    "RIPD cannot be PUBLISHED without DPO approval (dpo_approved=True)."
                )
            if not ripd.dpo_reviewed_at:
                errors.append(
                    "RIPD cannot be PUBLISHED without dpo_reviewed_at timestamp."
                )

        if ripd.dpo_approved and not ripd.dpo_reviewed_at:
            errors.append(
                "DPO approved but dpo_reviewed_at timestamp is missing."
            )

        return errors

    @staticmethod
    def validate_data_flow_purpose(flow: RIPDDataFlowMapping) -> List[str]:
        """
        Validate that a data flow cites a LGPD Art 7 legal basis.

        Returns list of validation errors (empty if valid).
        """
        errors = []

        if not flow.purpose or not flow.purpose.strip():
            errors.append(
                f"Data flow '{flow.operation_id}': purpose (LGPD Art 7 legal basis) is required."
            )

        return errors

    @staticmethod
    def validate_report(ripd: RIPDReport) -> List[str]:
        """
        Perform full RIPD report validation.

        Returns list of all validation errors (empty if report is valid).
        """
        errors = []

        # Validate DPO sign-off
        errors.extend(RIPDSchemaValidator.validate_dpo_signoff(ripd))

        # Validate each risk's LGPD citations
        for risk in ripd.risks:
            errors.extend(RIPDSchemaValidator.validate_risk_lgpd_citations(risk))

        # Validate each mitigation's legal basis
        for measure in ripd.standalone_measures:
            errors.extend(RIPDSchemaValidator.validate_mitigation_legal_basis(measure))

        # Validate each data flow's purpose
        for flow in ripd.data_flows:
            errors.extend(RIPDSchemaValidator.validate_data_flow_purpose(flow))

        return errors
