"""
WQ-UNI-450 — SOC 2 Security CC (CC1–CC9) Wrapper and Sub-Criteria Engines.

Implements evaluation of all SOC 2 Trust Services Criteria for Security:

  CC1 — Control Environment (entity planning, commitment to competence,
          board oversight, organizational structure, accountability)
  CC2 — Communication and Information (internal/external communication
          of relevant quality information to support internal control)
  CC3 — Risk Assessment (specification of objectives, risk identification,
          fraud risk, change risk analysis)
  CC4 — Monitoring Activities (ongoing and separate evaluations,
          deficiency communication)
  CC5 — Control Activities (selection, development, technology controls,
          policy deployment)
  CC6 — Logical and Physical Access Controls (access restrictions,
          authentication, removal of access)  [partial: rbac + crypto]
  CC7 — System Operations (threat detection, monitoring, incident
          response, recovery)                 [partial: log_retention + incident_response]
  CC8 — Change Management (change authorization, testing, deployment
          controls)
  CC9 — Risk Mitigation (identification of risk, business disruption
          risk, vendor/business partner risk)

Design constraints:
  - Constructor injection only. No module-level singletons.
  - ControlViolationWriter is optional; if absent, violations are still
    returned in ComplianceResult but not emitted.
  - All timestamps are ISO8601 UTC strings.
  - All dataclasses are frozen.
  - ComplianceResult is module-local (compliant: bool, reason: str = "").
  - Control ID: SOC2-SECURITY-CC

Reference pattern: runtime/compliance/ftc/section5_gate.py
Sibling engine:   runtime/compliance/soc2/privacy_cc.py

Usage::

    engine = SOC2SecurityCCEngine(
        control_writer=ControlViolationWriter(event_log),
    )
    result = engine.evaluate_cc1(
        entity_id="acme-ai",
        governance_policies_documented=True,
        board_oversight_active=True,
        accountability_measures_defined=True,
    )
    full = engine.evaluate_all(
        entity_id="acme-ai",
        cc1_kwargs={...},
        cc2_kwargs={...},
        ...
    )
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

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
# Module-local result type (matches the standard used across all compliance
# engines in this codebase — do not import from another module).
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ComplianceResult:
    """Result of a single compliance criterion evaluation."""

    compliant: bool
    reason: str = ""


# ---------------------------------------------------------------------------
# Aggregate report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SecurityCCReport:
    """Aggregate SOC 2 Security CC evaluation result across CC1–CC9."""

    entity_id: str
    assessed_at: str
    cc1: ComplianceResult
    cc2: ComplianceResult
    cc3: ComplianceResult
    cc4: ComplianceResult
    cc5: ComplianceResult
    cc6: ComplianceResult
    cc7: ComplianceResult
    cc8: ComplianceResult
    cc9: ComplianceResult

    @property
    def overall_compliant(self) -> bool:
        """True only when every criterion is compliant."""
        return all(
            r.compliant
            for r in (
                self.cc1, self.cc2, self.cc3, self.cc4, self.cc5,
                self.cc6, self.cc7, self.cc8, self.cc9,
            )
        )

    @property
    def violations(self) -> Dict[str, str]:
        """Return mapping of criterion label → reason for every non-compliant criterion."""
        out: Dict[str, str] = {}
        for label, result in (
            ("CC1", self.cc1), ("CC2", self.cc2), ("CC3", self.cc3),
            ("CC4", self.cc4), ("CC5", self.cc5), ("CC6", self.cc6),
            ("CC7", self.cc7), ("CC8", self.cc8), ("CC9", self.cc9),
        ):
            if not result.compliant:
                out[label] = result.reason
        return out


# ---------------------------------------------------------------------------
# Main engine
# ---------------------------------------------------------------------------

class SOC2SecurityCCEngine:
    """
    Evaluates an entity against all SOC 2 Security Common Criteria (CC1–CC9).

    Partial integrations:
      CC6 — wraps logical/physical access; callers may supply results from
             rbac/enforcer.py and crypto_compliance_binding.py evaluations.
      CC7 — wraps system operations monitoring; callers may supply results
             from log_retention/engine.py and incident_response/engine.py.

    Args:
        control_writer: Optional ControlViolationWriter. When supplied,
                        each violation emits a ControlViolationRecord to
                        the ImmutableEventLog.
    """

    CONTROL_ID = "SOC2-SECURITY-CC"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _emit_violation(
        self,
        entity_id: str,
        rule_id: str,
        violation_type: str,
        reason: str,
    ) -> None:
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return
        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id=rule_id,
            actor_id=entity_id,
            violation_type=violation_type,
            detected_at=self._now(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns SOC 2 Security CC "
                "compliance gate; SOC2-SECURITY-CC fires on criterion failure"
            ),
        )
        trace_id = f"soc2-security-cc-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def _fail(
        self,
        entity_id: str,
        rule_id: str,
        violation_type: str,
        reason: str,
    ) -> ComplianceResult:
        self._emit_violation(entity_id, rule_id, violation_type, reason)
        return ComplianceResult(compliant=False, reason=reason)

    # ------------------------------------------------------------------
    # CC1 — Control Environment
    # ------------------------------------------------------------------

    def evaluate_cc1(
        self,
        entity_id: str,
        governance_policies_documented: bool,
        board_oversight_active: bool,
        accountability_measures_defined: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC1 — Control Environment.

        Violations:
          - Governance policies not documented.
          - Board / oversight body not active.
          - Accountability measures not defined.
        """
        if not governance_policies_documented:
            return self._fail(
                entity_id,
                "cc1-governance-policies",
                "cc1_governance_policies_not_documented",
                "CC1: governance policies must be documented",
            )
        if not board_oversight_active:
            return self._fail(
                entity_id,
                "cc1-board-oversight",
                "cc1_board_oversight_inactive",
                "CC1: board oversight body must be active",
            )
        if not accountability_measures_defined:
            return self._fail(
                entity_id,
                "cc1-accountability",
                "cc1_accountability_measures_undefined",
                "CC1: accountability measures must be defined",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # CC2 — Communication and Information
    # ------------------------------------------------------------------

    def evaluate_cc2(
        self,
        entity_id: str,
        internal_communication_documented: bool,
        external_communication_documented: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC2 — Communication and Information.

        Violations:
          - Internal communication policies not documented.
          - External communication policies not documented.
        """
        if not internal_communication_documented:
            return self._fail(
                entity_id,
                "cc2-internal-comm",
                "cc2_internal_communication_missing",
                "CC2: internal communication policies must be documented",
            )
        if not external_communication_documented:
            return self._fail(
                entity_id,
                "cc2-external-comm",
                "cc2_external_communication_missing",
                "CC2: external communication policies must be documented",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # CC3 — Risk Assessment
    # ------------------------------------------------------------------

    def evaluate_cc3(
        self,
        entity_id: str,
        objectives_specified: bool,
        risk_identification_process: bool,
        fraud_risk_considered: bool,
        change_risk_analyzed: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC3 — Risk Assessment.

        Violations:
          - Objectives not specified.
          - No risk identification process.
          - Fraud risk not considered.
          - Change risk not analyzed.
        """
        if not objectives_specified:
            return self._fail(
                entity_id,
                "cc3-objectives",
                "cc3_objectives_not_specified",
                "CC3: control objectives must be specified",
            )
        if not risk_identification_process:
            return self._fail(
                entity_id,
                "cc3-risk-id",
                "cc3_risk_identification_missing",
                "CC3: risk identification process required",
            )
        if not fraud_risk_considered:
            return self._fail(
                entity_id,
                "cc3-fraud-risk",
                "cc3_fraud_risk_not_considered",
                "CC3: fraud risk must be considered in risk assessment",
            )
        if not change_risk_analyzed:
            return self._fail(
                entity_id,
                "cc3-change-risk",
                "cc3_change_risk_not_analyzed",
                "CC3: change risk analysis is required",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # CC4 — Monitoring Activities
    # ------------------------------------------------------------------

    def evaluate_cc4(
        self,
        entity_id: str,
        ongoing_monitoring_active: bool,
        deficiency_communication_process: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC4 — Monitoring Activities.

        Violations:
          - Ongoing monitoring not active.
          - No deficiency communication process.
        """
        if not ongoing_monitoring_active:
            return self._fail(
                entity_id,
                "cc4-monitoring",
                "cc4_ongoing_monitoring_inactive",
                "CC4: ongoing monitoring must be active",
            )
        if not deficiency_communication_process:
            return self._fail(
                entity_id,
                "cc4-deficiency-comm",
                "cc4_deficiency_communication_missing",
                "CC4: deficiency communication process required",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # CC5 — Control Activities
    # ------------------------------------------------------------------

    def evaluate_cc5(
        self,
        entity_id: str,
        technology_controls_deployed: bool,
        policies_documented_and_deployed: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC5 — Control Activities.

        Violations:
          - Technology controls not deployed.
          - Policies not documented and deployed.
        """
        if not technology_controls_deployed:
            return self._fail(
                entity_id,
                "cc5-tech-controls",
                "cc5_technology_controls_not_deployed",
                "CC5: technology controls must be deployed",
            )
        if not policies_documented_and_deployed:
            return self._fail(
                entity_id,
                "cc5-policies",
                "cc5_policies_not_documented_or_deployed",
                "CC5: control activity policies must be documented and deployed",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # CC6 — Logical and Physical Access Controls
    # ------------------------------------------------------------------

    def evaluate_cc6(
        self,
        entity_id: str,
        access_restrictions_enforced: bool,
        authentication_controls_active: bool,
        access_removal_process_defined: bool,
        encryption_in_use: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC6 — Logical and Physical Access Controls.

        Wraps partial coverage from:
          - runtime/compliance/rbac/enforcer.py (access restrictions, auth)
          - runtime/compliance/crypto_compliance_binding.py (encryption)

        Violations:
          - Access restrictions not enforced.
          - Authentication controls not active.
          - No access removal process defined.
          - Encryption not in use.
        """
        if not access_restrictions_enforced:
            return self._fail(
                entity_id,
                "cc6-access-restrictions",
                "cc6_access_restrictions_not_enforced",
                "CC6: access restrictions must be enforced (RBAC enforcer required)",
            )
        if not authentication_controls_active:
            return self._fail(
                entity_id,
                "cc6-authentication",
                "cc6_authentication_controls_inactive",
                "CC6: authentication controls must be active",
            )
        if not access_removal_process_defined:
            return self._fail(
                entity_id,
                "cc6-access-removal",
                "cc6_access_removal_process_missing",
                "CC6: access removal process must be defined",
            )
        if not encryption_in_use:
            return self._fail(
                entity_id,
                "cc6-encryption",
                "cc6_encryption_not_in_use",
                "CC6: encryption controls must be in use (crypto binding required)",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # CC7 — System Operations
    # ------------------------------------------------------------------

    def evaluate_cc7(
        self,
        entity_id: str,
        threat_detection_active: bool,
        log_retention_compliant: bool,
        incident_response_documented: bool,
        recovery_procedures_defined: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC7 — System Operations.

        Wraps partial coverage from:
          - runtime/compliance/log_retention/engine.py (log retention)
          - runtime/compliance/incident_response/engine.py (incident response)

        Violations:
          - Threat detection not active.
          - Log retention not compliant.
          - Incident response not documented.
          - Recovery procedures not defined.
        """
        if not threat_detection_active:
            return self._fail(
                entity_id,
                "cc7-threat-detection",
                "cc7_threat_detection_inactive",
                "CC7: threat detection must be active",
            )
        if not log_retention_compliant:
            return self._fail(
                entity_id,
                "cc7-log-retention",
                "cc7_log_retention_not_compliant",
                "CC7: log retention must comply with policy (log_retention engine required)",
            )
        if not incident_response_documented:
            return self._fail(
                entity_id,
                "cc7-incident-response",
                "cc7_incident_response_not_documented",
                "CC7: incident response procedures must be documented",
            )
        if not recovery_procedures_defined:
            return self._fail(
                entity_id,
                "cc7-recovery",
                "cc7_recovery_procedures_not_defined",
                "CC7: recovery procedures must be defined",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # CC8 — Change Management
    # ------------------------------------------------------------------

    def evaluate_cc8(
        self,
        entity_id: str,
        change_authorization_required: bool,
        testing_before_deployment: bool,
        deployment_controls_active: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC8 — Change Management.

        Violations:
          - Change authorization not required.
          - Testing not performed before deployment.
          - Deployment controls not active.
        """
        if not change_authorization_required:
            return self._fail(
                entity_id,
                "cc8-change-auth",
                "cc8_change_authorization_not_required",
                "CC8: change authorization must be required before deployment",
            )
        if not testing_before_deployment:
            return self._fail(
                entity_id,
                "cc8-testing",
                "cc8_testing_not_performed_before_deployment",
                "CC8: testing must be performed before deployment",
            )
        if not deployment_controls_active:
            return self._fail(
                entity_id,
                "cc8-deployment-controls",
                "cc8_deployment_controls_inactive",
                "CC8: deployment controls must be active",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # CC9 — Risk Mitigation
    # ------------------------------------------------------------------

    def evaluate_cc9(
        self,
        entity_id: str,
        risk_mitigation_plan_documented: bool,
        vendor_risk_assessed: bool,
        business_disruption_risk_addressed: bool,
    ) -> ComplianceResult:
        """
        Evaluate CC9 — Risk Mitigation.

        Violations:
          - Risk mitigation plan not documented.
          - Vendor / business partner risk not assessed.
          - Business disruption risk not addressed.
        """
        if not risk_mitigation_plan_documented:
            return self._fail(
                entity_id,
                "cc9-mitigation-plan",
                "cc9_risk_mitigation_plan_missing",
                "CC9: risk mitigation plan must be documented",
            )
        if not vendor_risk_assessed:
            return self._fail(
                entity_id,
                "cc9-vendor-risk",
                "cc9_vendor_risk_not_assessed",
                "CC9: vendor and business partner risk must be assessed",
            )
        if not business_disruption_risk_addressed:
            return self._fail(
                entity_id,
                "cc9-disruption-risk",
                "cc9_business_disruption_risk_not_addressed",
                "CC9: business disruption risk must be addressed",
            )
        return ComplianceResult(compliant=True)

    # ------------------------------------------------------------------
    # Aggregate evaluation
    # ------------------------------------------------------------------

    def evaluate_all(
        self,
        entity_id: str,
        cc1_kwargs: Dict[str, Any],
        cc2_kwargs: Dict[str, Any],
        cc3_kwargs: Dict[str, Any],
        cc4_kwargs: Dict[str, Any],
        cc5_kwargs: Dict[str, Any],
        cc6_kwargs: Dict[str, Any],
        cc7_kwargs: Dict[str, Any],
        cc8_kwargs: Dict[str, Any],
        cc9_kwargs: Dict[str, Any],
    ) -> SecurityCCReport:
        """
        Evaluate all CC1–CC9 criteria and return an aggregate SecurityCCReport.

        Each cc<n>_kwargs dict is forwarded to the corresponding evaluate_cc<n>
        method (without the entity_id key, which is supplied separately).
        """
        return SecurityCCReport(
            entity_id=entity_id,
            assessed_at=self._now(),
            cc1=self.evaluate_cc1(entity_id=entity_id, **cc1_kwargs),
            cc2=self.evaluate_cc2(entity_id=entity_id, **cc2_kwargs),
            cc3=self.evaluate_cc3(entity_id=entity_id, **cc3_kwargs),
            cc4=self.evaluate_cc4(entity_id=entity_id, **cc4_kwargs),
            cc5=self.evaluate_cc5(entity_id=entity_id, **cc5_kwargs),
            cc6=self.evaluate_cc6(entity_id=entity_id, **cc6_kwargs),
            cc7=self.evaluate_cc7(entity_id=entity_id, **cc7_kwargs),
            cc8=self.evaluate_cc8(entity_id=entity_id, **cc8_kwargs),
            cc9=self.evaluate_cc9(entity_id=entity_id, **cc9_kwargs),
        )
