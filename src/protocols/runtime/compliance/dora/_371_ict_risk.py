# WQ-UNI-371 — DORA ICT Risk Management Framework
"""
DORA Articles 4-6: ICT Risk Management Framework.

Implements the foundational ICT risk ontology, 5x5 Likelihood x Impact scoring
model, risk treatment attestation, and BC/DR sub-component for DORA compliance.

EVF Domain: GOVERNANCE / DORA_ICT_RISK
"""

from __future__ import annotations

import enum
import json
import uuid
from dataclasses import dataclass, field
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
# Threat catalog (MVP minimum per architect design §1.2)
# ---------------------------------------------------------------------------

ICT_RISK_CATEGORIES = ["CYBER", "OPERATIONAL", "INFRASTRUCTURE", "THIRD_PARTY", "COMPLIANCE"]

THREAT_CATALOG_MVP: list[dict] = [
    # CYBER
    {"category": "CYBER", "threat_type": "Ransomware", "dora_relevance": "Article 4(1)(a)"},
    {"category": "CYBER", "threat_type": "DDoS", "dora_relevance": "Article 4(1)(a)"},
    {"category": "CYBER", "threat_type": "Data breach (confidentiality)", "dora_relevance": "Article 4(1)(a)"},
    {"category": "CYBER", "threat_type": "Data breach (integrity)", "dora_relevance": "Article 4(1)(a)"},
    # OPERATIONAL
    {"category": "OPERATIONAL", "threat_type": "System outage (>4h)", "dora_relevance": "Article 4(1)(b)"},
    {"category": "OPERATIONAL", "threat_type": "Process failure", "dora_relevance": "Article 4(1)(b)"},
    {"category": "OPERATIONAL", "threat_type": "Human error", "dora_relevance": "Article 4(1)(b)"},
    # INFRASTRUCTURE
    {"category": "INFRASTRUCTURE", "threat_type": "Hardware failure", "dora_relevance": "Article 4(1)(c)"},
    {"category": "INFRASTRUCTURE", "threat_type": "Cloud provider outage", "dora_relevance": "Article 4(1)(c)"},
    # THIRD_PARTY
    {"category": "THIRD_PARTY", "threat_type": "Provider outage (Tier 1)", "dora_relevance": "Articles 28-29"},
    {"category": "THIRD_PARTY", "threat_type": "Provider breach", "dora_relevance": "Articles 28-29"},
    {"category": "THIRD_PARTY", "threat_type": "Concentration risk", "dora_relevance": "Article 28(8)"},
    # COMPLIANCE
    {"category": "COMPLIANCE", "threat_type": "Regulatory breach", "dora_relevance": "Article 4(1)(d)"},
]

THREAT_CATALOG_VERSION = "1.0.0"


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class RiskBand(str, enum.Enum):
    LOW = "low"        # 1-6
    MEDIUM = "medium"  # 7-12
    HIGH = "high"      # 13-19
    CRITICAL = "critical"  # 20-25


class TreatmentType(str, enum.Enum):
    MITIGATE = "mitigate"
    ACCEPT = "accept"
    TRANSFER = "transfer"
    AVOID = "avoid"


class AttestationStatus(str, enum.Enum):
    ATTESTED = "attested"
    UNATTESTED = "unattested"
    EXPIRED = "expired"


class EventType(str, enum.Enum):
    RISK_IDENTIFIED = "risk.identified"
    RISK_UPDATED = "risk.updated"
    RISK_MATERIALIZED = "risk.materialized"
    CONTROL_EFFECTIVENESS_CHANGED = "control.effectiveness.changed"
    RISK_TREATMENT_REVIEW_DUE = "risk_treatment.review_due"
    INCIDENT_MATERIALIZED = "incident.materialized"
    TLPT_FINDINGS_RELEASED = "tlpt.findings.released"
    THIRD_PARTY_RISK_FACTORS = "third_party.risk.factors"


# ---------------------------------------------------------------------------
# Likelihood scoring model
# ---------------------------------------------------------------------------

def likelihood_from_tlpt_exploitability(exploitability: float) -> int:
    """Map TLPT exploitability (0-1) to 5-point likelihood score per §4.2."""
    if exploitability <= 0.2:
        return 1
    elif exploitability <= 0.4:
        return 2
    elif exploitability <= 0.6:
        return 3
    elif exploitability <= 0.8:
        return 4
    else:
        return 5


def risk_band_from_score(score: int) -> RiskBand:
    if score <= 6:
        return RiskBand.LOW
    elif score <= 12:
        return RiskBand.MEDIUM
    elif score <= 19:
        return RiskBand.HIGH
    else:
        return RiskBand.CRITICAL


# ---------------------------------------------------------------------------
# Attestation event
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RiskAttestation:
    """Machine-readable ICT risk attestation record."""
    attestation_id: str
    event_type: EventType
    entity_id: str
    risk_id: str | None
    timestamp: str
    assessor_id: str
    methodology_version: str
    data: dict

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "event_type": self.event_type.value,
            "entity_id": self.entity_id,
            "risk_id": self.risk_id,
            "timestamp": self.timestamp,
            "assessor_id": self.assessor_id,
            "methodology_version": self.methodology_version,
            "data": self.data,
        }

    def save(self, directory: str) -> str:
        """Save attestation to runtime_state/dora_attestations directory."""
        import os
        path = os.path.join(directory, f"{self.event_type.value}_{self.risk_id or 'register'}_{uuid.uuid4().hex[:8]}.att.json")
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)
        return path


# ---------------------------------------------------------------------------
# Risk record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ICTRisk:
    """Immutable ICT risk record."""
    risk_id: str
    entity_id: str
    category: str
    threat_type: str
    likelihood: int          # 1-5
    impact: int              # 1-5
    current_score: int       # 1-25
    band: RiskBand
    threat_catalog_version: str
    created_at: str
    updated_at: str

    @classmethod
    def create(
        cls,
        entity_id: str,
        category: str,
        threat_type: str,
        likelihood: int,
        impact: int,
    ) -> ICTRisk:
        score = likelihood * impact
        now = datetime.utcnow().isoformat() + "Z"
        return cls(
            risk_id=f"RISK-{uuid.uuid4().hex[:8].upper()}",
            entity_id=entity_id,
            category=category,
            threat_type=threat_type,
            likelihood=likelihood,
            impact=impact,
            current_score=score,
            band=risk_band_from_score(score),
            threat_catalog_version=THREAT_CATALOG_VERSION,
            created_at=now,
            updated_at=now,
        )

    def update_likelihood(self, new_likelihood: int) -> ICTRisk:
        """Return new instance with updated likelihood score."""
        now = datetime.utcnow().isoformat() + "Z"
        score = new_likelihood * self.impact
        return ICTRisk(
            risk_id=self.risk_id,
            entity_id=self.entity_id,
            category=self.category,
            threat_type=self.threat_type,
            likelihood=new_likelihood,
            impact=self.impact,
            current_score=score,
            band=risk_band_from_score(score),
            threat_catalog_version=self.threat_catalog_version,
            created_at=self.created_at,
            updated_at=now,
        )

    def to_dict(self) -> dict:
        return {
            "risk_id": self.risk_id,
            "entity_id": self.entity_id,
            "category": self.category,
            "threat_type": self.threat_type,
            "likelihood": self.likelihood,
            "impact": self.impact,
            "current_score": self.current_score,
            "band": self.band.value,
            "threat_catalog_version": self.threat_catalog_version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class Control:
    """Immutable control record."""
    control_id: str
    description: str
    effectiveness_score: int   # 1-5
    last_tested: str

    @classmethod
    def create(cls, description: str, effectiveness: int = 3) -> Control:
        return cls(
            control_id=f"CTRL-{uuid.uuid4().hex[:8].upper()}",
            description=description,
            effectiveness_score=effectiveness,
            last_tested=datetime.utcnow().isoformat() + "Z",
        )


@dataclass(frozen=True)
class RiskTreatmentPlan:
    """Immutable risk treatment plan record."""
    rtp_id: str
    risk_id: str
    treatment_type: TreatmentType
    controls: tuple[Control, ...]
    treatment_owner: str
    target_residual_score: int
    sla_deadline: str
    attestation_status: AttestationStatus

    @classmethod
    def create(
        cls,
        risk_id: str,
        treatment_type: TreatmentType,
        controls: list[Control],
        treatment_owner: str,
        target_residual_score: int,
        sla_days: int = 365,
    ) -> RiskTreatmentPlan:
        return cls(
            rtp_id=f"RTP-{uuid.uuid4().hex[:8].upper()}",
            risk_id=risk_id,
            treatment_type=treatment_type,
            controls=tuple(controls),
            treatment_owner=treatment_owner,
            target_residual_score=target_residual_score,
            sla_deadline=(datetime.utcnow() + timedelta(days=sla_days)).isoformat() + "Z",
            attestation_status=AttestationStatus.UNATTESTED,
        )

    def attest(self) -> RiskTreatmentPlan:
        return RiskTreatmentPlan(
            rtp_id=self.rtp_id,
            risk_id=self.risk_id,
            treatment_type=self.treatment_type,
            controls=self.controls,
            treatment_owner=self.treatment_owner,
            target_residual_score=self.target_residual_score,
            sla_deadline=self.sla_deadline,
            attestation_status=AttestationStatus.ATTESTED,
        )

    def to_dict(self) -> dict:
        return {
            "rtp_id": self.rtp_id,
            "risk_id": self.risk_id,
            "treatment_type": self.treatment_type.value,
            "controls": [c.__dict__ for c in self.controls],
            "treatment_owner": self.treatment_owner,
            "target_residual_score": self.target_residual_score,
            "sla_deadline": self.sla_deadline,
            "attestation_status": self.attestation_status.value,
        }


# ---------------------------------------------------------------------------
# BC/DR sub-component
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BCDRPlan:
    """Business Continuity / Disaster Recovery plan attestation."""
    bcdr_id: str
    entity_id: str
    rto_definition_hours: float
    rpo_definition_hours: float
    rto_attested_value: float
    rpo_attested_value: float
    bcdr_plan_version: str
    last_tested: str
    next_test_due: str
    attestation_status: AttestationStatus

    @classmethod
    def create(
        cls,
        entity_id: str,
        rto_hours: float,
        rpo_hours: float,
        version: str,
    ) -> BCDRPlan:
        now = datetime.utcnow().isoformat() + "Z"
        return cls(
            bcdr_id=f"BCDR-{uuid.uuid4().hex[:8].upper()}",
            entity_id=entity_id,
            rto_definition_hours=rto_hours,
            rpo_definition_hours=rpo_hours,
            rto_attested_value=rto_hours,
            rpo_attested_value=rpo_hours,
            bcdr_plan_version=version,
            last_tested=now,
            next_test_due=(datetime.utcnow() + timedelta(days=365)).isoformat() + "Z",
            attestation_status=AttestationStatus.ATTESTED,
        )

    def to_dict(self) -> dict:
        return {
            "bcdr_id": self.bcdr_id,
            "entity_id": self.entity_id,
            "rto_definition_hours": self.rto_definition_hours,
            "rpo_definition_hours": self.rpo_definition_hours,
            "rto_attested_value": self.rto_attested_value,
            "rpo_attested_value": self.rpo_attested_value,
            "bcdr_plan_version": self.bcdr_plan_version,
            "last_tested": self.last_tested,
            "next_test_due": self.next_test_due,
            "attestation_status": self.attestation_status.value,
        }


# ---------------------------------------------------------------------------
# ICT Risk Engine — main orchestrator class
# ---------------------------------------------------------------------------

class ICTRiskEngine:
    """
    DORA ICT Risk Management Framework engine.

    Provides:
    - Threat catalog (MVP 13 threat types)
    - 5x5 Likelihood x Impact risk scoring
    - Risk treatment plan management
    - BC/DR attestation sub-component
    - Cross-domain event emission (to 372, 373, 374)
    """

    def __init__(
        self,
        entity_id: str,
        assessor_id: str = "OBEXGATE",
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self.entity_id = entity_id
        self.assessor_id = assessor_id
        self.methodology_version = "DORA-ICT-RISK-v1"
        self._risks: dict[str, ICTRisk] = {}
        self._rtps: dict[str, RiskTreatmentPlan] = {}
        self._bcdr: Optional[BCDRPlan] = None
        self._attestation_log: list[RiskAttestation] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        risk: ICTRisk,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for HIGH/CRITICAL ICT risk band."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-037",
            rule_id="dora-ict-risk-band",
            actor_id=risk.entity_id,
            violation_type="dora_ict_risk_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ICT risk band HIGH/CRITICAL",
        )
        trace_id = f"dora-371-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    @property
    def threat_catalog(self) -> list[dict]:
        return THREAT_CATALOG_MVP

    @property
    def threat_catalog_version(self) -> str:
        return THREAT_CATALOG_VERSION

    def identify_risk(
        self,
        category: str,
        threat_type: str,
        likelihood: int,
        impact: int,
    ) -> tuple[ICTRisk, RiskAttestation]:
        """Identify a new risk and emit risk.identified attestation."""
        risk = ICTRisk.create(
            entity_id=self.entity_id,
            category=category,
            threat_type=threat_type,
            likelihood=likelihood,
            impact=impact,
        )
        self._risks[risk.risk_id] = risk

        # Emit violation for HIGH/CRITICAL risk bands
        if risk.band in (RiskBand.HIGH, RiskBand.CRITICAL):
            self._emit_violation(risk, risk.created_at)

        attestation = RiskAttestation(
            attestation_id=f"ATT-{uuid.uuid4().hex[:8].upper()}",
            event_type=EventType.RISK_IDENTIFIED,
            entity_id=self.entity_id,
            risk_id=risk.risk_id,
            timestamp=datetime.utcnow().isoformat() + "Z",
            assessor_id=self.assessor_id,
            methodology_version=self.methodology_version,
            data={
                "category": category,
                "threat_type": threat_type,
                "initial_score": risk.current_score,
                "band": risk.band.value,
            },
        )
        self._attestation_log.append(attestation)
        return risk, attestation

    def update_risk_score(
        self,
        risk_id: str,
        new_likelihood: int | None = None,
        new_impact: int | None = None,
    ) -> tuple[ICTRisk | None, RiskAttestation | None]:
        """Update an existing risk score. Returns (updated_risk, attestation) or (None, None) if not found."""
        risk = self._risks.get(risk_id)
        if risk is None:
            return None, None

        likelihood = new_likelihood if new_likelihood is not None else risk.likelihood
        impact = new_impact if new_impact is not None else risk.impact

        old_score = risk.current_score
        updated = ICTRisk(
            risk_id=risk.risk_id,
            entity_id=risk.entity_id,
            category=risk.category,
            threat_type=risk.threat_type,
            likelihood=likelihood,
            impact=impact,
            current_score=likelihood * impact,
            band=risk_band_from_score(likelihood * impact),
            threat_catalog_version=risk.threat_catalog_version,
            created_at=risk.created_at,
            updated_at=datetime.utcnow().isoformat() + "Z",
        )
        self._risks[risk_id] = updated

        delta = updated.current_score - old_score
        delta_reason = []
        if new_likelihood is not None:
            delta_reason.append(f"likelihood_changed:{risk.likelihood}->{new_likelihood}")
        if new_impact is not None:
            delta_reason.append(f"impact_changed:{risk.impact}->{new_impact}")

        attestation = RiskAttestation(
            attestation_id=f"ATT-{uuid.uuid4().hex[:8].upper()}",
            event_type=EventType.RISK_UPDATED,
            entity_id=self.entity_id,
            risk_id=risk_id,
            timestamp=datetime.utcnow().isoformat() + "Z",
            assessor_id=self.assessor_id,
            methodology_version=self.methodology_version,
            data={
                "old_score": old_score,
                "new_score": updated.current_score,
                "delta": delta,
                "delta_reason": ", ".join(delta_reason),
                "new_band": updated.band.value,
            },
        )
        self._attestation_log.append(attestation)
        return updated, attestation

    def apply_tlpt_findings(
        self,
        finding_id: str,
        severity: str,
        threat_vectors: list[str],
        exploitability: float,
    ) -> list[tuple[ICTRisk, RiskAttestation]]:
        """
        Apply TLPT findings to risk scores.
        Maps exploitability to likelihood per architect design §4.2.
        Returns list of (updated_risk, attestation) pairs.
        """
        new_likelihood = likelihood_from_tlpt_exploitability(exploitability)
        results = []

        for risk in self._risks.values():
            if risk.category in threat_vectors or risk.threat_type in threat_vectors:
                old_likelihood = risk.likelihood
                if new_likelihood > old_likelihood:
                    updated, attestation = self.update_risk_score(
                        risk.risk_id, new_likelihood=new_likelihood
                    )
                    if updated:
                        results.append((updated, attestation))

        return results

    def register_treatment_plan(
        self,
        risk_id: str,
        treatment_type: TreatmentType,
        controls: list[Control],
        treatment_owner: str,
        target_residual_score: int,
    ) -> RiskTreatmentPlan | None:
        """Register a treatment plan for a risk. Returns None if risk not found."""
        if risk_id not in self._risks:
            return None
        rtp = RiskTreatmentPlan.create(
            risk_id=risk_id,
            treatment_type=treatment_type,
            controls=controls,
            treatment_owner=treatment_owner,
            target_residual_score=target_residual_score,
        )
        self._rtps[rtp.rtp_id] = rtp
        return rtp

    def attest_treatment_plan(self, rtp_id: str) -> RiskTreatmentPlan | None:
        """Attest a treatment plan. Returns None if not found."""
        rtp = self._rtps.get(rtp_id)
        if rtp is None:
            return None
        self._rtps[rtp_id] = rtp.attest()
        return self._rtps[rtp_id]

    def register_bcdr_plan(
        self,
        rto_hours: float,
        rpo_hours: float,
        version: str,
    ) -> BCDRPlan:
        """Register and attest a BC/DR plan."""
        self._bcdr = BCDRPlan.create(
            entity_id=self.entity_id,
            rto_hours=rto_hours,
            rpo_hours=rpo_hours,
            version=version,
        )
        return self._bcdr

    def handle_incident_materialized(
        self,
        incident_id: str,
        classification: str,
        affected_ict_systems: list[str],
    ) -> list[tuple[ICTRisk, RiskAttestation]]:
        """
        Handle incident.materialized event from 372.
        Recalculates affected ICT system risk scores.
        """
        results = []
        for risk in self._risks.values():
            if any(sys in risk.threat_type.lower() or sys in risk.category.lower()
                   for sys in affected_ict_systems):
                # Increase likelihood by 1 (capped at 5) for materialized risk
                new_likelihood = min(5, risk.likelihood + 1)
                if new_likelihood != risk.likelihood:
                    updated, attestation = self.update_risk_score(risk.risk_id, new_likelihood=new_likelihood)
                    if updated:
                        results.append((updated, attestation))

        if results:
            mat_attestation = RiskAttestation(
                attestation_id=f"ATT-{uuid.uuid4().hex[:8].upper()}",
                event_type=EventType.INCIDENT_MATERIALIZED,
                entity_id=self.entity_id,
                risk_id=None,
                timestamp=datetime.utcnow().isoformat() + "Z",
                assessor_id=self.assessor_id,
                methodology_version=self.methodology_version,
                data={
                    "incident_id": incident_id,
                    "classification": classification,
                    "affected_ict_systems": affected_ict_systems,
                    "risks_updated": [r.risk_id for r, _ in results],
                },
            )
            self._attestation_log.append(mat_attestation)

        return results

    def ingest_third_party_risk_factors(
        self,
        provider_id: str,
        tier: str,
        concentration_risk: int,
        contractual_compliance_score: int,
        parent_risk_categories: list[str],
    ) -> None:
        """Ingest third-party risk factors from 374. Updates concentration risk scores."""
        for category in parent_risk_categories:
            for risk in self._risks.values():
                if risk.category == category and concentration_risk > 3:
                    new_likelihood = min(5, risk.likelihood + 1)
                    if new_likelihood > risk.likelihood:
                        self.update_risk_score(risk.risk_id, new_likelihood=new_likelihood)

    def get_risk_register(self) -> list[ICTRisk]:
        return list(self._risks.values())

    def get_attestations(self) -> list[RiskAttestation]:
        return list(self._attestation_log)