# WQ-UNI-374 — DORA Third-Party Risk Management (ICT)
"""
DORA Articles 28-29: ICT Third-Party Risk Management.

Implements third-party risk as a sub-ontology extension of WQ-UNI-371's ICT risk
taxonomy (not a peer domain). Provides tier classification (TIER_1/TIER_2),
minimum contractual provisions (MCP) attestation, due diligence tracking,
concentration risk scoring, and exit plan tracking.

EVF Domain: GOVERNANCE / DORA_THIRD_PARTY_RISK
"""

from __future__ import annotations

import enum
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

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

class TierClassification(str, enum.Enum):
    TIER_1 = "tier_1"   # Critical ICT third-party provider (DORA Article 28(3))
    TIER_2 = "tier_2"   # Non-critical


class ExitPlanStatus(str, enum.Enum):
    IN_PLACE = "in_place"
    IN_PROGRESS = "in_progress"
    MISSING = "missing"


class MCPCheckStatus(str, enum.Enum):
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    PARTIAL = "partial"


class DueDiligenceStatus(str, enum.Enum):
    ATTESTED = "attested"
    OVERDUE = "overdue"
    MISSING = "missing"


# ---------------------------------------------------------------------------
# Provider record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProviderTierRecord:
    """
    Immutable tier classification record per architect design §2.2.

    OBEXGATE attests to the entity's tier classification decision.
    """
    provider_id: str
    provider_name: str
    entity_id: str
    tier_classification: TierClassification
    classification_rationale: str
    classification_evidence: tuple[str, ...]
    classified_at: str
    classified_by: str
    reassessment_due: str
    attestation_status: str  # ATTESTED | UNATTESTED | EXPIRED

    @classmethod
    def create(
        cls,
        provider_name: str,
        entity_id: str,
        tier: TierClassification,
        rationale: str,
        evidence: list[str],
        classified_by: str,
    ) -> ProviderTierRecord:
        now = datetime.utcnow().isoformat() + "Z"
        reassessment = (datetime.utcnow() + timedelta(days=365)).isoformat() + "Z"
        return cls(
            provider_id=f"TPP-{uuid.uuid4().hex[:8].upper()}",
            provider_name=provider_name,
            entity_id=entity_id,
            tier_classification=tier,
            classification_rationale=rationale,
            classification_evidence=tuple(evidence),
            classified_at=now,
            classified_by=classified_by,
            reassessment_due=reassessment,
            attestation_status="ATTESTED",
        )

    def to_dict(self) -> dict:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "entity_id": self.entity_id,
            "tier_classification": self.tier_classification.value,
            "classification_rationale": self.classification_rationale,
            "classification_evidence": list(self.classification_evidence),
            "classified_at": self.classified_at,
            "classified_by": self.classified_by,
            "reassessment_due": self.reassessment_due,
            "attestation_status": self.attestation_status,
        }


# ---------------------------------------------------------------------------
# Minimum Contractual Provisions (MCP) attestation (per architect design §3.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MCPCheck:
    """Individual MCP clause check."""
    clause_name: str
    required: bool
    present: bool
    contract_clause_reference: str


@dataclass(frozen=True)
class MCPAttestation:
    """
    Minimum Contractual Provisions attestation per architect design §3.2.

    For TIER_1 providers, verifies presence of required MCP clauses in contract.
    """
    mcp_id: str
    provider_id: str
    contract_id: str
    mcp_checks: tuple[MCPCheck, ...]
    attestation_status: MCPCheckStatus

    @classmethod
    def create(
        cls,
        provider_id: str,
        contract_id: str,
        audit_rights_present: bool,
        audit_clause_ref: str,
        security_requirements_present: bool,
        security_clause_ref: str,
        incident_notification_present: bool,
        incident_clause_ref: str,
        exit_plan_present: bool,
        exit_plan_clause_ref: str,
        subcontracting_restrictions_present: bool,
        subcontracting_clause_ref: str,
    ) -> MCPAttestation:
        checks = (
            MCPCheck("audit_rights", True, audit_rights_present, audit_clause_ref),
            MCPCheck("security_requirements", True, security_requirements_present, security_clause_ref),
            MCPCheck("incident_notification", True, incident_notification_present, incident_clause_ref),
            MCPCheck("exit_plan", True, exit_plan_present, exit_plan_clause_ref),
            MCPCheck("subcontracting_restrictions", True, subcontracting_restrictions_present, subcontracting_clause_ref),
        )

        all_present = all(c.present for c in checks)
        any_present = any(c.present for c in checks)

        if all_present:
            status = MCPCheckStatus.COMPLIANT
        elif any_present:
            status = MCPCheckStatus.PARTIAL
        else:
            status = MCPCheckStatus.NON_COMPLIANT

        return cls(
            mcp_id=f"MCP-{uuid.uuid4().hex[:8].upper()}",
            provider_id=provider_id,
            contract_id=contract_id,
            mcp_checks=checks,
            attestation_status=status,
        )

    def to_dict(self) -> dict:
        return {
            "mcp_id": self.mcp_id,
            "provider_id": self.provider_id,
            "contract_id": self.contract_id,
            "mcp_checks": [
                {
                    "clause_name": c.clause_name,
                    "required": c.required,
                    "present": c.present,
                    "contract_clause_reference": c.contract_clause_reference,
                }
                for c in self.mcp_checks
            ],
            "attestation_status": self.attestation_status.value,
        }


# ---------------------------------------------------------------------------
# Due diligence attestation (per architect design §5.1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DueDiligenceAttestation:
    """
    Due diligence attestation per architect design §5.1.

    Assessed at onboarding and re-attested annually.
    """
    dd_id: str
    provider_id: str
    initial_assessment_date: str
    last_review_date: str
    next_review_due: str
    assessment_summary: str
    monitoring_evidence: tuple[str, ...]
    attestation_status: DueDiligenceStatus

    @classmethod
    def create(
        cls,
        provider_id: str,
        initial_date: str,
        last_review: str,
        assessment_summary: str,
        monitoring_evidence: list[str],
    ) -> DueDiligenceAttestation:
        next_review = (datetime.fromisoformat(last_review.replace("Z", "+00:00")) + timedelta(days=365)).isoformat().replace("+00:00", "Z")
        return cls(
            dd_id=f"DD-{uuid.uuid4().hex[:8].upper()}",
            provider_id=provider_id,
            initial_assessment_date=initial_date,
            last_review_date=last_review,
            next_review_due=next_review,
            assessment_summary=assessment_summary,
            monitoring_evidence=tuple(monitoring_evidence),
            attestation_status=DueDiligenceStatus.ATTESTED,
        )

    def is_overdue(self) -> bool:
        now = datetime.now(timezone.utc)
        due = datetime.fromisoformat(self.next_review_due.replace("Z", "+00:00"))
        return now > due

    def to_dict(self) -> dict:
        return {
            "dd_id": self.dd_id,
            "provider_id": self.provider_id,
            "initial_assessment_date": self.initial_assessment_date,
            "last_review_date": self.last_review_date,
            "next_review_due": self.next_review_due,
            "assessment_summary": self.assessment_summary,
            "monitoring_evidence": list(self.monitoring_evidence),
            "attestation_status": self.attestation_status.value,
        }


# ---------------------------------------------------------------------------
# Concentration risk (per architect design §6)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SingleProviderDependency:
    """Single provider dependency for concentration risk."""
    provider_id: str
    dependent_services: tuple[str, ...]
    concentration_score: int  # 1-5
    risk_treatment: str  # MITIGATE | ACCEPT | TRANSFER


@dataclass(frozen=True)
class CategoryConcentration:
    """Service category concentration."""
    service_category: str
    provider_count: int
    concentration_score: int  # 1-5


@dataclass(frozen=True)
class ConcentrationRiskAttestation:
    """
    Concentration risk attestation per architect design §6.1.

    Fed into 371's ICT risk scoring as a risk factor.
    """
    conc_id: str
    entity_id: str
    assessed_at: str
    single_provider_dependencies: tuple[SingleProviderDependency, ...]
    category_concentration: tuple[CategoryConcentration, ...]
    overall_concentration_risk_score: int  # 1-5
    fed_to_371_risk_scoring: bool
    attestation_status: str

    @classmethod
    def create(
        cls,
        entity_id: str,
        single_deps: list[SingleProviderDependency],
        category_concs: list[CategoryConcentration],
    ) -> ConcentrationRiskAttestation:
        now = datetime.utcnow().isoformat() + "Z"

        # Calculate overall score as average of dependency scores
        dep_scores = [d.concentration_score for d in single_deps]
        cat_scores = [c.concentration_score for c in category_concs]
        all_scores = dep_scores + cat_scores
        overall = round(sum(all_scores) / len(all_scores)) if all_scores else 1

        return cls(
            conc_id=f"CONC-{uuid.uuid4().hex[:8].upper()}",
            entity_id=entity_id,
            assessed_at=now,
            single_provider_dependencies=tuple(single_deps),
            category_concentration=tuple(category_concs),
            overall_concentration_risk_score=overall,
            fed_to_371_risk_scoring=True,
            attestation_status="ATTESTED",
        )

    def to_dict(self) -> dict:
        return {
            "conc_id": self.conc_id,
            "entity_id": self.entity_id,
            "assessed_at": self.assessed_at,
            "single_provider_dependencies": [
                {
                    "provider_id": d.provider_id,
                    "dependent_services": list(d.dependent_services),
                    "concentration_score": d.concentration_score,
                    "risk_treatment": d.risk_treatment,
                }
                for d in self.single_provider_dependencies
            ],
            "category_concentration": [
                {
                    "service_category": c.service_category,
                    "provider_count": c.provider_count,
                    "concentration_score": c.concentration_score,
                }
                for c in self.category_concentration
            ],
            "overall_concentration_risk_score": self.overall_concentration_risk_score,
            "fed_to_371_risk_scoring": self.fed_to_371_risk_scoring,
            "attestation_status": self.attestation_status,
        }


# ---------------------------------------------------------------------------
# Exit plan detail (per architect design §7.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExitPlanDetail:
    """
    Exit plan detail record per architect design §7.2.

    Embedded in MCP schema as exit_plan check; detail tracked here.
    """
    exit_plan_id: str
    provider_id: str
    exit_plan_exists: bool
    exit_plan_dated: str
    exit_plan_owner: str
    scope_services: tuple[str, ...]
    transition_period_days: int
    data_transfer_requirements: str
    last_tested: Optional[str]
    next_test_due: Optional[str]
    test_result: Optional[str]  # PASS | FAIL | PARTIAL
    attestation_status: str  # ATTESTED | IN_PROGRESS | MISSING

    @classmethod
    def create(
        cls,
        provider_id: str,
        exit_plan_exists: bool,
        exit_plan_dated: str,
        owner: str,
        services: list[str],
        transition_days: int,
        data_transfer_req: str,
    ) -> ExitPlanDetail:
        now = datetime.utcnow().isoformat() + "Z"
        return cls(
            exit_plan_id=f"EP-{uuid.uuid4().hex[:8].upper()}",
            provider_id=provider_id,
            exit_plan_exists=exit_plan_exists,
            exit_plan_dated=exit_plan_dated,
            exit_plan_owner=owner,
            scope_services=tuple(services),
            transition_period_days=transition_days,
            data_transfer_requirements=data_transfer_req,
            last_tested=None,
            next_test_due=None,
            test_result=None,
            attestation_status="IN_PROGRESS" if exit_plan_exists else "MISSING",
        )

    def to_dict(self) -> dict:
        return {
            "exit_plan_id": self.exit_plan_id,
            "provider_id": self.provider_id,
            "exit_plan_exists": self.exit_plan_exists,
            "exit_plan_dated": self.exit_plan_dated,
            "exit_plan_owner": self.exit_plan_owner,
            "scope_services": list(self.scope_services),
            "transition_period_days": self.transition_period_days,
            "data_transfer_requirements": self.data_transfer_requirements,
            "last_tested": self.last_tested,
            "next_test_due": self.next_test_due,
            "test_result": self.test_result,
            "attestation_status": self.attestation_status,
        }


# ---------------------------------------------------------------------------
# Third-party incident record (per architect design §8)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ThirdPartyIncident:
    """
    Third-party incident propagation record per architect design §8.1.

    When a provider experiences an incident affecting the entity,
    this record is created and propagates to 372 if threshold met.
    """
    tpi_id: str
    provider_id: str
    incident_reported_at: str
    entity_notified_at: str
    impact_on_entity_services: tuple[str, ...]
    affected_ict_risk_categories: tuple[str, ...]
    fed_to_incident_372: bool
    incident_372_id: Optional[str]

    @classmethod
    def create(
        cls,
        provider_id: str,
        reported_at: str,
        notified_at: str,
        impact_services: list[str],
        ict_categories: list[str],
    ) -> ThirdPartyIncident:
        return cls(
            tpi_id=f"TPI-{uuid.uuid4().hex[:8].upper()}",
            provider_id=provider_id,
            incident_reported_at=reported_at,
            entity_notified_at=notified_at,
            impact_on_entity_services=tuple(impact_services),
            affected_ict_risk_categories=tuple(ict_categories),
            fed_to_incident_372=False,
            incident_372_id=None,
        )

    def propagate_to_372(self, incident_372_id: str) -> ThirdPartyIncident:
        return ThirdPartyIncident(
            tpi_id=self.tpi_id,
            provider_id=self.provider_id,
            incident_reported_at=self.incident_reported_at,
            entity_notified_at=self.entity_notified_at,
            impact_on_entity_services=self.impact_on_entity_services,
            affected_ict_risk_categories=self.affected_ict_risk_categories,
            fed_to_incident_372=True,
            incident_372_id=incident_372_id,
        )

    def to_dict(self) -> dict:
        return {
            "tpi_id": self.tpi_id,
            "provider_id": self.provider_id,
            "incident_reported_at": self.incident_reported_at,
            "entity_notified_at": self.entity_notified_at,
            "impact_on_entity_services": list(self.impact_on_entity_services),
            "affected_ict_risk_categories": list(self.affected_ict_risk_categories),
            "fed_to_incident_372": self.fed_to_incident_372,
            "incident_372_id": self.incident_372_id,
        }


# ---------------------------------------------------------------------------
# Third-Party Risk Engine
# ---------------------------------------------------------------------------

class ThirdPartyRiskEngine:
    """
    DORA Third-Party Risk Management engine.

    Provides:
    - Provider tier classification (TIER_1/TIER_2)
    - MCP attestation for TIER_1 providers
    - Due diligence tracking
    - Concentration risk assessment → 371
    - Exit plan tracking (embedded in MCP)
    - Third-party incident propagation → 372

    Structural relationship: This domain extends WQ-UNI-371's ICT risk ontology
    as a sub-ontology, not a peer domain. All third-party risk findings are
    tagged with parent ICT risk categories (THIRD_PARTY branch).
    """

    def __init__(self, entity_id: str, control_writer: Optional["ControlViolationWriter"] = None, incident_engine=None):
        self.entity_id = entity_id
        self._providers: dict[str, ProviderTierRecord] = {}
        self._mcp_attestations: dict[str, MCPAttestation] = {}
        self._due_diligences: dict[str, DueDiligenceAttestation] = {}
        self._concentration: Optional[ConcentrationRiskAttestation] = None
        self._exit_plans: dict[str, ExitPlanDetail] = {}
        self._third_party_incidents: list[ThirdPartyIncident] = []
        self._outbound_risk_factors: list[dict] = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(
        self,
        provider_id: str,
        mcp_id: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for NON_COMPLIANT MCP attestation."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-037d",
            rule_id="dora-third-party-mcp-noncompliant",
            actor_id=provider_id,
            violation_type="dora_third_party_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; TIER_1 MCP NON_COMPLIANT",
        )
        trace_id = f"dora-374-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def register_provider(
        self,
        provider_name: str,
        tier: TierClassification,
        rationale: str,
        evidence: list[str],
        classified_by: str,
    ) -> ProviderTierRecord:
        """Register and attest a provider's tier classification."""
        record = ProviderTierRecord.create(
            provider_name=provider_name,
            entity_id=self.entity_id,
            tier=tier,
            rationale=rationale,
            evidence=evidence,
            classified_by=classified_by,
        )
        self._providers[record.provider_id] = record
        return record

    def attest_mcp(
        self,
        provider_id: str,
        contract_id: str,
        audit_rights: bool,
        audit_ref: str,
        security_req: bool,
        security_ref: str,
        incident_notif: bool,
        incident_ref: str,
        exit_plan: bool,
        exit_ref: str,
        subcontracting: bool,
        subcontracting_ref: str,
    ) -> MCPAttestation | None:
        """Attest MCP compliance for a TIER_1 provider."""
        if provider_id not in self._providers:
            return None
        mcp = MCPAttestation.create(
            provider_id=provider_id,
            contract_id=contract_id,
            audit_rights_present=audit_rights,
            audit_clause_ref=audit_ref,
            security_requirements_present=security_req,
            security_clause_ref=security_ref,
            incident_notification_present=incident_notif,
            incident_clause_ref=incident_ref,
            exit_plan_present=exit_plan,
            exit_plan_clause_ref=exit_ref,
            subcontracting_restrictions_present=subcontracting,
            subcontracting_clause_ref=subcontracting_ref,
        )
        self._mcp_attestations[mcp.mcp_id] = mcp
        # Emit violation for NON_COMPLIANT MCP attestation
        if mcp.attestation_status == MCPCheckStatus.NON_COMPLIANT:
            now_ts = datetime.utcnow().isoformat() + "Z"
            self._emit_violation(provider_id, mcp.mcp_id, now_ts)
        return mcp

    def register_due_diligence(
        self,
        provider_id: str,
        initial_date: str,
        last_review: str,
        assessment_summary: str,
        monitoring_evidence: list[str],
    ) -> DueDiligenceAttestation | None:
        """Register due diligence attestation."""
        if provider_id not in self._providers:
            return None
        dd = DueDiligenceAttestation.create(
            provider_id=provider_id,
            initial_date=initial_date,
            last_review=last_review,
            assessment_summary=assessment_summary,
            monitoring_evidence=monitoring_evidence,
        )
        self._due_diligences[provider_id] = dd
        return dd

    def assess_concentration_risk(
        self,
        single_deps: list[SingleProviderDependency],
        category_concs: list[CategoryConcentration],
    ) -> ConcentrationRiskAttestation:
        """Assess and attest concentration risk. Fed to 371."""
        self._concentration = ConcentrationRiskAttestation.create(
            entity_id=self.entity_id,
            single_deps=single_deps,
            category_concs=category_concs,
        )

        # Emit risk factors to 371
        self._emit_risk_factors()

        return self._concentration

    def _emit_risk_factors(self) -> None:
        """Emit third-party risk factors to 371 per architect design §9.1."""
        if self._concentration is None:
            return

        for dep in self._concentration.single_provider_dependencies:
            provider = self._providers.get(dep.provider_id)
            if provider:
                tier = provider.tier_classification.value
                self._outbound_risk_factors.append({
                    "provider_id": dep.provider_id,
                    "tier": tier,
                    "concentration_risk": dep.concentration_score,
                    "contractual_compliance_score": self._get_compliance_score(dep.provider_id),
                    "parent_risk_categories": ["THIRD_PARTY"],
                })

    def _get_compliance_score(self, provider_id: str) -> int:
        """Get contractual compliance score (1-5) from MCP attestation."""
        for mcp in self._mcp_attestations.values():
            if mcp.provider_id == provider_id:
                if mcp.attestation_status == MCPCheckStatus.COMPLIANT:
                    return 5
                elif mcp.attestation_status == MCPCheckStatus.PARTIAL:
                    return 3
                else:
                    return 1
        return 3  # default if no MCP

    def register_exit_plan(
        self,
        provider_id: str,
        exit_plan_exists: bool,
        exit_plan_dated: str,
        owner: str,
        services: list[str],
        transition_days: int,
        data_transfer_req: str,
    ) -> ExitPlanDetail | None:
        """Register exit plan for a TIER_1 provider."""
        if provider_id not in self._providers:
            return None
        ep = ExitPlanDetail.create(
            provider_id=provider_id,
            exit_plan_exists=exit_plan_exists,
            exit_plan_dated=exit_plan_dated,
            owner=owner,
            services=services,
            transition_days=transition_days,
            data_transfer_req=data_transfer_req,
        )
        self._exit_plans[provider_id] = ep
        return ep

    def record_third_party_incident(
        self,
        provider_id: str,
        reported_at: str,
        notified_at: str,
        impact_services: list[str],
        ict_categories: list[str],
    ) -> ThirdPartyIncident:
        """Record a third-party provider incident."""
        tpi = ThirdPartyIncident.create(
            provider_id=provider_id,
            reported_at=reported_at,
            notified_at=notified_at,
            impact_services=impact_services,
            ict_categories=ict_categories,
        )
        self._third_party_incidents.append(tpi)
        return tpi

    def get_providers(self) -> list[ProviderTierRecord]:
        return list(self._providers.values())

    def get_tier_1_providers(self) -> list[ProviderTierRecord]:
        return [p for p in self._providers.values() if p.tier_classification == TierClassification.TIER_1]

    def get_mcp_attestations(self) -> list[MCPAttestation]:
        return list(self._mcp_attestations.values())

    def get_due_diligences(self) -> list[DueDiligenceAttestation]:
        return list(self._due_diligences.values())

    def get_concentration_risk(self) -> ConcentrationRiskAttestation | None:
        return self._concentration

    def get_exit_plans(self) -> list[ExitPlanDetail]:
        return list(self._exit_plans.values())

    def get_third_party_incidents(self) -> list[ThirdPartyIncident]:
        return list(self._third_party_incidents)

    def get_outbound_risk_factors(self) -> list[dict]:
        return list(self._outbound_risk_factors)

    def generate_register_attestation(self) -> dict:
        """Generate the register of ICT third-party arrangements per architect design §4.2."""
        total = len(self._providers)
        tier_1 = len(self.get_tier_1_providers())
        tier_2 = total - tier_1

        providers_list = []
        for p in self._providers.values():
            dd = self._due_diligences.get(p.provider_id)
            providers_list.append({
                "provider_id": p.provider_id,
                "provider_name": p.provider_name,
                "tier": p.tier_classification.value,
                "service_description": "ICT services",
                "ict_service_classification": "ICT",
                "contract_expiry": None,
                "last_due_diligence": dd.last_review_date if dd else None,
            })

        return {
            "register_attestation_id": f"REG-{uuid.uuid4().hex[:8].upper()}",
            "entity_id": self.entity_id,
            "register_version": "1.0.0",
            "total_providers": total,
            "tier_1_count": tier_1,
            "tier_2_count": tier_2,
            "providers": providers_list,
            "unlisted_provider_flagging": {
                "enabled": True,
                "finding_rule": "Any ICT service provider without a register entry triggers a NON_COMPLIANT finding",
            },
            "attestation_status": "ATTESTED" if total > 0 else "INCOMPLETE",
        }