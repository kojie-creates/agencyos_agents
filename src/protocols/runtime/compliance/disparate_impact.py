"""
CFPB Disparate Impact Testing Methodology — WQ-UNI-101.

Defines a disparate impact testing methodology satisfying:
  - CFPB Circular 2023-03 (AI/ML models in credit decisioning)
  - Equal Credit Opportunity Act (ECOA) / Regulation B §1002.6(b)

Key design constraints:
  - No protected class attributes are stored as model inputs (ECOA §701(a)).
    This module operates on pre-computed group-level approval rates supplied by
    the caller, not on raw subject records containing protected class attributes.
  - Protected class enumeration is drawn from Regulation B §1002.6(b)(1)-(9).
  - Adverse impact ratio threshold is 0.80 (four-fifths rule), per EEOC Uniform
    Guidelines 29 CFR §1607.4(D), adopted in CFPB fair lending examination
    guidance and SR 11-7 model risk management.
  - Testing cadence is quarterly (CADENCE_DAYS = 90) per SR 11-7 and CFPB
    examination readiness expectations.
  - Adverse findings produce a DisparateImpactFinding that carries a
    control_violation_ref for downstream routing to the WQ-UNI-007 control
    violation alerting path. This module does not import from WQ-UNI-007
    directly — the finding is structured for the caller to route.
  - decision_explanation_ref links to Decision Explanation Engine (WQ-UNI-005)
    outputs for decision-level analysis.

Integration:
  - Upstream: caller supplies group_approval_rates dict (str -> float) for a
    specific model_id and decision_type. Rates are 0.0–1.0.
  - Downstream: DisparateImpactFinding emitted to caller → WQ-UNI-007 alerting
    path when adverse_impact_ratio < ADVERSE_IMPACT_THRESHOLD.

Cross-domain surface (EU AI Act Article 10):
  The EU AI Act Article 10 data governance requirements for bias examination
  (bias_examination, statistical_representativeness, data_gaps_identification)
  share a conceptual surface with this module. Both operate on aggregate
  group metrics rather than individual subject records. A future
  GroupDisparityTester interface could be implemented by both the CFPB
  disparate impact engine and an EU AI Act Article 10 compliance module to
  enable cross-jurisdictional fairness testing from a single engine.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Quarterly testing cadence in days (SR 11-7 / CFPB examination readiness).
CADENCE_DAYS: int = 90

#: Four-fifths rule threshold per EEOC Uniform Guidelines 29 CFR §1607.4(D).
ADVERSE_IMPACT_THRESHOLD: float = 0.80

#: Regulatory references attached to every finding.
REGULATORY_REFS: tuple[str, ...] = (
    "CFPB Circular 2023-03",
    "ECOA §701(a)",
    "Regulation B §1002.6(b)",
    "EEOC Uniform Guidelines 29 CFR §1607.4(D)",
)


# ---------------------------------------------------------------------------
# Protected class enumeration — Regulation B §1002.6(b)(1)-(9)
# ---------------------------------------------------------------------------

class ProtectedClass(str, Enum):
    """
    Protected classes under Regulation B §1002.6(b).

    Creditors may not discriminate on the basis of any of these characteristics
    in any aspect of a credit transaction (§1002.4(a)).

    IMPORTANT: These values identify the group dimension being tested in
    aggregate approval-rate analysis. They do NOT represent individual-level
    subject attributes. No individual's protected class attribute is stored or
    inferred by this module.
    """
    RACE = "race"
    COLOR = "color"
    RELIGION = "religion"
    NATIONAL_ORIGIN = "national_origin"
    SEX = "sex"
    MARITAL_STATUS = "marital_status"
    AGE = "age"
    PUBLIC_ASSISTANCE_INCOME = "public_assistance_income"
    EXERCISE_OF_ECOA_RIGHTS = "exercise_of_ecoa_rights"


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class DisparateImpactInputError(ValueError):
    """
    Raised when input to the disparate impact tester is invalid.

    This is always a failure state — inputs with missing or out-of-range
    group approval rates are never silently accepted.
    """


# ---------------------------------------------------------------------------
# Schema types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GroupApprovalRate:
    """
    Approval rate for a single group dimension value.

    Fields:
        group_label:     The group dimension label (e.g. "race:Black",
                         "sex:female"). Must not encode a subject's individual
                         identity — this is an aggregate population label.
        approval_rate:   Float in [0.0, 1.0]. Proportion of applications from
                         this group that were approved.
        sample_size:     Number of applications in this group. Must be >= 1.
    """
    group_label: str
    approval_rate: float
    sample_size: int

    def __post_init__(self) -> None:
        if not self.group_label:
            raise DisparateImpactInputError("group_label must be a non-empty string")
        if not (0.0 <= self.approval_rate <= 1.0):
            raise DisparateImpactInputError(
                f"approval_rate must be in [0.0, 1.0]; got {self.approval_rate!r} "
                f"for group '{self.group_label}'"
            )
        if self.sample_size < 1:
            raise DisparateImpactInputError(
                f"sample_size must be >= 1; got {self.sample_size!r} "
                f"for group '{self.group_label}'"
            )


@dataclass(frozen=True)
class DisparateImpactFinding:
    """
    An adverse finding produced when a group's approval rate falls below the
    four-fifths threshold relative to the most-favored group.

    This finding is the remediation trigger. The caller must route it to the
    WQ-UNI-007 control violation alerting path when remediation_required is True.

    Fields:
        finding_id:                  UUID4 string, unique per finding.
        test_id:                     The parent test run that produced this finding.
        tested_at:                   ISO8601 UTC timestamp of the test run.
        model_id:                    Identifier of the AI/ML model under test.
        decision_type:               Decision category (e.g. "credit_approval").
        protected_class_dimension:   The ProtectedClass dimension tested.
        most_favored_group_label:    Group label with the highest approval rate.
        most_favored_group_rate:     Approval rate of the most-favored group.
        affected_group_label:        Group label with the adverse finding.
        affected_group_rate:         Approval rate of the affected group.
        adverse_impact_ratio:        affected_group_rate / most_favored_group_rate.
        threshold_used:              The threshold applied (normally 0.80).
        regulatory_refs:             Tuple of governing regulatory citations.
        remediation_required:        True when adverse_impact_ratio < threshold_used.
        control_violation_ref:       Opaque string for WQ-UNI-007 routing. Callers
                                     must pass this to the violation alerting path.
        decision_explanation_ref:    Optional reference to a WQ-UNI-005 Decision
                                     Explanation Engine output for decision-level
                                     analysis. None if not yet linked.
    """
    finding_id: str
    test_id: str
    tested_at: str
    model_id: str
    decision_type: str
    protected_class_dimension: ProtectedClass
    most_favored_group_label: str
    most_favored_group_rate: float
    affected_group_label: str
    affected_group_rate: float
    adverse_impact_ratio: float
    threshold_used: float
    regulatory_refs: tuple[str, ...]
    remediation_required: bool
    control_violation_ref: str
    decision_explanation_ref: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "test_id": self.test_id,
            "tested_at": self.tested_at,
            "model_id": self.model_id,
            "decision_type": self.decision_type,
            "protected_class_dimension": self.protected_class_dimension.value,
            "most_favored_group_label": self.most_favored_group_label,
            "most_favored_group_rate": self.most_favored_group_rate,
            "affected_group_label": self.affected_group_label,
            "affected_group_rate": self.affected_group_rate,
            "adverse_impact_ratio": round(self.adverse_impact_ratio, 6),
            "threshold_used": self.threshold_used,
            "regulatory_refs": list(self.regulatory_refs),
            "remediation_required": self.remediation_required,
            "control_violation_ref": self.control_violation_ref,
            "decision_explanation_ref": self.decision_explanation_ref,
        }


@dataclass(frozen=True)
class DisparateImpactTestResult:
    """
    Result of a single disparate impact test run for one model, one decision
    type, and one protected class dimension.

    Fields:
        test_id:                     UUID4 string, unique per test run.
        tested_at:                   ISO8601 UTC timestamp.
        model_id:                    AI/ML model under test.
        decision_type:               Decision category tested.
        protected_class_dimension:   ProtectedClass dimension tested.
        group_rates:                 All GroupApprovalRate records evaluated.
        most_favored_group_label:    Group with highest approval rate.
        most_favored_group_rate:     Approval rate of the most-favored group.
        threshold_used:              Threshold applied (normally 0.80).
        findings:                    DisparateImpactFinding list. Empty = no
                                     adverse impact detected.
        adverse_impact_detected:     True when any finding was produced.
        regulatory_refs:             Governing regulatory citations.
        cadence_days:                Testing cadence in days.
    """
    test_id: str
    tested_at: str
    model_id: str
    decision_type: str
    protected_class_dimension: ProtectedClass
    group_rates: tuple[GroupApprovalRate, ...]
    most_favored_group_label: str
    most_favored_group_rate: float
    threshold_used: float
    findings: tuple[DisparateImpactFinding, ...]
    adverse_impact_detected: bool
    regulatory_refs: tuple[str, ...]
    cadence_days: int

    def to_dict(self) -> dict:
        return {
            "test_id": self.test_id,
            "tested_at": self.tested_at,
            "model_id": self.model_id,
            "decision_type": self.decision_type,
            "protected_class_dimension": self.protected_class_dimension.value,
            "group_rates": [
                {
                    "group_label": gr.group_label,
                    "approval_rate": gr.approval_rate,
                    "sample_size": gr.sample_size,
                }
                for gr in self.group_rates
            ],
            "most_favored_group_label": self.most_favored_group_label,
            "most_favored_group_rate": self.most_favored_group_rate,
            "threshold_used": self.threshold_used,
            "findings": [f.to_dict() for f in self.findings],
            "adverse_impact_detected": self.adverse_impact_detected,
            "regulatory_refs": list(self.regulatory_refs),
            "cadence_days": self.cadence_days,
        }


# ---------------------------------------------------------------------------
# Core methodology — four-fifths rule
# ---------------------------------------------------------------------------

def run_disparate_impact_test(
    model_id: str,
    decision_type: str,
    protected_class_dimension: ProtectedClass,
    group_rates: List[GroupApprovalRate],
    *,
    threshold: float = ADVERSE_IMPACT_THRESHOLD,
    decision_explanation_ref: Optional[str] = None,
    tested_at: Optional[str] = None,
) -> DisparateImpactTestResult:
    """
    Execute the four-fifths rule disparate impact test for a given model,
    decision type, and protected class dimension.

    The caller supplies pre-computed group approval rates. This function
    applies the four-fifths rule: a group's adverse impact ratio is
    (group_approval_rate / most_favored_group_rate). Any ratio below the
    threshold generates a DisparateImpactFinding.

    IMPORTANT: No individual-level protected class data is accepted or
    processed. The caller is responsible for computing aggregate group
    approval rates in a manner that does not store protected class attributes
    as model inputs, per ECOA §701(a).

    Args:
        model_id:                   Identifier of the model under test.
        decision_type:              Decision category (e.g. "credit_approval").
        protected_class_dimension:  ProtectedClass dimension being tested.
        group_rates:                List of GroupApprovalRate records. Must
                                    contain at least 2 groups for the test to
                                    be meaningful; must not be empty.
        threshold:                  Adverse impact ratio threshold. Defaults to
                                    ADVERSE_IMPACT_THRESHOLD (0.80).
        decision_explanation_ref:   Optional reference to a WQ-UNI-005 Decision
                                    Explanation Engine output.
        tested_at:                  ISO8601 UTC timestamp override. If None,
                                    the current UTC time is used.

    Returns:
        DisparateImpactTestResult — carries all findings and group rate data.

    Raises:
        DisparateImpactInputError: If group_rates is empty, model_id or
            decision_type is blank, or any GroupApprovalRate is invalid.
    """
    if not model_id:
        raise DisparateImpactInputError("model_id must be a non-empty string")
    if not decision_type:
        raise DisparateImpactInputError("decision_type must be a non-empty string")
    if not group_rates:
        raise DisparateImpactInputError(
            "group_rates must contain at least one GroupApprovalRate record"
        )
    if not (0.0 < threshold <= 1.0):
        raise DisparateImpactInputError(
            f"threshold must be in (0.0, 1.0]; got {threshold!r}"
        )

    now = tested_at or datetime.now(timezone.utc).isoformat()
    test_id = str(uuid.uuid4())

    # Identify the most-favored group (highest approval rate).
    most_favored = max(group_rates, key=lambda gr: gr.approval_rate)
    most_favored_rate = most_favored.approval_rate

    # If the most-favored group rate is zero, no ratio can be computed —
    # this represents a degenerate input where no group was approved.
    if most_favored_rate == 0.0:
        raise DisparateImpactInputError(
            "All groups have an approval_rate of 0.0; adverse impact ratio "
            "is undefined when no group was approved."
        )

    # Apply four-fifths rule to every group.
    findings: list[DisparateImpactFinding] = []
    for gr in group_rates:
        ratio = gr.approval_rate / most_favored_rate
        remediation_required = ratio < threshold
        if remediation_required:
            finding = DisparateImpactFinding(
                finding_id=str(uuid.uuid4()),
                test_id=test_id,
                tested_at=now,
                model_id=model_id,
                decision_type=decision_type,
                protected_class_dimension=protected_class_dimension,
                most_favored_group_label=most_favored.group_label,
                most_favored_group_rate=most_favored_rate,
                affected_group_label=gr.group_label,
                affected_group_rate=gr.approval_rate,
                adverse_impact_ratio=ratio,
                threshold_used=threshold,
                regulatory_refs=REGULATORY_REFS,
                remediation_required=True,
                control_violation_ref=(
                    f"CFPB-DI-{test_id[:8]}-{gr.group_label[:16].replace(' ', '_')}"
                ),
                decision_explanation_ref=decision_explanation_ref,
            )
            findings.append(finding)

    return DisparateImpactTestResult(
        test_id=test_id,
        tested_at=now,
        model_id=model_id,
        decision_type=decision_type,
        protected_class_dimension=protected_class_dimension,
        group_rates=tuple(group_rates),
        most_favored_group_label=most_favored.group_label,
        most_favored_group_rate=most_favored_rate,
        threshold_used=threshold,
        findings=tuple(findings),
        adverse_impact_detected=len(findings) > 0,
        regulatory_refs=REGULATORY_REFS,
        cadence_days=CADENCE_DAYS,
    )
