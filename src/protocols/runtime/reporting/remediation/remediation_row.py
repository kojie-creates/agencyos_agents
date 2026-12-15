"""RemediationRow and supporting dataclasses for auditor-grade compliance reports.

Implements the canonical schema from
``context/schemas/violations_remediation_schema.md`` (WQ-VIO-101).

Each dataclass is immutable (frozen=True) — status is computed, never
author-hand-written.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional


# ---------------------------------------------------------------------------
# 1.4 ContainmentAction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ContainmentAction:
    """Immediate steps to halt blast radius of a violation."""

    action_taken: str
    action_owner: str
    initiated_at: str  # ISO8601 UTC
    completed_at: str | None = None
    blast_radius_halted: bool = False
    artifacts: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 1.5 CorrectiveAction
# ---------------------------------------------------------------------------

CorrectiveActionType = Literal[
    "code_change",
    "config_update",
    "retraining",
    "policy_change",
    "data_deletion",
    "access_revocation",
    "disclosure",
    "other",
]


@dataclass(frozen=True)
class CorrectiveAction:
    """The fix applied to address a violation."""

    action_type: CorrectiveActionType
    description: str
    action_owner: str
    due_by: str  # ISO8601 UTC; article-driven (see Section 3 of schema)
    started_at: str  # ISO8601 UTC
    completed_at: str | None = None
    change_references: list[str] = field(default_factory=list)
    artifacts: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 1.6 Verification
# ---------------------------------------------------------------------------

VerificationMethod = Literal[
    "test_run",
    "replay",
    "witness_attestation",
    "independent_audit",
    "external_assessment",
]

VerificationResult = Literal["pass", "fail", "inconclusive"]


@dataclass(frozen=True)
class Verification:
    """Proof that the corrective action worked.

    Separation-of-Duties enforcement: ``performed_by`` MUST be different from
    the corresponding ``CorrectiveAction.action_owner``.  The cross-check
    is performed at the wiring layer (report builder / integration level)
    per schema Section 6 open question 2.
    """

    method: VerificationMethod
    performed_by: str
    performed_at: str  # ISO8601 UTC
    evidence_refs: list[str] = field(default_factory=list)
    result: VerificationResult = "inconclusive"
    notes: str | None = None

    def __post_init__(self) -> None:
        # SoD enforcement cross-check marker.
        # The actual comparison against CorrectiveAction.action_owner happens
        # in the report builder wiring layer.  See schema §6 question 2.
        pass


# ---------------------------------------------------------------------------
# 1.7 RecurrencePrevention
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RecurrencePrevention:
    """Process / policy / control changes preventing re-occurrence."""

    preventive_actions: list[str] = field(default_factory=list)
    owner: str = ""
    implemented_at: str | None = None  # ISO8601 UTC; null until implemented
    monitoring_plan: str = ""


# ---------------------------------------------------------------------------
# 1.8 RegulatorDisclosure
# ---------------------------------------------------------------------------

DisclosureStatus = Literal["required", "scheduled", "disclosed", "acknowledged"]


@dataclass(frozen=True)
class RegulatorDisclosure:
    """Record of regulator notification for reportable incidents."""

    regulator_body: str
    jurisdiction: str
    required_by: str  # ISO8601 UTC deadline (article-driven, see §3)
    disclosed_at: str | None = None
    disclosure_ref: str | None = None
    status: DisclosureStatus = "required"


# ---------------------------------------------------------------------------
# 1.9 ClosureSignoff
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClosureSignoff:
    """Who approved closure (with cryptographic witness attestation)."""

    signed_by: str
    signed_at: str  # ISO8601 UTC
    signature_ref: str  # witness attestation hash


# ---------------------------------------------------------------------------
# 1.3 AffectedScope
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AffectedScope:
    """Workflows / users / data subjects / systems impacted by the violation."""

    workflow_ids: list[str] = field(default_factory=list)
    user_count: int = 0
    data_subjects: int = 0
    system_ids: list[str] | None = None
    time_window: dict | None = None  # {start_iso, end_iso}
    jurisdiction_codes: list[str] | None = None


# ---------------------------------------------------------------------------
# Detection mechanism enum
# ---------------------------------------------------------------------------

DetectionMethod = Literal[
    "admissibility_gate",
    "drift_detection",
    "audit_log_review",
    "user_report",
    "external_disclosure",
    "regulator_inquiry",
    "red_team_exercise",
]

RootCauseCategory = Literal[
    "process",
    "config",
    "training_data",
    "deployment",
    "third_party",
    "unknown",
]

SeverityLevel = Literal["HIGH", "MEDIUM", "LOW"]

RemediationStatus = Literal[
    "open", "contained", "corrected", "verified", "closed"
]


# ---------------------------------------------------------------------------
# 1.1 RemediationRow
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RemediationRow:
    """A single per-violation remediation row.

    **Status is computed, not author-set.**  Call ``compute_status()`` to
    derive the lifecycle state from sub-object presence and values.

    All timestamps MUST be ISO8601 UTC.
    """

    # -- Required fields (no defaults) --
    violation_id: str
    article_ref: str
    obligation_summary: str
    breach_description: str
    detected_at: str
    detected_by: DetectionMethod
    severity: SeverityLevel
    affected_scope: AffectedScope
    root_cause_category: RootCauseCategory

    # -- Optional sub-objects --
    containment_action: ContainmentAction | None = None
    corrective_action: CorrectiveAction | None = None
    verification: Verification | None = None
    recurrence_prevention: RecurrencePrevention | None = None

    # -- Lifecycle --
    status: RemediationStatus = "open"
    closure_signoff: ClosureSignoff | None = None

    # -- Cross-reference --
    evidence_bundle_ref: str = ""

    # -- Disclosure --
    regulator_disclosure: RegulatorDisclosure | None = None

    # -- Schema version --
    schema_version: str = "1.0"

    def compute_status(self) -> str:
        """Compute lifecycle status from sub-object presence (Section 2).

        Section 2 lifecycle::

            open
              -> contained     (ContainmentAction.completed_at + blast_radius_halted)
                -> corrected   (CorrectiveAction.completed_at)
                  -> verified  (Verification.result == "pass")
                    -> closed  (ClosureSignoff present)
        """
        if self.closure_signoff is not None:
            return "closed"
        if self.verification is not None and self.verification.result == "pass":
            return "verified"
        if self.corrective_action is not None and self.corrective_action.completed_at is not None:
            return "corrected"
        if (
            self.containment_action is not None
            and self.containment_action.completed_at is not None
            and self.containment_action.blast_radius_halted
        ):
            return "contained"
        return "open"
