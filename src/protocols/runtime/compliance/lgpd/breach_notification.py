# coding: utf-8
"""
LGPD Article 48 Breach Notification Workflow — WQ-UNI-215.

Intake module for LGPD Art. 48 breach notification workflows:
- BreachIncidentIntake — structured intake with validation
- BreachEvidenceItem — immutable evidence item record
- ANPDBreachPackage — assembled ANPD evidence package with ownership stamps
- Breach evidence assembly engine
- ImmutableEventLog emission functions
- Follow-up tracking and DPO routing helpers

Hard lines (never crossed):
  - OBEXGATE never files an ANPD breach notification — customer files via its own channel
  - OBEXGATE never physically notifies data subjects — customer delivers via its own channel
  - OBEXGATE never classifies a breach without a constructed incident — null incident is construction failure
  - OBEXGATE never skips the immutable audit trail — every state transition logged with trace_id binding
  - OBEXGATE never retains breach data beyond evidence assembly scope per WQ-UNI-191 and WQ-UNI-204
  - OBEXGATE never anonymizes or deletes breach records — audit trail preserved intact
  - OBEXGATE never authenticates data subjects — identity attestation is the customer's certification

Consequence ownership per WQ-UNI-176:
  Every BreachIncidentIntake carries consequence_owner, accountable_role, and ownership_basis
  stamps at construction time per WQ-UNI-176.

Design contract: context/governance/WQ-UNI-215_architect_design.md
"""

from __future__ import annotations

import enum
import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

# Import control violation writer from WQ-UNI-073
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
# Constants
# ---------------------------------------------------------------------------

#: ANPD notification deadline per ANPD Ordinance 11/2024 (72 hours).
ANPD_NOTIFICATION_WINDOW_HOURS: int = 72

#: WQ-UNI-411 UCL-021 violation type identifier.
UCL021_VIOLATION_TYPE = "lgpd_art48_breach_notification_violation"

#: WQ-UNI-411 UCL-021 rule identifier.
UCL021_RULE_ID = "lgpd_art48_anpd_notification_window"

#: WQ-UNI-411 UCL-021 control identifier.
UCL021_CONTROL_ID = "UCL-021"

#: Delivery channel values for data subject notification delivery records.
NOTIFICATION_CHANNELS: frozenset[str] = frozenset({
    "email",
    "portal",
    "written",
    "certified_mail",
})

#: Valid likely_harm_to_subjects values.
VALID_HARM_LEVELS: frozenset[str] = frozenset({
    "none",
    "low",
    "medium",
    "high",
    "critical",
})

#: WQ-UNI-176 consequence ownership map per severity.
#: Maps severity -> (consequence_owner, accountable_role, ownership_basis).
BREACH_CONSEQUENCE_OWNER_MAP: Dict[str, Tuple[str, str, str]] = {
    "CRITICAL": (
        "Encarregado",
        "LegalComplianceLead",
        "WQ-UNI-215: Art.48 CRITICAL breach — Encarregado files ANPD notification; LegalComplianceLead assesses harm",
    ),
    "HIGH": (
        "Encarregado",
        "LegalComplianceLead",
        "WQ-UNI-215: Art.48 HIGH breach — Encarregado coordinates ANPD notification; LegalComplianceLead assesses harm",
    ),
    "MEDIUM": (
        "LegalComplianceLead",
        "Encarregado",
        "WQ-UNI-215: Art.48 MEDIUM breach — LegalComplianceLead assesses ANPD obligation; Encarregado reviews",
    ),
    "LOW": (
        "DataGovernanceLead",
        "LegalComplianceLead",
        "WQ-UNI-215: Art.48 LOW breach — DataGovernanceLead documents for ANPD; LegalComplianceLead reviews",
    ),
    "NEGLIGIBLE": (
        "DataGovernanceLead",
        "DataGovernanceLead",
        "WQ-UNI-215: Art.48 NEGLIGIBLE breach — DataGovernanceLead documents internally",
    ),
}

#: Evidence items required per severity per contract §4.1.
#: Maps severity -> tuple of required BreachEvidenceType values.
SEVERITY_EVIDENCE_MAP: Dict[str, Tuple[str, ...]] = {
    "NEGLIGIBLE": ("INCIDENT_REPORT", "CAUSAL_TRACE", "DATA_AFFECTED", "FOLLOWUP_LOG"),
    "LOW": ("INCIDENT_REPORT", "CAUSAL_TRACE", "DATA_AFFECTED", "FOLLOWUP_LOG", "ANPD_DRAFT"),
    "MEDIUM": (
        "INCIDENT_REPORT", "CAUSAL_TRACE", "DATA_AFFECTED", "FOLLOWUP_LOG",
        "ANPD_DRAFT", "HARM_ASSESSMENT", "DATA_SUBJECT_DRAFT",
    ),
    "HIGH": (
        "INCIDENT_REPORT", "CAUSAL_TRACE", "DATA_AFFECTED", "FOLLOWUP_LOG",
        "ANPD_DRAFT", "HARM_ASSESSMENT", "DATA_SUBJECT_DRAFT",
        "ROOT_CAUSE", "CONTAINMENT_STEPS", "THIRD_PARTY_NOTIFICATION",
    ),
    "CRITICAL": (
        "INCIDENT_REPORT", "CAUSAL_TRACE", "DATA_AFFECTED", "FOLLOWUP_LOG",
        "ANPD_DRAFT", "HARM_ASSESSMENT", "DATA_SUBJECT_DRAFT",
        "ROOT_CAUSE", "CONTAINMENT_STEPS", "THIRD_PARTY_NOTIFICATION",
        "DPO_ACKNOWLEDGEMENT",
    ),
}


# ---------------------------------------------------------------------------
# BreachCategory enum — per contract §1.2
# ---------------------------------------------------------------------------

class BreachCategory(str, enum.Enum):
    """
    Breach categories per LGPD Art. 48 triggers.

    Values (per contract §1.2):
        UNAUTHORIZED_ACCESS  — Art. 48, I — Unauthorized access to personal data
        DATA_LOSS            — Art. 48, II — Loss of personal data
        DATA_LEAK            — Art. 48, III — Data leak / exfiltration
        PROCESSING_VIOLATION — Art. 48 — Processing that violates LGPD
        THIRD_PARTY_BREACH   — Art. 48 — Third-party processor breach

    Default ANPD window for all categories: 72 hours per ANPD Ordinance 11/2024.
    """
    UNAUTHORIZED_ACCESS = "UNAUTHORIZED_ACCESS"
    DATA_LOSS = "DATA_LOSS"
    DATA_LEAK = "DATA_LEAK"
    PROCESSING_VIOLATION = "PROCESSING_VIOLATION"
    THIRD_PARTY_BREACH = "THIRD_PARTY_BREACH"


# ---------------------------------------------------------------------------
# BreachSeverity enum — per contract §1.3
# ---------------------------------------------------------------------------

class BreachSeverity(str, enum.Enum):
    """
    Severity classification for breach incidents.

    Derived from likely_harm_to_subjects at intake construction.
    Deterministic and auditable per contract §1.3.

    Values (per contract §1.3):
        CRITICAL    — likely_harm_to_subjects == "critical"
        HIGH        — likely_harm_to_subjects == "high"
        MEDIUM      — likely_harm_to_subjects == "medium"
        LOW         — likely_harm_to_subjects == "low"
        NEGLIGIBLE  — likely_harm_to_subjects == "none"
    """
    NEGLIGIBLE = "NEGLIGIBLE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


# ---------------------------------------------------------------------------
# BreachEvidenceType enum — per contract §2.4
# ---------------------------------------------------------------------------

class BreachEvidenceType(str, enum.Enum):
    """
    Breach evidence types per contract §2.4.

    Values:
        INCIDENT_REPORT             — Initial incident report (all severity)
        CAUSAL_TRACE                — Causal trace from enforcement decision (all severity)
        DATA_AFFECTED               — Description of data affected (all severity)
        HARM_ASSESSMENT             — Assessment of likely harm (MEDIUM+)
        ROOT_CAUSE                  — Root cause analysis (HIGH+)
        CONTAINMENT_STEPS           — Steps taken to contain breach (HIGH+)
        THIRD_PARTY_NOTIFICATION    — Third-party processor notification evidence (if third-party)
        ANPD_DRAFT                  — Draft ANPD notification (ANPD notification required)
        DATA_SUBJECT_DRAFT          — Draft data subject notification (data subject notification required)
        FOLLOWUP_LOG                — Follow-up actions taken (all severity)
        DPO_ACKNOWLEDGEMENT        — DPO acknowledgement of incident (CRITICAL, HIGH)
    """
    INCIDENT_REPORT = "INCIDENT_REPORT"
    CAUSAL_TRACE = "CAUSAL_TRACE"
    DATA_AFFECTED = "DATA_AFFECTED"
    HARM_ASSESSMENT = "HARM_ASSESSMENT"
    ROOT_CAUSE = "ROOT_CAUSE"
    CONTAINMENT_STEPS = "CONTAINMENT_STEPS"
    THIRD_PARTY_NOTIFICATION = "THIRD_PARTY_NOTIFICATION"
    ANPD_DRAFT = "ANPD_DRAFT"
    DATA_SUBJECT_DRAFT = "DATA_SUBJECT_DRAFT"
    FOLLOWUP_LOG = "FOLLOWUP_LOG"
    DPO_ACKNOWLEDGEMENT = "DPO_ACKNOWLEDGEMENT"


# ---------------------------------------------------------------------------
# Error types (contract §7)
# ---------------------------------------------------------------------------


class BreachIncidentConstructionError(ValueError):
    """
    Raised when BreachIncidentIntake construction fails validation.

    Triggers (per contract §7.1):
        - Null/empty required field at construction
        - Missing breach_categories (must have at least one)
        - Invalid likely_harm_to_subjects (not in VALID_HARM_LEVELS)
        - Missing ownership stamps (consequence_owner, accountable_role, ownership_basis)

    Attributes:
        field_name: The field that failed validation
        detail: Human-readable diagnostic
    """

    def __init__(self, field_name: str, detail: str) -> None:
        self.field_name: str = field_name
        self.detail: str = detail
        super().__init__(f"BreachIncidentIntake.{field_name}: {detail}")


class BreachEvidenceAssemblyError(ValueError):
    """
    Raised when evidence pack assembly fails.

    Triggers (per contract §7.2):
        - Required evidence item missing for the declared severity

    Attributes:
        incident_id: The incident whose assembly failed
        missing_evidence_type: The evidence type that is missing
        required_for_severity: The severity that requires this evidence type
    """

    def __init__(self, incident_id: str, missing_evidence_type: str, required_for_severity: str) -> None:
        self.incident_id: str = incident_id
        self.missing_evidence_type: str = missing_evidence_type
        self.required_for_severity: str = required_for_severity
        detail = (
            f"Evidence pack for incident {incident_id!r} is missing {missing_evidence_type!r} "
            f"which is required for severity {required_for_severity!r}"
        )
        super().__init__(detail)


class BreachFollowupOverdueError(RuntimeError):
    """
    Raised when a follow-up deadline is exceeded by 24 hours without completion record.

    Triggers (per contract §7.3):
        - Follow-up deadline exceeded by 24 hours without completion record

    Attributes:
        incident_id: The incident whose follow-up is overdue
        followup_type: The type of follow-up that is overdue
        overdue_since: ISO8601 UTC when the follow-up became overdue
        escalation_triggered: Whether escalation was triggered
    """

    def __init__(
        self,
        incident_id: str,
        followup_type: str,
        overdue_since: str,
        escalation_triggered: bool,
    ) -> None:
        self.incident_id: str = incident_id
        self.followup_type: str = followup_type
        self.overdue_since: str = overdue_since
        self.escalation_triggered: bool = escalation_triggered
        detail = (
            f"Follow-up {followup_type!r} for incident {incident_id!r} is overdue since {overdue_since!r}; "
            f"escalation_triggered={escalation_triggered}"
        )
        super().__init__(detail)


class BreachClassificationError(ValueError):
    """
    Raised when likely_harm_to_subjects is not one of the five enumerated values.

    Triggers (per contract §7.4):
        - likely_harm_to_subjects is not in VALID_HARM_LEVELS

    Attributes:
        field_name: The field that failed validation
        provided_value: The value that was provided
        allowed_values: The set of allowed values
    """

    def __init__(self, field_name: str, provided_value: str, allowed_values: frozenset) -> None:
        self.field_name: str = field_name
        self.provided_value: str = provided_value
        self.allowed_values: frozenset = allowed_values
        detail = (
            f"{field_name!r} must be one of {sorted(allowed_values)!r}; "
            f"got {provided_value!r}"
        )
        super().__init__(detail)


# ---------------------------------------------------------------------------
# BreachIncidentIntake — frozen intake dataclass per contract §1.1
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BreachIncidentIntake:
    """
    Immutable LGPD Art. 48 breach incident intake record.

    Constructed at breach incident intake. Once created, the record is
    immutable — any modification requires reconstruction with new incident_id.

    Fields (per contract §1.1):
        incident_id                — Unique identifier; UUID4 string; required
        system_id                  — AI system where breach occurred; required
        breach_description         — Narrative description of the breach; required
        data_subject_count         — Estimated number of affected data subjects; required
        breach_categories          — Categories affected (at least one required); required
        likely_harm_to_subjects     — "none" | "low" | "medium" | "high" | "critical"; required
        anpd_notification_required — True if ANPD notification is legally required; required
        data_subject_notification_required — True if data subject notification is required; required
        causal_context             — Full causal trace from EnforcementDecision; required
        trace_id                   — Runtime trace identifier; required
        reported_at                 — ISO8601 UTC when incident was reported; required
        reported_by                 — Customer role reporting the incident; required
        consequence_owner          — WQ-UNI-176: role owning downstream consequences; required
        accountable_role           — WQ-UNI-176: role with policy authority; required
        ownership_basis            — WQ-UNI-176: non-speculative grounding string; required

    Intake validation rules (per contract §1.1):
        - incident_id, system_id, reported_at must be non-empty
        - breach_categories must have at least one value
        - likely_harm_to_subjects must be in VALID_HARM_LEVELS
        - consequence_owner, accountable_role, ownership_basis must be present
    """

    incident_id: str
    system_id: str
    breach_description: str
    data_subject_count: int
    breach_categories: Tuple[BreachCategory, ...]
    likely_harm_to_subjects: str
    anpd_notification_required: bool
    data_subject_notification_required: bool
    causal_context: Dict[str, Any]
    trace_id: str
    reported_at: str
    reported_by: str
    consequence_owner: str
    accountable_role: str
    ownership_basis: str

    def __post_init__(self) -> None:
        """Validate intake invariants."""
        # Gate 1: required non-empty fields
        if not self.incident_id or not self.incident_id.strip():
            raise BreachIncidentConstructionError(
                field_name="incident_id",
                detail="required field cannot be empty",
            )
        if not self.system_id or not self.system_id.strip():
            raise BreachIncidentConstructionError(
                field_name="system_id",
                detail="required field cannot be empty",
            )
        if not self.reported_at or not self.reported_at.strip():
            raise BreachIncidentConstructionError(
                field_name="reported_at",
                detail="required field cannot be empty",
            )
        if not self.trace_id or not self.trace_id.strip():
            raise BreachIncidentConstructionError(
                field_name="trace_id",
                detail="required field cannot be empty",
            )

        # Gate 2: breach_categories must have at least one value
        if not self.breach_categories:
            raise BreachIncidentConstructionError(
                field_name="breach_categories",
                detail="at least one breach category is required",
            )

        # Gate 3: likely_harm_to_subjects must be in VALID_HARM_LEVELS
        if self.likely_harm_to_subjects not in VALID_HARM_LEVELS:
            raise BreachClassificationError(
                field_name="likely_harm_to_subjects",
                provided_value=self.likely_harm_to_subjects,
                allowed_values=VALID_HARM_LEVELS,
            )

        # Gate 4: consequence ownership stamps required per WQ-UNI-176
        if not self.consequence_owner or not self.consequence_owner.strip():
            raise BreachIncidentConstructionError(
                field_name="consequence_owner",
                detail="WQ-UNI-176: consequence_owner is required",
            )
        if not self.accountable_role or not self.accountable_role.strip():
            raise BreachIncidentConstructionError(
                field_name="accountable_role",
                detail="WQ-UNI-176: accountable_role is required",
            )
        if not self.ownership_basis or not self.ownership_basis.strip():
            raise BreachIncidentConstructionError(
                field_name="ownership_basis",
                detail="WQ-UNI-176: ownership_basis is required",
            )

    def anpd_deadline(self) -> str:
        """
        Compute the ANPD notification deadline: reported_at + 72 hours.

        Per ANPD Ordinance 11/2024: 72 hours for ANPD notification.

        Returns ISO8601 UTC timestamp of the deadline.
        """
        reported = datetime.fromisoformat(self.reported_at.replace("Z", "+00:00"))
        deadline = reported + timedelta(hours=ANPD_NOTIFICATION_WINDOW_HOURS)
        return deadline.isoformat()

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "incident_id": self.incident_id,
            "system_id": self.system_id,
            "breach_description": self.breach_description,
            "data_subject_count": self.data_subject_count,
            "breach_categories": [c.value for c in self.breach_categories],
            "likely_harm_to_subjects": self.likely_harm_to_subjects,
            "anpd_notification_required": self.anpd_notification_required,
            "data_subject_notification_required": self.data_subject_notification_required,
            "causal_context": dict(self.causal_context),
            "trace_id": self.trace_id,
            "reported_at": self.reported_at,
            "reported_by": self.reported_by,
            "consequence_owner": self.consequence_owner,
            "accountable_role": self.accountable_role,
            "ownership_basis": self.ownership_basis,
            "anpd_deadline": self.anpd_deadline(),
        }


# ---------------------------------------------------------------------------
# BreachEvidenceItem — frozen evidence item dataclass per contract §2.3
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BreachEvidenceItem:
    """
    Immutable evidence item within an ANPDBreachPackage.

    Each evidence item represents a discrete piece of supporting documentation
    for a breach incident.

    Fields (per contract §2.3):
        item_id         — Unique identifier; UUID4 string
        evidence_type   — Category of evidence; one of BreachEvidenceType values
        description     — Human-readable description of the evidence
        content_ref     — Path or identifier of the actual content
        generated_at    — ISO8601 UTC when this evidence was generated
        validity_start  — ISO8601 UTC start of validity window
        validity_end    — ISO8601 UTC end of validity window
        redacted        — True if WQ-UNI-194 redaction was applied
        content_hash    — SHA256 of content (64 hex chars)

    Evidence type taxonomy (per contract §2.4):
        INCIDENT_REPORT             — Initial incident report
        CAUSAL_TRACE                — Causal trace from enforcement decision
        DATA_AFFECTED               — Description of data affected
        HARM_ASSESSMENT             — Assessment of likely harm to data subjects
        ROOT_CAUSE                  — Root cause analysis
        CONTAINMENT_STEPS           — Steps taken to contain breach
        THIRD_PARTY_NOTIFICATION    — Third-party processor notification evidence
        ANPD_DRAFT                  — Draft ANPD notification (pre-filing)
        DATA_SUBJECT_DRAFT          — Draft data subject notification
        FOLLOWUP_LOG                — Follow-up actions taken
        DPO_ACKNOWLEDGEMENT        — DPO acknowledgement of incident
    """

    item_id: str
    evidence_type: str
    description: str
    content_ref: str
    generated_at: str
    validity_start: str
    validity_end: str
    redacted: bool = False
    content_hash: str = ""

    def __post_init__(self) -> None:
        """Validate evidence item invariants."""
        if not self.item_id or not self.item_id.strip():
            raise BreachEvidenceAssemblyError(
                incident_id=self.item_id,  # no incident_id yet, use item_id as fallback
                missing_evidence_type=self.evidence_type,
                required_for_severity="unknown",
            )
        if not self.evidence_type or not self.evidence_type.strip():
            raise BreachEvidenceAssemblyError(
                incident_id=self.item_id,
                missing_evidence_type="(unknown)",
                required_for_severity="unknown",
            )
        # Validate evidence_type is a valid BreachEvidenceType
        try:
            BreachEvidenceType(self.evidence_type)
        except ValueError:
            raise BreachEvidenceAssemblyError(
                incident_id=self.item_id,
                missing_evidence_type=self.evidence_type,
                required_for_severity="unknown",
            )
        if not self.content_ref or not self.content_ref.strip():
            raise BreachEvidenceAssemblyError(
                incident_id=self.item_id,
                missing_evidence_type=self.evidence_type,
                required_for_severity="unknown",
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "item_id": self.item_id,
            "evidence_type": self.evidence_type,
            "description": self.description,
            "content_ref": self.content_ref,
            "generated_at": self.generated_at,
            "validity_start": self.validity_start,
            "validity_end": self.validity_end,
            "redacted": self.redacted,
            "content_hash": self.content_hash,
        }


# ---------------------------------------------------------------------------
# ANPDBreachPackage — frozen evidence package dataclass per contract §2.2
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ANPDBreachPackage:
    """
    Immutable ANPD breach evidence package per contract §2.2.

    Assembled at evidence assembly boundary after WQ-UNI-194 redaction is applied.
    Carries WQ-UNI-176 consequence ownership stamps.

    Fields (per contract §2.2):
        package_id                    — Unique identifier; UUID4 string
        incident_id                   — Reference to the breach incident
        severity                      — BreachSeverity enum value
        system_id                     — AI system where breach occurred
        system_name                   — Human-readable system name
        breach_description            — Narrative description
        data_subject_count            — Estimated number of affected data subjects
        breach_categories             — Categories affected
        likely_harm_assessment         — Likely harm assessment string
        evidence_items                — Tuple of BreachEvidenceItem records
        causal_trace_ref              — trace_id of the enforcement decision
        assembled_at                  — ISO8601 UTC when pack was assembled
        assembled_by                  — Always "OBEXGATE" — automated assembly
        integrity_hash                — SHA256 of pack contents for tamper evidence
        anpd_notification_deadline    — ISO8601 UTC; 72 hours from reported_at
        data_subject_notification_deadline — ISO8601 UTC; "reasonable time"
        anpd_protocol_number          — Customer-supplied after filing (optional)
        filed_at                      — Customer-supplied filing timestamp (optional)
        filed_by                      — Customer role who filed (optional)
        consequence_owner             — WQ-UNI-176: role owning downstream consequences
        accountable_role              — WQ-UNI-176: role with policy authority
        ownership_basis               — WQ-UNI-176: non-speculative grounding string
    """

    package_id: str
    incident_id: str
    severity: str
    system_id: str
    system_name: str
    breach_description: str
    data_subject_count: int
    breach_categories: Tuple[str, ...]
    likely_harm_assessment: str
    evidence_items: Tuple[BreachEvidenceItem, ...]
    causal_trace_ref: str
    assembled_at: str
    assembled_by: str = "OBEXGATE"
    integrity_hash: str = ""
    anpd_notification_deadline: str = ""
    data_subject_notification_deadline: str = ""
    anpd_protocol_number: Optional[str] = None
    filed_at: Optional[str] = None
    filed_by: Optional[str] = None
    consequence_owner: str = ""
    accountable_role: str = ""
    ownership_basis: str = ""

    def __post_init__(self) -> None:
        """Validate package invariants and compute integrity hash."""
        if not self.package_id or not self.package_id.strip():
            raise BreachEvidenceAssemblyError(
                incident_id=self.incident_id,
                missing_evidence_type="package_id",
                required_for_severity=self.severity,
            )
        if not self.incident_id or not self.incident_id.strip():
            raise BreachEvidenceAssemblyError(
                incident_id="(unknown)",
                missing_evidence_type="incident_id",
                required_for_severity=self.severity,
            )

        # Validate evidence_items is a tuple
        if not isinstance(self.evidence_items, tuple):
            raise BreachEvidenceAssemblyError(
                incident_id=self.incident_id,
                missing_evidence_type="evidence_items (must be tuple)",
                required_for_severity=self.severity,
            )

        # Compute integrity hash if not provided
        if not self.integrity_hash:
            object.__setattr__(self, "integrity_hash", self._compute_integrity_hash())

    def _compute_integrity_hash(self) -> str:
        """
        Compute SHA256 hash of pack contents for tamper evidence.

        Hashes a deterministic canonical representation of the pack
        excluding the hash field itself.
        """
        content = {
            "package_id": self.package_id,
            "incident_id": self.incident_id,
            "severity": self.severity,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "breach_description": self.breach_description,
            "data_subject_count": self.data_subject_count,
            "breach_categories": list(self.breach_categories),
            "likely_harm_assessment": self.likely_harm_assessment,
            "evidence_items": [item.to_dict() for item in self.evidence_items],
            "causal_trace_ref": self.causal_trace_ref,
            "assembled_at": self.assembled_at,
            "assembled_by": self.assembled_by,
        }
        canonical = __import__("json").dumps(content, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "package_id": self.package_id,
            "incident_id": self.incident_id,
            "severity": self.severity,
            "system_id": self.system_id,
            "system_name": self.system_name,
            "breach_description": self.breach_description,
            "data_subject_count": self.data_subject_count,
            "breach_categories": list(self.breach_categories),
            "likely_harm_assessment": self.likely_harm_assessment,
            "evidence_items": [item.to_dict() for item in self.evidence_items],
            "causal_trace_ref": self.causal_trace_ref,
            "assembled_at": self.assembled_at,
            "assembled_by": self.assembled_by,
            "integrity_hash": self.integrity_hash,
            "anpd_notification_deadline": self.anpd_notification_deadline,
            "data_subject_notification_deadline": self.data_subject_notification_deadline,
            "anpd_protocol_number": self.anpd_protocol_number,
            "filed_at": self.filed_at,
            "filed_by": self.filed_by,
            "consequence_owner": self.consequence_owner,
            "accountable_role": self.accountable_role,
            "ownership_basis": self.ownership_basis,
        }


# ---------------------------------------------------------------------------
# Severity derivation (pure function per contract §1.3)
# ---------------------------------------------------------------------------

def compute_severity(
    likely_harm_to_subjects: str,
    anpd_notification_required: Optional[bool] = None,
) -> BreachSeverity:
    """
    Compute severity from likely_harm_to_subjects per contract §1.3.

    Deterministic — same inputs always produce same output.

    Args:
        likely_harm_to_subjects: "none" | "low" | "medium" | "high" | "critical"
        anpd_notification_required: Not used in current derivation; reserved for future

    Returns:
        BreachSeverity enum value

    Raises:
        BreachClassificationError: If likely_harm_to_subjects not in VALID_HARM_LEVELS

    Mapping (per contract §1.3):
        "critical" -> CRITICAL
        "high"     -> HIGH
        "medium"   -> MEDIUM
        "low"      -> LOW
        "none"     -> NEGLIGIBLE
    """
    if likely_harm_to_subjects not in VALID_HARM_LEVELS:
        raise BreachClassificationError(
            field_name="likely_harm_to_subjects",
            provided_value=likely_harm_to_subjects,
            allowed_values=VALID_HARM_LEVELS,
        )

    mapping = {
        "critical": BreachSeverity.CRITICAL,
        "high": BreachSeverity.HIGH,
        "medium": BreachSeverity.MEDIUM,
        "low": BreachSeverity.LOW,
        "none": BreachSeverity.NEGLIGIBLE,
    }
    return mapping[likely_harm_to_subjects]


# ---------------------------------------------------------------------------
# Evidence pack assembly (contract §4.2)
# ---------------------------------------------------------------------------

def assemble_breach_evidence_pack(
    incident_id: str,
    severity: BreachSeverity,
    system_id: str,
    evidence_items: List[BreachEvidenceItem],
    causal_trace_ref: str,
    trace_id: str,
    *,
    assembled_at: Optional[str] = None,
    package_id: Optional[str] = None,
    system_name: str = "",
    breach_description: str = "",
    data_subject_count: int = 0,
    breach_categories: Optional[Tuple[str, ...]] = None,
    likely_harm_assessment: str = "",
    anpd_notification_deadline: str = "",
    data_subject_notification_deadline: str = "",
    consequence_owner: str = "",
    accountable_role: str = "",
    ownership_basis: str = "",
) -> ANPDBreachPackage:
    """
    Assemble an ANPDBreachPackage for a breach incident per contract §4.2.

    This function is the evidence assembly engine. It validates that required
    evidence types are present for the declared severity, verifies completeness,
    and computes the integrity hash.

    Args:
        incident_id                      — Reference to the breach incident
        severity                         — BreachSeverity enum value
        system_id                        — AI system where breach occurred
        evidence_items                   — List of BreachEvidenceItem to include
        causal_trace_ref                 — trace_id of the enforcement decision
        trace_id                         — Runtime trace identifier for audit binding
        assembled_at                     — Optional ISO8601 UTC; defaults to now
        package_id                       — Optional UUID4 string; defaults to generated UUID
        system_name                      — Human-readable system name
        breach_description               — Narrative description
        data_subject_count               — Estimated number of affected data subjects
        breach_categories                — Tuple of breach category strings
        likely_harm_assessment            — Likely harm assessment string
        anpd_notification_deadline        — ISO8601 UTC deadline for ANPD notification
        data_subject_notification_deadline — ISO8601 UTC deadline for data subject notification
        consequence_owner                — WQ-UNI-176: role owning downstream consequences
        accountable_role                 — WQ-UNI-176: role with policy authority
        ownership_basis                  — WQ-UNI-176: non-speculative grounding string

    Returns:
        ANPDBreachPackage with ownership stamps and integrity hash

    Raises:
        BreachEvidenceAssemblyError: If evidence items are missing for declared severity

    Evidence completeness check:
        The function verifies that the provided evidence_items cover all
        required evidence types for the given severity per SEVERITY_EVIDENCE_MAP.
        Missing required evidence types raise BreachEvidenceAssemblyError.

    WQ-UNI-194 coordination:
        Redaction is applied BEFORE this function is called (by the caller).
        Items that were redacted are flagged with redacted=True. This function
        does NOT apply redaction — it accepts pre-redacted items.
    """
    severity_str = severity.value if isinstance(severity, BreachSeverity) else str(severity)

    # Validate evidence completeness per severity
    required_types = set(SEVERITY_EVIDENCE_MAP.get(severity_str, ()))
    provided_types = set(item.evidence_type for item in evidence_items)
    missing_types = required_types - provided_types

    if missing_types:
        # Find the first missing type for the error message
        first_missing = sorted(missing_types)[0]
        raise BreachEvidenceAssemblyError(
            incident_id=incident_id,
            missing_evidence_type=first_missing,
            required_for_severity=severity_str,
        )

    # Generate IDs and timestamps if not provided
    now = assembled_at or datetime.now(timezone.utc).isoformat()
    generated_package_id = package_id or str(uuid.uuid4())

    # Build evidence items tuple (frozen)
    items_tuple = tuple(evidence_items)

    # Build breach_categories tuple
    categories_tuple = breach_categories or ()

    # Construct package with integrity hash (will be computed in __post_init__)
    package = ANPDBreachPackage(
        package_id=generated_package_id,
        incident_id=incident_id,
        severity=severity_str,
        system_id=system_id,
        system_name=system_name,
        breach_description=breach_description,
        data_subject_count=data_subject_count,
        breach_categories=categories_tuple,
        likely_harm_assessment=likely_harm_assessment,
        evidence_items=items_tuple,
        causal_trace_ref=causal_trace_ref,
        assembled_at=now,
        assembled_by="OBEXGATE",
        integrity_hash="",  # Will be computed in __post_init__
        anpd_notification_deadline=anpd_notification_deadline,
        data_subject_notification_deadline=data_subject_notification_deadline,
        consequence_owner=consequence_owner,
        accountable_role=accountable_role,
        ownership_basis=ownership_basis,
    )

    return package


# ---------------------------------------------------------------------------
# Event emission functions — ImmutableEventLog integration
# ---------------------------------------------------------------------------

def record_breach_incident(
    intake: BreachIncidentIntake,
    event_log,  # ImmutableEventLog — runtime type annotation avoided
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Record breach incident intake to ImmutableEventLog.

    Emits: breach_incident_reported

    Args:
        intake         — The BreachIncidentIntake being recorded
        event_log      — ImmutableEventLog instance
        turn_number    — Turn number for the event (default 1)
        sequence       — Sequence number for the event (default 1)
        region         — WQ-UNI-204 region binding (default "BR")
        jurisdiction   — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn         — Optional time source for deterministic testing
        event_id_fn    — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event

    Payload (per contract §6):
        incident_id, system_id, severity, breach_categories,
        likely_harm_to_subjects, anpd_notification_required,
        data_subject_notification_required, reported_at, reported_by
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    severity = compute_severity(intake.likely_harm_to_subjects)

    payload = {
        "incident_id": intake.incident_id,
        "system_id": intake.system_id,
        "severity": severity.value,
        "breach_categories": [c.value for c in intake.breach_categories],
        "likely_harm_to_subjects": intake.likely_harm_to_subjects,
        "anpd_notification_required": intake.anpd_notification_required,
        "data_subject_notification_required": intake.data_subject_notification_required,
        "reported_at": intake.reported_at,
        "reported_by": intake.reported_by,
        "trace_id": intake.trace_id,
        "consequence_owner": intake.consequence_owner,
        "accountable_role": intake.accountable_role,
        "ownership_basis": intake.ownership_basis,
    }

    event_id = event_log.append_event(
        trace_id=intake.trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_incident_reported.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


def emit_breach_obligations(
    incident_id: str,
    severity: BreachSeverity,
    anpd_notification_required: bool,
    data_subject_notification_required: bool,
    anpd_deadline: str,
    data_subject_deadline: str,
    trace_id: str,
    event_log,  # ImmutableEventLog
    consequence_owner: str,
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Record breach notification obligations declaration to ImmutableEventLog.

    Emits: breach_notification_obligations_declared

    Args:
        incident_id                         — The breach incident ID
        severity                           — BreachSeverity enum value
        anpd_notification_required         — True if ANPD notification is required
        data_subject_notification_required — True if data subject notification is required
        anpd_deadline                      — ISO8601 UTC deadline for ANPD notification
        data_subject_deadline              — ISO8601 UTC deadline for data subject notification
        trace_id                           — Runtime trace identifier
        event_log                          — ImmutableEventLog instance
        consequence_owner                  — Role owning downstream consequences
        turn_number                        — Turn number (default 1)
        sequence                           — Sequence number (default 1)
        region                             — WQ-UNI-204 region binding (default "BR")
        jurisdiction                       — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn                             — Optional time source for deterministic testing
        event_id_fn                        — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event

    Payload (per contract §3.2):
        incident_id, severity, anpd_notification_required,
        data_subject_notification_required, anpd_deadline,
        data_subject_deadline, declared_at, consequence_owner
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    severity_str = severity.value if isinstance(severity, BreachSeverity) else str(severity)

    payload = {
        "incident_id": incident_id,
        "severity": severity_str,
        "anpd_notification_required": anpd_notification_required,
        "data_subject_notification_required": data_subject_notification_required,
        "anpd_deadline": anpd_deadline,
        "data_subject_deadline": data_subject_deadline,
        "declared_at": _now(),
        "consequence_owner": consequence_owner,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_notification_obligations_declared.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


def emit_breach_obligations_for_intake(
    intake: BreachIncidentIntake,
    event_log,  # ImmutableEventLog
    data_subject_deadline: str,
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Convenience wrapper for emit_breach_obligations from BreachIncidentIntake.

    Extracts relevant fields from intake and calls emit_breach_obligations.

    Args:
        intake                             — The BreachIncidentIntake
        event_log                          — ImmutableEventLog instance
        data_subject_deadline             — ISO8601 UTC deadline for data subject notification
        turn_number                       — Turn number (default 1)
        sequence                           — Sequence number (default 1)
        region                             — WQ-UNI-204 region binding (default "BR")
        jurisdiction                       — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn                             — Optional time source for deterministic testing
        event_id_fn                        — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event
    """
    severity = compute_severity(intake.likely_harm_to_subjects)
    anpd_deadline = intake.anpd_deadline()

    return emit_breach_obligations(
        incident_id=intake.incident_id,
        severity=severity,
        anpd_notification_required=intake.anpd_notification_required,
        data_subject_notification_required=intake.data_subject_notification_required,
        anpd_deadline=anpd_deadline,
        data_subject_deadline=data_subject_deadline,
        trace_id=intake.trace_id,
        event_log=event_log,
        consequence_owner=intake.consequence_owner,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
        now_fn=now_fn,
        event_id_fn=event_id_fn,
    )


def emit_anpd_package_assembled(
    package: ANPDBreachPackage,
    event_log,  # ImmutableEventLog
    trace_id: str,
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Record ANPDBreachPackage assembly to ImmutableEventLog.

    Emits: breach_anpd_package_assembled

    Args:
        package        — The ANPDBreachPackage that was assembled
        event_log      — ImmutableEventLog instance
        trace_id       — Runtime trace identifier
        turn_number    — Turn number (default 1)
        sequence       — Sequence number (default 1)
        region         — WQ-UNI-204 region binding (default "BR")
        jurisdiction   — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn         — Optional time source for deterministic testing
        event_id_fn    — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    payload = {
        "package_id": package.package_id,
        "incident_id": package.incident_id,
        "severity": package.severity,
        "integrity_hash": package.integrity_hash,
        "assembled_at": package.assembled_at,
        "anpd_notification_deadline": package.anpd_notification_deadline,
        "data_subject_notification_deadline": package.data_subject_notification_deadline,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_anpd_package_assembled.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


# ---------------------------------------------------------------------------
# UCL-021 ANPD Notification Deadline Check (WQ-UNI-411)
# ---------------------------------------------------------------------------

def _emit_ucl021_violation(
    incident_id: str,
    system_id: str,
    reported_at: str,
    deadline: str,
    control_writer: Optional["ControlViolationWriter"],
    trace_id: str,
    turn_number: int,
    sequence: int,
    incident_engine: Optional["IncidentResponseEngine"] = None,
) -> None:
    """
    Emit a UCL-021 control violation for ANPD notification window breach.

    Per WQ-UNI-411: Triggered when anpd_notification_required=True AND
    the 72-hour window has elapsed without an anpd_filed event being recorded.

    Args:
        incident_id       — The breach incident ID
        system_id         — AI system where breach occurred
        reported_at       — ISO8601 UTC when incident was reported
        deadline          — ISO8601 UTC deadline (reported_at + 72h)
        control_writer    — ControlViolationWriter instance (may be None)
        trace_id          — Runtime trace identifier
        turn_number       — Turn number for the violation event
        sequence          — Sequence number for the violation event
        incident_engine   — Optional IncidentResponseEngine for canonical incident emit
    """
    if not control_writer:
        return

    detected_at = datetime.now(timezone.utc).isoformat()
    record = ControlViolationRecord(
        control_id=UCL021_CONTROL_ID,
        rule_id=UCL021_RULE_ID,
        actor_id=system_id,
        violation_type=UCL021_VIOLATION_TYPE,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis="WQ-UNI-411: LGPD Art. 48 ANPD notification window — Engineering monitors; Architect owns policy alignment",
    )
    violation_trace_id = f"ucl021-violation-{uuid.uuid4().hex[:8]}"
    control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
    )
    if incident_engine is not None:
        canonical_incident_emit(record, engine=incident_engine)


def check_anpd_notification_deadline(
    incident_id: str,
    system_id: str,
    reported_at: str,
    anpd_filed_at: Optional[str],
    anpd_notification_required: bool,
    trace_id: str,
    *,
    control_writer: Optional["ControlViolationWriter"] = None,
    turn_number: int = 1,
    sequence: int = 1,
    now_fn: Optional[Callable[[], str]] = None,
    incident_engine: Optional["IncidentResponseEngine"] = None,
) -> bool:
    """
    Check whether the ANPD notification deadline has been breached for a breach incident.

    Per WQ-UNI-411: UCL-021 violation is emitted when:
      - anpd_notification_required == True
      - anpd_filed_at is None (not yet filed)
      - the 72-hour window has elapsed since reported_at

    Args:
        incident_id              — The breach incident ID
        system_id                — AI system where breach occurred
        reported_at              — ISO8601 UTC when incident was reported
        anpd_filed_at            — ISO8601 UTC when ANPD notification was filed,
                                   or None if not yet filed
        anpd_notification_required — True if ANPD notification is legally required
        trace_id                 — Runtime trace identifier
        control_writer           — Optional ControlViolationWriter; if None, no violation is emitted
        turn_number              — Turn number for the violation event (default 1)
        sequence                — Sequence number for the violation event (default 1)
        now_fn                  — Optional time source for deterministic testing
        incident_engine         — Optional IncidentResponseEngine for canonical incident emit

    Returns:
        True if compliant (notification filed OR deadline not yet passed OR not required)
        False if UCL-021 violation was emitted (window breached without filing)

    WQ-UNI-411 UCL-021 violation details:
        control_id: UCL-021
        violation_type: lgpd_art48_breach_notification_violation
        rule_id: lgpd_art48_anpd_notification_window
        consequence_owner: Encarregado
        accountable_role: LegalComplianceLead
    """
    if not anpd_notification_required:
        # ANPD notification not required — no violation possible
        return True

    if anpd_filed_at is not None:
        # ANPD notification has been filed — compliant
        return True

    # Deadline not yet passed — still within window, no violation
    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    now_dt = datetime.fromisoformat(_now().replace("Z", "+00:00"))
    reported_dt = datetime.fromisoformat(reported_at.replace("Z", "+00:00"))
    deadline_dt = reported_dt + timedelta(hours=ANPD_NOTIFICATION_WINDOW_HOURS)

    if now_dt <= deadline_dt:
        # Within the 72-hour window — compliant, no violation
        return True

    # Window has elapsed without filing — emit UCL-021 violation
    _emit_ucl021_violation(
        incident_id=incident_id,
        system_id=system_id,
        reported_at=reported_at,
        deadline=deadline_dt.isoformat(),
        control_writer=control_writer,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        incident_engine=incident_engine,
    )
    return False


def emit_data_subject_notification_delivered(
    incident_id: str,
    delivery_channel: str,
    delivered_at: str,
    delivered_by: str,
    data_subject_count: int,
    acknowledgement_rate: float,
    trace_id: str,
    event_log,  # ImmutableEventLog
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Record data subject notification delivery to ImmutableEventLog.

    Emits: breach_data_subject_notification_delivered

    Args:
        incident_id           — The breach incident ID
        delivery_channel      — "email" | "portal" | "written" | "certified_mail"
        delivered_at          — ISO8601 UTC when notification was delivered
        delivered_by         — Customer role that delivered the notification
        data_subject_count    — Number of data subjects notified
        acknowledgement_rate — Proportion of data subjects who acknowledged
        trace_id             — Runtime trace identifier
        event_log            — ImmutableEventLog instance
        turn_number          — Turn number (default 1)
        sequence             — Sequence number (default 1)
        region               — WQ-UNI-204 region binding (default "BR")
        jurisdiction         — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn               — Optional time source for deterministic testing
        event_id_fn          — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    if delivery_channel not in NOTIFICATION_CHANNELS:
        raise ValueError(
            f"delivery_channel {delivery_channel!r} is not valid. "
            f"Valid values: {sorted(NOTIFICATION_CHANNELS)}"
        )

    payload = {
        "incident_id": incident_id,
        "delivery_channel": delivery_channel,
        "delivered_at": delivered_at,
        "delivered_by": delivered_by,
        "data_subject_count": data_subject_count,
        "acknowledgement_rate": acknowledgement_rate,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_data_subject_notification_delivered.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


def emit_breach_evidence_redacted(
    incident_id: str,
    item_id: str,
    redaction_basis: str,
    trace_id: str,
    event_log,  # ImmutableEventLog
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Record evidence redaction to ImmutableEventLog.

    Emits: breach_evidence_redacted

    Per WQ-UNI-194: redaction is applied at evidence pack assembly before
    delivery. Redaction never removes evidence that must be retained per LGPD.

    Args:
        incident_id             — The breach incident ID
        item_id                — The evidence item that was redacted
        redaction_basis        — "pii" | "third_party_secret" | "legal_hold"
        trace_id               — Runtime trace identifier
        event_log              — ImmutableEventLog instance
        turn_number            — Turn number (default 1)
        sequence               — Sequence number (default 1)
        region                 — WQ-UNI-204 region binding (default "BR")
        jurisdiction           — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn                 — Optional time source for deterministic testing
        event_id_fn            — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    valid_bases = frozenset({"pii", "third_party_secret", "legal_hold"})
    if redaction_basis not in valid_bases:
        raise ValueError(
            f"redaction_basis {redaction_basis!r} is not valid. "
            f"Valid values: {sorted(valid_bases)}"
        )

    payload = {
        "incident_id": incident_id,
        "item_id": item_id,
        "redaction_applied_by": "OBEXGATE-WQ-UNI-194",
        "redaction_timestamp": _now(),
        "redaction_basis": redaction_basis,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_evidence_redacted.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


# ---------------------------------------------------------------------------
# Follow-up tracking (contract §5)
# ---------------------------------------------------------------------------

def schedule_followup(
    incident_id: str,
    followup_type: str,
    due_at: str,
    assigned_to: str,
    event_log,  # ImmutableEventLog
    trace_id: str,
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Schedule a follow-up for a breach incident.

    Emits: breach_followup_scheduled

    Args:
        incident_id     — The breach incident ID
        followup_type  — "anpd_filing" | "data_subject_delivery" | "status_update"
        due_at         — ISO8601 UTC when follow-up is due
        assigned_to    — Customer role responsible for the follow-up
        event_log      — ImmutableEventLog instance
        trace_id       — Runtime trace identifier
        turn_number    — Turn number (default 1)
        sequence       — Sequence number (default 1)
        region         — WQ-UNI-204 region binding (default "BR")
        jurisdiction   — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn         — Optional time source for deterministic testing
        event_id_fn    — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    payload = {
        "incident_id": incident_id,
        "followup_type": followup_type,
        "due_at": due_at,
        "assigned_to": assigned_to,
        "reminder_sent_at": None,
        "scheduled_at": _now(),
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_followup_scheduled.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


def complete_followup(
    incident_id: str,
    followup_type: str,
    outcome: str,
    completed_by: str,
    event_log,  # ImmutableEventLog
    trace_id: str,
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Record follow-up completion for a breach incident.

    Emits: breach_followup_completed

    Args:
        incident_id     — The breach incident ID
        followup_type  — "anpd_filing" | "data_subject_delivery" | "status_update"
        outcome        — "filed" | "delivered" | "updated" | "no_action_required"
        completed_by   — Customer role that completed the follow-up
        event_log      — ImmutableEventLog instance
        trace_id       — Runtime trace identifier
        turn_number    — Turn number (default 1)
        sequence       — Sequence number (default 1)
        region         — WQ-UNI-204 region binding (default "BR")
        jurisdiction   — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn         — Optional time source for deterministic testing
        event_id_fn    — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    valid_outcomes = frozenset({"filed", "delivered", "updated", "no_action_required"})
    if outcome not in valid_outcomes:
        raise ValueError(
            f"outcome {outcome!r} is not valid. "
            f"Valid values: {sorted(valid_outcomes)}"
        )

    payload = {
        "incident_id": incident_id,
        "followup_type": followup_type,
        "completed_at": _now(),
        "completed_by": completed_by,
        "outcome": outcome,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_followup_completed.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


def check_overdue_followups(
    event_log,  # ImmutableEventLog
    now_fn: Optional[Callable[[], str]] = None,
    trace_id_fn: Optional[Callable[[], str]] = None,
) -> List[BreachFollowupOverdueError]:
    """
    Check for overdue follow-ups and emit breach_followup_overdue events.

    Per contract §5.2: When a follow-up is overdue by more than 24 hours,
    OBEXGATE emits breach_followup_overdue to ImmutableEventLog and returns
    a list of BreachFollowupOverdueError for each overdue follow-up.

    Args:
        event_log       — ImmutableEventLog instance
        now_fn          — Optional time source for deterministic testing
        trace_id_fn     — Optional trace_id source for deterministic testing

    Returns:
        List of BreachFollowupOverdueError for each overdue follow-up
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    _trace_fn = trace_id_fn or (lambda: str(uuid.uuid4()))

    overdue_errors: List[BreachFollowupOverdueError] = []

    # Get all scheduled follow-up events
    events = event_log.get_events()
    scheduled_events = [
        e for e in events
        if e.event_type == EventType.breach_followup_scheduled.value
    ]

    for scheduled in scheduled_events:
        incident_id = scheduled.payload.get("incident_id", "")
        followup_type = scheduled.payload.get("followup_type", "")
        due_at_str = scheduled.payload.get("due_at", "")

        if not due_at_str:
            continue

        # Check if already completed
        completed_events = [
            e for e in events
            if e.event_type == EventType.breach_followup_completed.value
            and e.payload.get("incident_id") == incident_id
            and e.payload.get("followup_type") == followup_type
        ]
        if completed_events:
            continue

        # Check if overdue
        try:
            due_at = datetime.fromisoformat(due_at_str.replace("Z", "+00:00"))
            now = datetime.fromisoformat(_now().replace("Z", "+00:00"))
            hours_overdue = (now - due_at).total_seconds() / 3600

            if hours_overdue >= 24:
                # Emit overdue event
                escalation_triggered = True
                event_log.append_event(
                    trace_id=_trace_fn(),
                    turn_number=1,
                    sequence=1,
                    event_type=EventType.breach_followup_overdue.value,
                    payload={
                        "incident_id": incident_id,
                        "followup_type": followup_type,
                        "overdue_since": due_at.isoformat(),
                        "severity": "unknown",  # Would need to look up from incident
                        "escalation_triggered": escalation_triggered,
                    },
                    region="BR",
                    jurisdiction="BR",
                    ai_system_id="obexgate",
                )

                overdue_errors.append(
                    BreachFollowupOverdueError(
                        incident_id=incident_id,
                        followup_type=followup_type,
                        overdue_since=due_at.isoformat(),
                        escalation_triggered=escalation_triggered,
                    )
                )
        except (ValueError, TypeError):
            continue

    return overdue_errors


# ---------------------------------------------------------------------------
# DPO routing (WQ-UNI-214 coordination per contract §3.3)
# ---------------------------------------------------------------------------

def route_to_dpo(
    incident_id: str,
    severity: BreachSeverity,
    violation_ref: str,
    trace_id: str,
    turn_number: int,
    event_log,  # ImmutableEventLog
    causal_context: Dict[str, Any],
    *,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> Any:  # Returns EscalationTriggerEvent from emit_dpo_escalation_trigger
    """
    Route a breach incident to the DPO via WQ-UNI-197 escalation surface.

    Per contract §3.3: Breach incidents with anpd_notification_required==True
    route to the DPO via emit_dpo_escalation_trigger() from dpo_contact.py
    with event_class = "LGPD-BREACH:{severity}:dpo".

    This function DELEGATES to emit_dpo_escalation_trigger() — it does NOT
    re-implement the DPO routing per contract constraints.

    Args:
        incident_id     — The breach incident ID
        severity       — BreachSeverity enum value
        violation_ref  — Violation reference
        trace_id       — Runtime trace identifier
        turn_number    — Turn number
        event_log      — ImmutableEventLog instance
        causal_context — Base causal context dict
        region         — WQ-UNI-204 region binding (default "BR")
        jurisdiction   — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn         — Optional time source for deterministic testing
        event_id_fn    — Optional event_id source for deterministic testing

    Returns:
        EscalationTriggerEvent from emit_dpo_escalation_trigger()

    Raises:
        DpoUnreachableError: If DPO routing fails (wraps UnresolvableOperatorRoleError)
    """
    severity_str = severity.value if isinstance(severity, BreachSeverity) else str(severity)

    from src.protocols.runtime.compliance.lgpd.dpo_contact import emit_dpo_escalation_trigger

    # Use event_class format: LGPD-BREACH:{severity}:dpo
    # Note: emit_dpo_escalation_trigger internally uses _derive_dpo_event_class
    # which produces "lgpd-{source}:{severity}:dpo" format
    return emit_dpo_escalation_trigger(
        source="BREACH",
        severity=severity_str.lower(),  # emit_dpo_escalation_trigger expects lowercase
        violation_ref=violation_ref,
        control_id="LGPD-BREACH",
        causal_context=causal_context,
        enforcement_decision_id=f"breach-{incident_id}",
        trace_id=trace_id,
        turn_number=turn_number,
        event_log=event_log,
        sequence=1,
        region=region,
        jurisdiction=jurisdiction,
        regulatory_body="ANPD",
        now_fn=now_fn,
        event_id_fn=event_id_fn,
    )


def record_anpd_filed(
    incident_id: str,
    package_id: str,
    anpd_protocol_number: str,
    filed_at: str,
    filed_by: str,
    trace_id: str,
    event_log,  # ImmutableEventLog
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Record ANPD notification filing to ImmutableEventLog.

    Emits: breach_anpd_filed

    Args:
        incident_id            — The breach incident ID
        package_id            — The ANPDBreachPackage ID
        anpd_protocol_number  — Customer-supplied ANPD protocol number
        filed_at              — ISO8601 UTC when ANPD notification was filed
        filed_by              — Customer role who filed the notification
        trace_id              — Runtime trace identifier
        event_log             — ImmutableEventLog instance
        turn_number           — Turn number (default 1)
        sequence              — Sequence number (default 1)
        region                — WQ-UNI-204 region binding (default "BR")
        jurisdiction          — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn                — Optional time source for deterministic testing
        event_id_fn           — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    payload = {
        "incident_id": incident_id,
        "package_id": package_id,
        "anpd_protocol_number": anpd_protocol_number,
        "filed_at": filed_at,
        "filed_by": filed_by,
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_anpd_filed.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


def record_classification_review_requested(
    incident_id: str,
    original_severity: str,
    requested_severity: str,
    reason: str,
    trace_id: str,
    event_log,  # ImmutableEventLog
    *,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
) -> str:
    """
    Record severity reclassification request to ImmutableEventLog.

    Emits: breach_classification_review_requested

    Args:
        incident_id         — The breach incident ID
        original_severity   — The original severity value
        requested_severity  — The requested severity value
        reason             — Reason for the reclassification request
        trace_id           — Runtime trace identifier
        event_log          — ImmutableEventLog instance
        turn_number        — Turn number (default 1)
        sequence           — Sequence number (default 1)
        region             — WQ-UNI-204 region binding (default "BR")
        jurisdiction       — WQ-UNI-204 jurisdiction binding (default "BR")
        now_fn             — Optional time source for deterministic testing
        event_id_fn        — Optional event_id source for deterministic testing

    Returns:
        event_id of the emitted event
    """
    from src.protocols.runtime.state.immutable_event_log import EventType

    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    _eid = event_id_fn or (lambda: str(uuid.uuid4()))

    payload = {
        "incident_id": incident_id,
        "original_severity": original_severity,
        "requested_severity": requested_severity,
        "reason": reason,
        "requested_at": _now(),
    }

    event_id = event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.breach_classification_review_requested.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        event_id=_eid(),
        ai_system_id="obexgate",
    )

    return event_id


# ---------------------------------------------------------------------------
# Engine wrapper — wiring surface for regulatory_surface_factory (WQ-UNI-448)
# ---------------------------------------------------------------------------

class LGPDArt48BreachEngine:
    """
    Thin engine wrapper around breach_notification functions.

    Holds a ControlViolationWriter so callers do not need to supply one
    per-call, satisfying the wiring rule: non-test call site with a real writer.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine: Optional["IncidentResponseEngine"] = IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None

    def check_deadline(
        self,
        incident_id: str,
        system_id: str,
        reported_at: str,
        anpd_filed_at: Optional[str],
        anpd_notification_required: bool,
        trace_id: str,
        *,
        turn_number: int = 1,
        sequence: int = 1,
    ) -> bool:
        """Check ANPD 72-hour notification deadline; emits violation if breached."""
        return check_anpd_notification_deadline(
            incident_id=incident_id,
            system_id=system_id,
            reported_at=reported_at,
            anpd_filed_at=anpd_filed_at,
            anpd_notification_required=anpd_notification_required,
            trace_id=trace_id,
            control_writer=self._control_writer,
            turn_number=turn_number,
            sequence=sequence,
            incident_engine=self._incident_engine,
        )


# ---------------------------------------------------------------------------
# Public exports
# ---------------------------------------------------------------------------

__all__ = [
    # Enums
    "BreachCategory",
    "BreachSeverity",
    "BreachEvidenceType",
    # Core dataclasses
    "BreachIncidentIntake",
    "BreachEvidenceItem",
    "ANPDBreachPackage",
    # Error types
    "BreachIncidentConstructionError",
    "BreachEvidenceAssemblyError",
    "BreachFollowupOverdueError",
    "BreachClassificationError",
    # Constants
    "ANPD_NOTIFICATION_WINDOW_HOURS",
    "NOTIFICATION_CHANNELS",
    "VALID_HARM_LEVELS",
    "BREACH_CONSEQUENCE_OWNER_MAP",
    "SEVERITY_EVIDENCE_MAP",
    # UCL-021 constants (WQ-UNI-411)
    "UCL021_CONTROL_ID",
    "UCL021_VIOLATION_TYPE",
    "UCL021_RULE_ID",
    # Pure functions
    "compute_severity",
    # Assembly
    "assemble_breach_evidence_pack",
    # Event emission
    "record_breach_incident",
    "emit_breach_obligations",
    "emit_breach_obligations_for_intake",
    "emit_anpd_package_assembled",
    "emit_data_subject_notification_delivered",
    "emit_breach_evidence_redacted",
    # Follow-up
    "schedule_followup",
    "complete_followup",
    "check_overdue_followups",
    # DPO routing
    "route_to_dpo",
    # Filing record
    "record_anpd_filed",
    "record_classification_review_requested",
    # UCL-021 deadline check (WQ-UNI-411)
    "check_anpd_notification_deadline",
]