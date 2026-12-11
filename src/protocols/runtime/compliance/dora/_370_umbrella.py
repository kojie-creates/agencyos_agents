# WQ-UNI-370 — DORA Compliance Umbrella
"""
DORA Compliance — Umbrella Module.

Coordinates the four DORA sub-tickets (WQ-UNI-371/372/373/374) and provides
unified attestation interface for the DORA regulation domain.

EVF Domain: GOVERNANCE / DORA_COMPLIANCE
Parent: WQ-UNI-370

This module provides:
- Cross-domain orchestration for the four DORA sub-domains
- Unified risk register aggregating 371 (ICT Risk) with cross-domain inputs
- Interface contract definitions for inter-domain communication
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.dora._371_ict_risk import (
    ICTRiskEngine,
    ICTRisk,
    Control,
    RiskTreatmentPlan,
    BCDRPlan,
    TreatmentType,
    EventType,
)
from src.protocols.runtime.compliance.dora._372_incident import (
    DORAIncidentEngine,
    IncidentRecord,
    IncidentClassification,
    TLPTIncidentReviewFlag,
    NotificationStage,
)
from src.protocols.runtime.compliance.dora._373_resilience import (
    ResilienceTestingEngine,
    TestingLevel,
    TestFinding,
    FindingSeverity,
)
from src.protocols.runtime.compliance.dora._374_third_party import (
    ThirdPartyRiskEngine,
    TierClassification,
)


@dataclass(frozen=True)
class DORACoordinationState:
    """Current state of DORA compliance coordination."""
    entity_id: str
    ict_risk_engine: ICTRiskEngine
    incident_engine: DORAIncidentEngine
    resilience_engine: ResilienceTestingEngine
    third_party_engine: ThirdPartyRiskEngine
    overall_risk_score: int  # 1-25
    critical_findings_open: int
    incidents_active: int
    tlpt_cycle_days_remaining: int


class DORAComplianceCoordinator:
    """
    Coordinates all four DORA sub-domains.

    Provides a single entry point for DORA compliance attestation,
    aggregating state from all four sub-domains.
    """

    def __init__(self, entity_id: str):
        self.entity_id = entity_id

        # Initialize all four sub-domain engines
        self.ict_risk = ICTRiskEngine(entity_id=entity_id, assessor_id="OBEXGATE")
        self.incident = DORAIncidentEngine(entity_id=entity_id)
        self.resilience = ResilienceTestingEngine(entity_id=entity_id)
        self.third_party = ThirdPartyRiskEngine(entity_id=entity_id)

    def get_coordination_state(self) -> DORACoordinationState:
        """Return current DORA compliance coordination state."""
        # Calculate overall risk score
        risks = self.ict_risk.get_risk_register()
        if risks:
            overall = sum(r.current_score for r in risks) // len(risks)
        else:
            overall = 0

        # Count critical findings
        critical = len([
            f for f in self.resilience.get_findings()
            if f.severity == FindingSeverity.CRITICAL and f.remediation_status.value == "open"
        ])

        # Count active incidents
        active_incidents = len([
            i for i in self.incident.get_incidents()
            if i.initial_classification in (IncidentClassification.MAJOR, IncidentClassification.SIGNIFICANT)
        ])

        # TLPT cycle remaining
        cycle = self.resilience.get_cycle_state()
        days = cycle.days_until_expiry if cycle else 0

        return DORACoordinationState(
            entity_id=self.entity_id,
            ict_risk_engine=self.ict_risk,
            incident_engine=self.incident,
            resilience_engine=self.resilience,
            third_party_engine=self.third_party,
            overall_risk_score=overall,
            critical_findings_open=critical,
            incidents_active=active_incidents,
            tlpt_cycle_days_remaining=days,
        )

    def get_dora_attestation_summary(self) -> dict:
        """Generate DORA compliance attestation summary."""
        state = self.get_coordination_state()

        return {
            "entity_id": self.entity_id,
            "attestation_type": "DORA_COMPLIANCE_COORDINATION",
            "overall_risk_score": state.overall_risk_score,
            "critical_findings_open": state.critical_findings_open,
            "active_incidents": state.incidents_active,
            "tlpt_cycle_days_remaining": state.tlpt_cycle_days_remaining,
            "ict_risk_registered_count": len(state.ict_risk_engine.get_risk_register()),
            "third_party_providers_registered": len(state.third_party_engine.get_providers()),
            "tier_1_providers": len(state.third_party_engine.get_tier_1_providers()),
            "concentration_risk_assessed": state.third_party_engine.get_concentration_risk() is not None,
        }