# WQ-UNI-372 — DORA Incident Classification & Reporting
"""
DORA Articles 7-13: ICT Incident Classification and Reporting.

Implements the three-tier DORA incident classification model (MAJOR/SIGNIFICANT/OTHER),
DPIA invocation interface to WQ-UNI-364, multi-stage notification timeline tracking,
and multi-jurisdiction NCA coordination.

EVF Domain: GOVERNANCE / DORA_INCIDENT
"""

from __future__ import annotations

import enum
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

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


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class IncidentClassification(str, enum.Enum):
    MAJOR = "major"         # Article 7(1)(a) — NCA notification required within 4h
    SIGNIFICANT = "significant"  # Article 7(1)(b) — below MAJOR thresholds
    OTHER = "other"         # below thresholds — no NCA notification required


class DPIAResult(str, enum.Enum):
    REQUIRED = "required"
    NOT_REQUIRED = "not_required"
    PENDING = "pending"


class NotificationStage(str, enum.Enum):
    INITIAL = "initial"
    INTERMEDIATE = "intermediate"
    FINAL = "final"


class NotificationComplianceStatus(str, enum.Enum):
    COMPLIANT = "compliant"
    LATE = "late"
    MISSED = "missed"
    PENDING = "pending"


# ---------------------------------------------------------------------------
# Classification schema (per architect design §1.2)
# ---------------------------------------------------------------------------

MAJOR_THRESHOLDS = {
    "clients_affected_min": 1,
    "downtime_hours_min": 4.0,
    "financial_loss_eur_min": 500_000,
}


def classify_incident(
    clients_affected: int,
    downtime_hours: float,
    financial_loss_eur: float,
    cross_border_indicators: list[str],
) -> IncidentClassification:
    """
    Classify an incident per DORA Article 7(2) criteria.

    MAJOR if any single threshold is met:
    - >= 1 client affected OR
    - >= 4h downtime OR
    - >= EUR 500k loss OR
    - systemic cross-border impact
    """
    if (
        clients_affected >= MAJOR_THRESHOLDS["clients_affected_min"]
        or downtime_hours >= MAJOR_THRESHOLDS["downtime_hours_min"]
        or financial_loss_eur >= MAJOR_THRESHOLDS["financial_loss_eur_min"]
        or len(cross_border_indicators) > 1
    ):
        return IncidentClassification.MAJOR

    # SIGNIFICANT if meets initial criteria but below MAJOR
    if clients_affected > 0 or downtime_hours > 0 or financial_loss_eur > 0:
        return IncidentClassification.SIGNIFICANT

    return IncidentClassification.OTHER


def requires_dpia(classification: IncidentClassification) -> bool:
    """DPIA is required for MAJOR incidents with systemic impact potential."""
    return classification == IncidentClassification.MAJOR


# ---------------------------------------------------------------------------
# DPIA invocation interface to WQ-UNI-364
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DPIAInvocation:
    """DPIA invocation record sent to WQ-UNI-364."""
    invocation_id: str
    incident_id: str
    trigger: str  # "DORA_ARTICLE9_MAJOR_INCIDENT"
    input_data: dict

    @classmethod
    def create(
        cls,
        incident_id: str,
        incident_classification: IncidentClassification,
        affected_systems: list[str],
        client_impact_scope: int,
        downtime_duration_hours: float,
        estimated_financial_impact_eur: float,
        cross_border_indicators: list[str],
    ) -> DPIAInvocation:
        return cls(
            invocation_id=f"DPIA-INV-{uuid.uuid4().hex[:8].upper()}",
            incident_id=incident_id,
            trigger="DORA_ARTICLE9_MAJOR_INCIDENT",
            input_data={
                "incident_classification": incident_classification.value,
                "affected_systems": affected_systems,
                "client_impact_scope": client_impact_scope,
                "downtime_duration_hours": downtime_duration_hours,
                "estimated_financial_impact_eur": estimated_financial_impact_eur,
                "cross_border_indicators": cross_border_indicators,
            },
        )

    def to_dict(self) -> dict:
        return {
            "invocation_id": self.invocation_id,
            "incident_id": self.incident_id,
            "trigger": self.trigger,
            "input_data": self.input_data,
        }


@dataclass(frozen=True)
class DPIAResponse:
    """DPIA response received from WQ-UNI-364."""
    invocation_id: str
    dpia_result: DPIAResult
    justification: str
    recommendation: str
    timestamp: str

    @classmethod
    def create_not_required(cls, invocation_id: str, justification: str) -> DPIAResponse:
        return cls(
            invocation_id=invocation_id,
            dpia_result=DPIAResult.NOT_REQUIRED,
            justification=justification,
            recommendation="No DPIA action required.",
            timestamp=datetime.utcnow().isoformat() + "Z",
        )

    @classmethod
    def create_required(cls, invocation_id: str, justification: str, recommendation: str) -> DPIAResponse:
        return cls(
            invocation_id=invocation_id,
            dpia_result=DPIAResult.REQUIRED,
            justification=justification,
            recommendation=recommendation,
            timestamp=datetime.utcnow().isoformat() + "Z",
        )

    def to_dict(self) -> dict:
        return {
            "invocation_id": self.invocation_id,
            "dpia_result": self.dpia_result.value,
            "justification": self.justification,
            "recommendation": self.recommendation,
            "timestamp": self.timestamp,
        }


# ---------------------------------------------------------------------------
# Notification state schema (per architect design §3.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NotificationDeadline:
    """Tracks a single notification deadline (initial/intermediate/final)."""
    stage: NotificationStage
    required: bool
    deadline: str   # ISO8601
    sent_at: Optional[str]
    authority: str
    compliance_status: NotificationComplianceStatus
    late_by_minutes: Optional[int]

    @classmethod
    def create_initial(
        cls,
        incident_classified_at: str,
        authority: str = "NCA",
    ) -> NotificationDeadline:
        """Initial notification deadline: classification + 4 hours."""
        classified_dt = datetime.fromisoformat(incident_classified_at.replace("Z", "+00:00"))
        deadline_dt = classified_dt + timedelta(hours=4)
        return cls(
            stage=NotificationStage.INITIAL,
            required=True,
            deadline=deadline_dt.isoformat().replace("+00:00", "Z"),
            sent_at=None,
            authority=authority,
            compliance_status=NotificationComplianceStatus.PENDING,
            late_by_minutes=None,
        )

    @classmethod
    def create_intermediate(
        cls,
        incident_classified_at: str,
        authority: str = "NCA",
    ) -> NotificationDeadline:
        """Intermediate report deadline: classification + 72 hours."""
        classified_dt = datetime.fromisoformat(incident_classified_at.replace("Z", "+00:00"))
        deadline_dt = classified_dt + timedelta(hours=72)
        return cls(
            stage=NotificationStage.INTERMEDIATE,
            required=True,
            deadline=deadline_dt.isoformat().replace("+00:00", "Z"),
            sent_at=None,
            authority=authority,
            compliance_status=NotificationComplianceStatus.PENDING,
            late_by_minutes=None,
        )

    @classmethod
    def create_final(
        cls,
        incident_classified_at: str,
        authority: str = "NCA",
    ) -> NotificationDeadline:
        """Final report deadline: classification + 1 month."""
        classified_dt = datetime.fromisoformat(incident_classified_at.replace("Z", "+00:00"))
        deadline_dt = classified_dt + timedelta(days=30)
        return cls(
            stage=NotificationStage.FINAL,
            required=True,
            deadline=deadline_dt.isoformat().replace("+00:00", "Z"),
            sent_at=None,
            authority=authority,
            compliance_status=NotificationComplianceStatus.PENDING,
            late_by_minutes=None,
        )

    def mark_sent(self, sent_at: str) -> NotificationDeadline:
        """Mark notification as sent and update compliance status."""
        deadline_dt = datetime.fromisoformat(self.deadline.replace("Z", "+00:00"))
        sent_dt = datetime.fromisoformat(sent_at.replace("Z", "+00:00"))
        late_by = max(0, int((sent_dt - deadline_dt).total_seconds() / 60))

        if sent_dt <= deadline_dt:
            status = NotificationComplianceStatus.COMPLIANT
        else:
            status = NotificationComplianceStatus.LATE

        return NotificationDeadline(
            stage=self.stage,
            required=self.required,
            deadline=self.deadline,
            sent_at=sent_at,
            authority=self.authority,
            compliance_status=status,
            late_by_minutes=late_by if status == NotificationComplianceStatus.LATE else None,
        )

    def to_dict(self) -> dict:
        return {
            "stage": self.stage.value,
            "required": self.required,
            "deadline": self.deadline,
            "sent_at": self.sent_at,
            "authority": self.authority,
            "compliance_status": self.compliance_status.value,
            "late_by_minutes": self.late_by_minutes,
        }


# ---------------------------------------------------------------------------
# RCA schema (per architect design §5.1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RCARecord:
    """Root Cause Analysis record."""
    rca_id: str
    incident_id: str
    required: bool
    draft_due: str
    completed_at: Optional[str]
    document_id: Optional[str]
    attestation_status: str  # ATTESTED | OVERDUE | MISSING

    @classmethod
    def create(cls, incident_id: str, classification: IncidentClassification) -> RCARecord:
        now = datetime.utcnow()
        draft_due = (now + timedelta(days=30)).isoformat() + "Z"
        return cls(
            rca_id=f"RCA-{uuid.uuid4().hex[:8].upper()}",
            incident_id=incident_id,
            required=classification in (IncidentClassification.MAJOR, IncidentClassification.SIGNIFICANT),
            draft_due=draft_due,
            completed_at=None,
            document_id=None,
            attestation_status="MISSING" if classification != IncidentClassification.OTHER else "N/A",
        )

    def to_dict(self) -> dict:
        return {
            "rca_id": self.rca_id,
            "incident_id": self.incident_id,
            "required": self.required,
            "draft_due": self.draft_due,
            "completed_at": self.completed_at,
            "document_id": self.document_id,
            "attestation_status": self.attestation_status,
        }


# ---------------------------------------------------------------------------
# Incident record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class IncidentRecord:
    """
    DORA incident record per architect design §1.2.

    Immutable — all state encoded at creation time. Classification changes
    produce new records, not mutations.
    """
    incident_id: str
    entity_id: str
    initial_classification: IncidentClassification
    classification_version: int
    classification_history: tuple[dict, ...]
    dpia_required: bool
    dpia_result: Optional[DPIAResult]
    notification_state: tuple[NotificationDeadline, ...]
    rca: RCARecord
    created_at: str

    @classmethod
    def create(
        cls,
        entity_id: str,
        clients_affected: int,
        downtime_hours: float,
        financial_loss_eur: float,
        cross_border_indicators: list[str],
        affected_ict_systems: list[str],
        authority: str = "NCA",
    ) -> IncidentRecord:
        now = datetime.utcnow().isoformat() + "Z"
        classification = classify_incident(
            clients_affected=clients_affected,
            downtime_hours=downtime_hours,
            financial_loss_eur=financial_loss_eur,
            cross_border_indicators=cross_border_indicators,
        )

        # Notification deadlines
        initial = NotificationDeadline.create_initial(now, authority)
        intermediate = NotificationDeadline.create_intermediate(now, authority)
        final = NotificationDeadline.create_final(now, authority)

        # RCA record
        rca = RCARecord.create(f"INC-{uuid.uuid4().hex[:8].upper()}", classification)

        # DPIA required for MAJOR incidents
        dpia_required = requires_dpia(classification)

        # Map classification to criteria_met for history
        criteria_met = []
        if clients_affected >= MAJOR_THRESHOLDS["clients_affected_min"]:
            criteria_met.append("client_impact_threshold")
        if downtime_hours >= MAJOR_THRESHOLDS["downtime_hours_min"]:
            criteria_met.append("downtime_4h")
        if financial_loss_eur >= MAJOR_THRESHOLDS["financial_loss_eur_min"]:
            criteria_met.append("financial_loss_500k")
        if len(cross_border_indicators) > 1:
            criteria_met.append("cross_border_systemic")

        inc_id = f"INC-{uuid.uuid4().hex[:8].upper()}"

        return cls(
            incident_id=inc_id,
            entity_id=entity_id,
            initial_classification=classification,
            classification_version=1,
            classification_history=(
                {
                    "version": 1,
                    "classification": classification.value,
                    "criteria_met": criteria_met,
                    "classified_at": now,
                    "classified_by": "OBEXGATE",
                },
            ),
            dpia_required=dpia_required,
            dpia_result=None,
            notification_state=(initial, intermediate, final),
            rca=rca,
            created_at=now,
        )

    def mark_dpia_result(self, result: DPIAResult) -> IncidentRecord:
        return IncidentRecord(
            incident_id=self.incident_id,
            entity_id=self.entity_id,
            initial_classification=self.initial_classification,
            classification_version=self.classification_version,
            classification_history=self.classification_history,
            dpia_required=self.dpia_required,
            dpia_result=result,
            notification_state=self.notification_state,
            rca=self.rca,
            created_at=self.created_at,
        )

    def mark_notification_sent(self, stage: NotificationStage, sent_at: str) -> IncidentRecord:
        new_state = []
        for ns in self.notification_state:
            if ns.stage == stage:
                new_state.append(ns.mark_sent(sent_at))
            else:
                new_state.append(ns)
        return IncidentRecord(
            incident_id=self.incident_id,
            entity_id=self.entity_id,
            initial_classification=self.initial_classification,
            classification_version=self.classification_version,
            classification_history=self.classification_history,
            dpia_required=self.dpia_required,
            dpia_result=self.dpia_result,
            notification_state=tuple(new_state),
            rca=self.rca,
            created_at=self.created_at,
        )

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "entity_id": self.entity_id,
            "initial_classification": self.initial_classification.value,
            "classification_version": self.classification_version,
            "classification_history": list(self.classification_history),
            "dpia_required": self.dpia_required,
            "dpia_result": self.dpia_result.value if self.dpia_result else None,
            "notification_state": [ns.to_dict() for ns in self.notification_state],
            "rca": self.rca.to_dict(),
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# TLPT critical finding flag (inbound from 373)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TLPTIncidentReviewFlag:
    """Advisory flag from 373 when TLPT finding has exploitability > 0.8 AND severity CRITICAL/HIGH."""
    finding_id: str
    exploitability: float
    severity: str  # "CRITICAL" or "HIGH"
    affected_systems: list[str]
    recommended_review: bool

    def should_trigger_incident_review(self) -> bool:
        return (
            self.exploitability > 0.8
            and self.severity in ("CRITICAL", "HIGH")
            and self.recommended_review
        )

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "exploitability": self.exploitability,
            "severity": self.severity,
            "affected_systems": self.affected_systems,
            "recommended_review": self.recommended_review,
        }


# ---------------------------------------------------------------------------
# Incident occurrence attestation (outbound to 371)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class IncidentOccurrenceAttestation:
    """
    Outbound attestation to 371 when incident is MAJOR or SIGNIFICANT.
    Per architect design §6.3.
    """
    incident_id: str
    classification: IncidentClassification
    affected_ict_systems: list[str]
    materialization_timestamp: str
    initial_risk_delta: int

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "classification": self.classification.value,
            "affected_ict_systems": self.affected_ict_systems,
            "materialization_timestamp": self.materialization_timestamp,
            "initial_risk_delta": self.initial_risk_delta,
        }

    def save(self, directory: str) -> str:
        import os
        path = os.path.join(
            directory,
            f"incident.materialized_{self.incident_id}_{uuid.uuid4().hex[:8]}.att.json"
        )
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)
        return path


# ---------------------------------------------------------------------------
# DPIA mock engine (simulates WQ-UNI-364 integration)
# ---------------------------------------------------------------------------

class DPIAEngineStub:
    """
    Stub for WQ-UNI-364 DPIA enforcement engine.

    In production this would call the actual DPIA engine.
    For MVP, implements the contract per architect design §2.2.
    """

    def invoke(self, invocation: DPIAInvocation) -> DPIAResponse:
        """Evaluate DPIA requirement for a major incident."""
        input_data = invocation.input_data

        # Simple heuristic: DPIA required if systemic indicators present
        systemic = len(input_data.get("cross_border_indicators", [])) > 1
        critical_systems = len(input_data.get("affected_systems", [])) > 5
        high_client_impact = input_data.get("client_impact_scope", 0) > 10

        if systemic or critical_systems or high_client_impact:
            return DPIAResponse.create_required(
                invocation_id=invocation.invocation_id,
                justification=(
                    "DPIA required: incident has potential systemic impact on "
                    "critical ICT systems affecting multiple jurisdictions or "
                    "large client population."
                ),
                recommendation="Conduct full DPIA assessment per DORA Article 9.",
            )
        else:
            return DPIAResponse.create_not_required(
                invocation_id=invocation.invocation_id,
                justification=(
                    "DPIA not required: incident does not meet systemic impact "
                    "threshold criteria per DORA Article 9 DPIA trigger conditions."
                ),
            )


# ---------------------------------------------------------------------------
# Incident Classification Engine
# ---------------------------------------------------------------------------

class DORAIncidentEngine:
    """
    DORA Incident Classification and Reporting engine.

    Provides:
    - Three-tier classification (MAJOR/SIGNIFICANT/OTHER)
    - DPIA invocation interface to WQ-UNI-364
    - Multi-stage notification timeline tracking
    - TLPT critical finding advisory flag handling
    - Incident → ICT Risk materialization (to 371)
    """

    def __init__(self, entity_id: str, authority: str = "NCA", control_writer: Optional["ControlViolationWriter"] = None, incident_engine=None):
        self.entity_id = entity_id
        self.authority = authority
        self._incidents: dict[str, IncidentRecord] = {}
        self._dpia_engine = DPIAEngineStub()
        self._dpia_invocations: list[DPIAInvocation] = []
        self._dpia_responses: list[DPIAResponse] = []
        self._outbound_attestations: list[IncidentOccurrenceAttestation] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        incident: IncidentRecord,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for MAJOR DORA incident classification."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-037b",
            rule_id="dora-incident-major",
            actor_id=incident.entity_id,
            violation_type="dora_incident_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; DORA MAJOR incident classification",
        )
        trace_id = f"dora-372-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def create_incident(
        self,
        clients_affected: int,
        downtime_hours: float,
        financial_loss_eur: float,
        cross_border_indicators: list[str],
        affected_ict_systems: list[str],
    ) -> tuple[IncidentRecord, DPIAInvocation | None, IncidentOccurrenceAttestation | None]:
        """
        Create a DORA incident record.

        Returns (incident, dpia_invocation, occurrence_attestation).
        dpia_invocation is None if DPIA not required.
        occurrence_attestation is None if classification is OTHER.
        """
        incident = IncidentRecord.create(
            entity_id=self.entity_id,
            clients_affected=clients_affected,
            downtime_hours=downtime_hours,
            financial_loss_eur=financial_loss_eur,
            cross_border_indicators=cross_border_indicators,
            affected_ict_systems=affected_ict_systems,
            authority=self.authority,
        )
        self._incidents[incident.incident_id] = incident

        dpia_invocation = None
        occurrence_attestation = None

        # Invoke DPIA if required
        if incident.dpia_required:
            dpia_invocation = DPIAInvocation.create(
                incident_id=incident.incident_id,
                incident_classification=incident.initial_classification,
                affected_systems=affected_ict_systems,
                client_impact_scope=clients_affected,
                downtime_duration_hours=downtime_hours,
                estimated_financial_impact_eur=financial_loss_eur,
                cross_border_indicators=cross_border_indicators,
            )
            self._dpia_invocations.append(dpia_invocation)
            dpia_response = self._dpia_engine.invoke(dpia_invocation)
            self._dpia_responses.append(dpia_response)
            incident = incident.mark_dpia_result(dpia_response.dpia_result)

        # Emit incident.materialized to 371 if MAJOR or SIGNIFICANT
        if incident.initial_classification in (IncidentClassification.MAJOR, IncidentClassification.SIGNIFICANT):
            # Estimate risk delta based on classification
            risk_delta = 10 if incident.initial_classification == IncidentClassification.MAJOR else 5
            occurrence_attestation = IncidentOccurrenceAttestation(
                incident_id=incident.incident_id,
                classification=incident.initial_classification,
                affected_ict_systems=affected_ict_systems,
                materialization_timestamp=incident.created_at,
                initial_risk_delta=risk_delta,
            )
            self._outbound_attestations.append(occurrence_attestation)

        # Emit violation for MAJOR incidents
        if incident.initial_classification == IncidentClassification.MAJOR:
            self._emit_violation(incident, incident.created_at)

        return incident, dpia_invocation, occurrence_attestation

    def mark_notification_sent(
        self,
        incident_id: str,
        stage: NotificationStage,
        sent_at: str,
    ) -> IncidentRecord | None:
        """Mark a notification stage as sent."""
        incident = self._incidents.get(incident_id)
        if incident is None:
            return None
        updated = incident.mark_notification_sent(stage, sent_at)
        self._incidents[incident_id] = updated
        return updated

    def evaluate_tlpt_flag(
        self,
        flag: TLPTIncidentReviewFlag,
    ) -> tuple[bool, IncidentRecord | None]:
        """
        Evaluate a TLPT critical finding flag.

        Returns (creates_incident, incident_record).
        If creates_incident is True, incident_record contains the new incident.
        """
        if not flag.should_trigger_incident_review():
            return False, None

        # Evaluate whether this meets MAJOR incident criteria
        # For MVP: assume any flagged finding affects >= 1 system with downtime potential
        incident, dpia_inv, occ_att = self.create_incident(
            clients_affected=1,  # Flagged finding implies at least some client impact
            downtime_hours=4.0 if flag.severity == "CRITICAL" else 2.0,
            financial_loss_eur=0,  # Unknown at flag time
            cross_border_indicators=["multi-region"] if flag.exploitability > 0.9 else [],
            affected_ict_systems=flag.affected_systems,
        )
        return True, incident

    def get_incident(self, incident_id: str) -> IncidentRecord | None:
        return self._incidents.get(incident_id)

    def get_incidents(self) -> list[IncidentRecord]:
        return list(self._incidents.values())

    def get_outbound_attestations(self) -> list[IncidentOccurrenceAttestation]:
        return list(self._outbound_attestations)

    def classify_incident(
        self,
        clients_affected: int,
        downtime_hours: float,
        financial_loss_eur: float,
        cross_border_indicators: list[str],
    ) -> IncidentClassification:
        return classify_incident(
            clients_affected=clients_affected,
            downtime_hours=downtime_hours,
            financial_loss_eur=financial_loss_eur,
            cross_border_indicators=cross_border_indicators,
        )