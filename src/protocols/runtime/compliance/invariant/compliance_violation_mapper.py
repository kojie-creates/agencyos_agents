"""
Compliance Violation Mapper — WQ-UNI-169
=========================================
Governed artifact — do not modify without architectural review.

Maps compliance engine violation_type strings (from ControlViolationRecord)
to their corresponding UCL control_id and ResolutionType for use by
_apply_compliance_enforcement() in HostRouter.

This module is the wiring layer only — it contains no enforcement logic.
Enforcement is performed by EnforcementGate in enforcement_gate.py.

Design constraints:
  - Keys are violation_type strings as written by compliance engines into
    ControlViolationRecord.violation_type.
  - Values are (control_id, ResolutionType) pairs.
  - control_id must be registered in ucl_criticality_registry.py.
  - Fail-closed: callers must treat an unmapped violation_type as BLOCKED_HARD.
    Use get_compliance_mapping() which raises UnmappedViolationTypeError on
    missing keys.
  - Do NOT modify individual compliance engines. This mapper intercepts
    already-written ControlViolationRecord entries.

Mapping rationale:
  vendor_risk_escalation       → UCL-009 Pseudonymisation / EXISTENCE
      Vendor risk escalation indicates a privacy/pseudonymisation control
      gap. T3, exception-eligible under standard conditions. The required
      pseudonymisation record must be created.

  hipaa_audit_violation        → UCL-014 Immutable Audit Event Log / EXISTENCE
      HIPAA requires an immutable audit trail for PHI access and disclosures.
      Absence of the audit record is an EXISTENCE violation on the T1
      Immutable Audit Event Log control.

  eu_ai_act_high_risk_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
      A high-risk AI system operating without declared authority legitimacy
      requires architectural change — STRUCTURAL resolution. Maps to the T1
      Authority Legitimacy Gate, always BLOCKED_HARD.

  cra_vulnerability_violation  → UCL-011 Admissibility Gate / EXISTENCE
      An unaddressed CRA vulnerability means the admissibility gate has not
      been satisfied for this execution scope. EXISTENCE — the boundary
      condition must be established. T1 control.

  sod_conflict_violation       → UCL-016 Separation of Duties / AUTHORITY
      A separation-of-duties conflict means the actor/action assignment must
      change. AUTHORITY resolution. UCL-016 is T2 but SoD AUTHORITY violations
      produce BLOCKED_EXCEPTION — non-exceptionable by violation type.

  attestation_integrity_violation → UCL-006 HMAC Attestation Integrity / EXISTENCE
      Missing or invalid HMAC attestation integrity record. T1 immediate-risk
      control. EXISTENCE violation — the attestation must be created.

  framework_registration_violation → UCL-015 Non-Repudiation Binding / EXISTENCE
      A regulatory framework that is not registered cannot be bound to a
      non-repudiation artifact. EXISTENCE violation. UCL-015 is T2.
"""

from __future__ import annotations

from typing import NamedTuple

from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType


# ---------------------------------------------------------------------------
# Error type
# ---------------------------------------------------------------------------

class UnmappedViolationTypeError(KeyError):
    """
    Raised when a violation_type has no entry in COMPLIANCE_VIOLATION_MAP.

    Callers receiving this error must treat the violation as BLOCKED_HARD
    (fail-closed). The violation_type and a recommended action are embedded
    in the exception message for observability.
    """


# ---------------------------------------------------------------------------
# Mapping entry
# ---------------------------------------------------------------------------

class ComplianceViolationEntry(NamedTuple):
    """Maps a single compliance violation_type to its UCL control and resolution type."""
    control_id: str
    resolution_type: ResolutionType


# ---------------------------------------------------------------------------
# Canonical map (static, module-level — read-only after construction)
# ---------------------------------------------------------------------------

COMPLIANCE_VIOLATION_MAP: dict[str, ComplianceViolationEntry] = {
    # --- Existing violation type (vendor_risk/engine.py) ---
    "vendor_risk_escalation": ComplianceViolationEntry(
        control_id="UCL-009",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- HIPAA compliance engines ---
    "hipaa_audit_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- EU AI Act compliance engines ---
    "eu_ai_act_high_risk_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- CRA compliance engine ---
    "cra_vulnerability_violation": ComplianceViolationEntry(
        control_id="UCL-011",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- SoD engine ---
    "sod_conflict_violation": ComplianceViolationEntry(
        control_id="UCL-016",
        resolution_type=ResolutionType.AUTHORITY,
    ),
    # --- Attestation integrity ---
    "attestation_integrity_violation": ComplianceViolationEntry(
        control_id="UCL-006",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- Framework registration ---
    "framework_registration_violation": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- Privacy Governance engine (WQ-UNI-173) ---
    # privacy_governance_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     A non-compliant privacy governance posture means the required audit
    #     record of privacy practices has not been established. EXISTENCE
    #     violation on the T1 Immutable Audit control.
    "privacy_governance_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- Security Training engine (WQ-UNI-173) ---
    # security_training_violation → UCL-017 Human Oversight / EXISTENCE
    #     Required security training that is overdue or failed means the human
    #     oversight competence requirement has not been satisfied. EXISTENCE
    #     violation — the training completion record must be created.
    "security_training_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- Incident Response engine (WQ-UNI-172) ---
    # incident_response_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     A critical/high severity incident detected without handling means the
    #     required incident response audit record has not been established.
    #     EXISTENCE violation on the T1 Immutable Audit control.
    "incident_response_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- Log Retention engine (WQ-UNI-172) ---
    # log_retention_violation → UCL-014 Immutable Audit Event Log / VALIDITY
    #     A log retention policy breach means logs exist but are not retained
    #     for the required period — the retention state is invalid. VALIDITY
    #     violation against UCL-014.
    "log_retention_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- Secure Disposal engine (WQ-UNI-172) ---
    # secure_disposal_violation → UCL-003 Encryption at Rest / VALIDITY
    #     Failed or skipped secure disposal leaves key material in an invalid
    #     state — the encrypted key record is not properly destroyed. VALIDITY
    #     violation against UCL-003 Encryption at Rest.
    "secure_disposal_violation": ComplianceViolationEntry(
        control_id="UCL-003",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-176: ControlViolationWriter Integration ---
    # finra_principal_violation → UCL-016 Separation of Duties / AUTHORITY
    #     A FINRA registered principal approval violation means the actor/action
    #     assignment violates supervisory requirements. AUTHORITY resolution —
    #     the approval chain must be restructured with a qualified principal.
    "finra_principal_violation": ComplianceViolationEntry(
        control_id="UCL-016",
        resolution_type=ResolutionType.AUTHORITY,
    ),
    # finra_wsp_violation → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     FINRA WSP documentation that fails validation means the required
    #     written supervisory procedures record has not been properly established.
    #     EXISTENCE violation — the WSP document must be created.
    "finra_wsp_violation": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # sec_reg_sci_notification_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     SEC Reg SCI notification failure means the required 24-hour notification
    #     audit record has not been established. EXISTENCE violation on the
    #     T1 Immutable Audit control.
    "sec_reg_sci_notification_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # iso42001_risk_violation → UCL-013 Authority Legitimacy Gate / EXISTENCE
    #     ISO 42001 risk assessment violation means the required risk assessment
    #     record has not been properly established. EXISTENCE violation —
    #     the risk assessment must be created with valid parameters.
    "iso42001_risk_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # iso42001_lifecycle_violation → UCL-011 Admissibility Gate / EXISTENCE
    #     ISO 42001 lifecycle documentation violation means the required
    #     lifecycle phase mapping has not been properly established.
    #     EXISTENCE violation — the lifecycle documentation must be created.
    "iso42001_lifecycle_violation": ComplianceViolationEntry(
        control_id="UCL-011",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-174: Jurisdiction Conflict engine ---
    # jurisdiction_conflict_violation → UCL-012 Jurisdiction Alignment / STRUCTURAL
    #     A jurisdiction conflict means divergent compliance requirements exist
    #     across jurisdictions. STRUCTURAL resolution — the conflict must be
    #     resolved via most-restrictive-wins precedence.
    "jurisdiction_conflict_violation": ComplianceViolationEntry(
        control_id="UCL-012",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- WQ-UNI-174: Lifecycle Coverage engine ---
    # lifecycle_coverage_violation → UCL-011 Admissibility Gate / EXISTENCE
    #     A lifecycle coverage gap means the required lifecycle stage control
    #     mapping has not been properly established. EXISTENCE violation —
    #     the coverage record must be created.
    "lifecycle_coverage_violation": ComplianceViolationEntry(
        control_id="UCL-011",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-174: NIS2 Alignment engine ---
    # nis2_alignment_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     A NIS2 compliance gap means the required operational continuity
    #     audit record has not been properly established. EXISTENCE violation
    #     on the T1 Immutable Audit control.
    "nis2_alignment_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-174: Posture engine ---
    # posture_non_compliance → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     A multi-framework compliance posture that is NON_COMPLIANT requires
    #     architectural change to achieve compliance. STRUCTURAL resolution.
    "posture_non_compliance": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- WQ-UNI-175: EU AI Act ART-10 Data Governance ---
    # art10_governance_violation → UCL-011 Admissibility Gate / EXISTENCE
    #     ART-10 data governance non-compliance means the required data
    #     governance record has not been properly established. EXISTENCE
    #     violation — the governance control must be created.
    "art10_governance_violation": ComplianceViolationEntry(
        control_id="UCL-011",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-175: EU AI Act ART-11 Technical Documentation ---
    # art11_documentation_violation → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     ART-11 technical documentation gap means the required Annex IV
    #     technical documentation record has not been properly established.
    #     EXISTENCE violation — the documentation package must be created.
    "art11_documentation_violation": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-175: EU AI Act ART-13 Transparency ---
    # art13_transparency_violation → UCL-017 Human Oversight / EXISTENCE
    #     ART-13 transparency gap means the required instructions-for-use
    #     record has not been properly established. EXISTENCE violation —
    #     the transparency package must be created.
    "art13_transparency_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-175: EU AI Act ART-15 Accuracy, Robustness & Cybersecurity ---
    # art15_accuracy_violation → UCL-018 Adversarial Input Detection / VALIDITY
    #     ART-15 compliance gap means the system's accuracy/robustness/cybersecurity
    #     measures are invalid — they do not meet declared thresholds. VALIDITY
    #     violation against UCL-018.
    "art15_accuracy_violation": ComplianceViolationEntry(
        control_id="UCL-018",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-177: ControlViolationWriter Integration (7 engines) ---
    # iso42001_competence_violation → UCL-017 Human Oversight / EXISTENCE
    #     ISO 42001 personnel competence violation means the required competence
    #     or training record has not been properly established. EXISTENCE
    #     violation — the competence/training record must be created.
    "iso42001_competence_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # sr11_7_risk_tiering_violation → UCL-013 Authority Legitimacy Gate / EXISTENCE
    #     SR 11-7 model risk tiering violation means the required tier criteria
    #     or tier assignment record has not been properly established.
    #     EXISTENCE violation — the tier record must be created.
    "sr11_7_risk_tiering_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # sr11_7_challenger_violation → UCL-013 Authority Legitimacy Gate / AUTHORITY
    #     SR 11-7 challenger validation violation means the validator independence
    #     requirement or challenger validation process has been violated.
    #     AUTHORITY resolution — the validator assignment must be restructured.
    "sr11_7_challenger_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.AUTHORITY,
    ),
    # brazil_classification_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     Brazil PL-2338/2023 classification violation means the input validation
    #     for risk classification has failed (null input). STRUCTURAL resolution
    #     — the classification input must be corrected.
    "brazil_classification_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # brazil_aia_violation → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     Brazil AIA violation means an AIA report was attempted for a non-HIGH
    #     risk system, violating the AIA workflow requirements. EXISTENCE
    #     violation — the AIA process must follow the proper risk classification.
    "brazil_aia_violation": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # hti1_transparency_violation → UCL-017 Human Oversight / EXISTENCE
    #     ONC HTI-1 transparency violation means a DSI label was not found in
    #     the registry when compliance was checked. EXISTENCE violation —
    #     the DSI transparency label must be registered.
    "hti1_transparency_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # governance_bias_violation → UCL-018 Bias & Fairness Monitoring / VALIDITY
    #     Governance bias remediation violation means a bias alert was triggered
    #     and remediation was initiated. VALIDITY violation — the bias condition
    #     requires remediation to restore valid model operation.
    "governance_bias_violation": ComplianceViolationEntry(
        control_id="UCL-018",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-407: HIPAA NPP acknowledgement enforcement ---
    # hipaa_npp_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     PHI access without a confirmed HIPAA Notice of Privacy Practices
    #     acknowledgement means the required NPP acknowledgement record has
    #     not been established. EXISTENCE violation on the T1 Immutable Audit
    #     control. BLOCKED_HARD — T1 controls are never exceptionable.
    "hipaa_npp_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-408: SOC 2 Availability engine ---
    # soc2_availability_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     SOC 2 A1.1/A1.3 availability SLA non-compliance or overdue recovery
    #     testing means the required availability compliance record has not been
    #     properly established. EXISTENCE violation on the T1 Immutable Audit
    #     control. UCL-014 is T1 → BLOCKED_HARD.
    "soc2_availability_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-440: EU AI Act Art 52 Transparency Labeling ---
    # transparency_disclosure_absent → UCL-017 Human Oversight / EXISTENCE
    #     Art 52 disclosure not made to natural persons interacting with an
    #     emotion recognition, biometric categorisation, or deep-fake system.
    #     EXISTENCE violation — the required disclosure must be established
    #     before deployment. UCL-017 Human Oversight.
    "transparency_disclosure_absent": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-441: GPAI Arts 50–54 Governance ---
    # gpai_governance_field_missing → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     GPAI model card or incident report is missing required fields under
    #     EU AI Act Arts 50–54. EXISTENCE violation — the documentation record
    #     must be created with all required fields before the model is deployed.
    "gpai_governance_field_missing": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-442: eIDAS 2.0 Digital Identity ---
    # Granular wallet attribute violations all map to UCL-013 Authority
    # Legitimacy Gate / EXISTENCE: identity not established means the actor
    # lacks the verified authority required to proceed.
    "missing_identity_verified": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "identity_not_verified": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "missing_trust_service_provider": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "invalid_trust_service_provider": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.VALIDITY,
    ),
    "missing_assurance_level": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "invalid_assurance_level": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-443: eIDAS 2.0 Qualified Signatures ---
    # Certificate/signature integrity violations → UCL-006 HMAC Attestation
    # Integrity. Missing or expired certificate means the attestation chain
    # cannot be verified — EXISTENCE or VALIDITY depending on whether the
    # field is absent or present-but-invalid.
    "missing_signature_type": ComplianceViolationEntry(
        control_id="UCL-006",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "invalid_signature_type": ComplianceViolationEntry(
        control_id="UCL-006",
        resolution_type=ResolutionType.VALIDITY,
    ),
    "missing_certificate_valid_until": ComplianceViolationEntry(
        control_id="UCL-006",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "certificate_expired": ComplianceViolationEntry(
        control_id="UCL-006",
        resolution_type=ResolutionType.VALIDITY,
    ),
    "invalid_certificate_valid_until": ComplianceViolationEntry(
        control_id="UCL-006",
        resolution_type=ResolutionType.VALIDITY,
    ),
    "missing_signatory_id": ComplianceViolationEntry(
        control_id="UCL-006",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    "invalid_signatory_id": ComplianceViolationEntry(
        control_id="UCL-006",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-444: FTC Section 5 Gate ---
    # unfair_or_deceptive_practice → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     A practice presenting unmitigated high consumer harm risk under
    #     15 U.S.C. § 45 requires architectural change to the practice design.
    #     STRUCTURAL resolution — the practice itself must be restructured.
    "unfair_or_deceptive_practice": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- WQ-UNI-445: FTC Health Breach Notification ---
    # breach_notification_failure → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     FTC Health Breach Notification Rule breach not documented within
    #     required timeframe. EXISTENCE violation — the notification audit
    #     record must be created. UCL-014 T1 → BLOCKED_HARD.
    "breach_notification_failure": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-446: FDA Information Blocking (21 CFR 171) ---
    # information_blocking → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     EHI access denied without a valid 21 CFR 171 exception. EXISTENCE
    #     violation — the access denial audit record must establish the
    #     applicable exception. UCL-014 T1 → BLOCKED_HARD.
    "information_blocking": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-447: FDA SaMD Validation ---
    # missing_lifecycle_evidence → UCL-011 Admissibility Gate / EXISTENCE
    #     SaMD submission missing required lifecycle evidence (predicate,
    #     clinical validation, or software description). EXISTENCE violation —
    #     the lifecycle documentation must be established before submission.
    "missing_lifecycle_evidence": ComplianceViolationEntry(
        control_id="UCL-011",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-448 Group B: LGPD Art 20 ---
    # lgpd_art20_explanation_violation → UCL-017 Human Oversight / EXISTENCE
    #     LGPD Art 20 right-to-explanation request denied without legal basis.
    #     EXISTENCE violation — the explanation record must be created.
    "lgpd_art20_explanation_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-448 Group B: LGPD Art 33 ---
    # lgpd_art33_cross_border_violation → UCL-012 Jurisdiction Alignment / STRUCTURAL
    #     LGPD Art 33 cross-border transfer lacks a valid legal basis.
    #     STRUCTURAL resolution — the transfer arrangement must be restructured.
    "lgpd_art33_cross_border_violation": ComplianceViolationEntry(
        control_id="UCL-012",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- WQ-UNI-448 Group B: EU AI Act Art 9 ---
    # art9_risk_management_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     Art 9 risk management gap means the AI system's risk classification
    #     or mitigation record is invalid. STRUCTURAL resolution required.
    "art9_risk_management_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- WQ-UNI-448 Group B: EU AI Act Art 14 ---
    # eu_ai_act_art14_human_oversight_violation → UCL-017 Human Oversight / EXISTENCE
    #     Art 14 human oversight gap — required oversight was not obtained for
    #     a high-risk decision. EXISTENCE violation — the oversight record must
    #     be established.
    "eu_ai_act_art14_human_oversight_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-448 Group B: EU AI Act Art 16-29 ---
    # art16_29_conformity_pack_violation → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     Art 16-29 conformity pack missing or incomplete. EXISTENCE violation —
    #     the conformity documentation package must be created.
    "art16_29_conformity_pack_violation": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-448 Group B: EU AI Act Art 72 ---
    # art72_post_market_violation → UCL-018 Adversarial Input Detection / VALIDITY
    #     Art 72 post-market monitoring gap — monitoring data is missing or
    #     the monitoring cadence has lapsed. VALIDITY violation.
    "art72_post_market_violation": ComplianceViolationEntry(
        control_id="UCL-018",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-3077 Group B: EU AI Act Art 42-49 Conformity ---
    # conformity_assessment_non_conform → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     Art 42-43 conformity assessment returned non_conform — the required
    #     conformity documentation is missing or incomplete. EXISTENCE violation
    #     on UCL-015.
    "conformity_assessment_non_conform": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # certificate_revoked → UCL-003 Encryption at Rest / VALIDITY
    #     Art 46 certificate of compliance revoked — previously valid status is
    #     now invalidated. VALIDITY violation on UCL-003.
    "certificate_revoked": ComplianceViolationEntry(
        control_id="UCL-003",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-448 Group B: SOC 2 Privacy CC ---
    # soc2_privacy_cc_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     SOC 2 Privacy CC (P1–P8) non-compliance means the required privacy
    #     criterion record has not been established. EXISTENCE violation.
    "soc2_privacy_cc_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-448 Group B: HIPAA Security Rule ---
    # hipaa_security_rule_violation → UCL-003 Encryption at Rest / VALIDITY
    #     HIPAA Security Rule safeguard assessment failed. VALIDITY violation —
    #     the safeguard measure is present but does not meet requirements.
    "hipaa_security_rule_violation": ComplianceViolationEntry(
        control_id="UCL-003",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-448 Group B: DORA Third-Party Risk ---
    # dora_third_party_violation → UCL-009 Pseudonymisation / EXISTENCE
    #     DORA Art 28-30 third-party ICT provider without valid MCP attestation
    #     or due-diligence record. EXISTENCE violation — the MCP/due-diligence
    #     record must be established.
    "dora_third_party_violation": ComplianceViolationEntry(
        control_id="UCL-009",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-448 Group B: NIS2 Supply Chain ---
    # nis2_supply_chain_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     NIS2 supply chain security check failed — required supplier security
    #     record has not been established. EXISTENCE violation on UCL-014.
    "nis2_supply_chain_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # ---------------------------------------------------------------------------
    # Group C — Brazil PL-2338, LGPD Art 48, LGPD DPO, HIPAA NPP (WQ-UNI-448)
    # ---------------------------------------------------------------------------
    # brazil_pl2338_ai_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     Operation attempted without PL-2338/2023 risk classification or outside
    #     declared operating mode. STRUCTURAL violation on UCL-013.
    "brazil_pl2338_ai_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # lgpd_art48_breach_notification_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     LGPD Art 48 ANPD notification window breached — breach incident lacks
    #     required notification obligations. EXISTENCE violation on UCL-014.
    "lgpd_art48_breach_notification_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # lgpd_dpo_registration_violation → UCL-017 Human Oversight / EXISTENCE
    #     DPO/Encarregado not reachable or not registered; LGPD Art 41 contact
    #     publication requirement unmet. EXISTENCE violation on UCL-017.
    "lgpd_dpo_registration_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # ---------------------------------------------------------------------------
    # Group D — GDPR, EU AI Act Art12, DORA (WQ-UNI-448)
    # ---------------------------------------------------------------------------
    # gdpr_art5_principles_violation → UCL-012 Jurisdiction Alignment / STRUCTURAL
    #     One or more GDPR Art 5 data processing principles are not satisfied
    #     (lawfulness, purpose limitation, data minimisation, etc.).
    "gdpr_art5_principles_violation": ComplianceViolationEntry(
        control_id="UCL-012",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # gdpr_art13_transparency_violation → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     Required Art 13 privacy-notice elements missing for direct data collection.
    "gdpr_art13_transparency_violation": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # gdpr_art14_transparency_violation → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     Required Art 14 privacy-notice elements missing for indirect data collection.
    "gdpr_art14_transparency_violation": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # gdpr_art17_erasure_violation → UCL-009 Pseudonymisation / EXISTENCE
    #     Data erasure request not fulfilled within required timeframe.
    "gdpr_art17_erasure_violation": ComplianceViolationEntry(
        control_id="UCL-009",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # gdpr_art20_portability_violation → UCL-009 Pseudonymisation / VALIDITY
    #     Data portability request not fulfilled in machine-readable format.
    "gdpr_art20_portability_violation": ComplianceViolationEntry(
        control_id="UCL-009",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # gdpr_art22_automated_decision_violation → UCL-017 Human Oversight / STRUCTURAL
    #     Automated decision without human review safeguard or data subject notification.
    "gdpr_art22_automated_decision_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # gdpr_art35_dpia_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     High-risk processing without completed DPIA before processing commenced.
    "gdpr_art35_dpia_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # art12_logging_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     EU AI Act Art 12 logging requirement not met: logs disabled or retention
    #     period insufficient for high-risk AI system.
    "art12_logging_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # dora_ict_risk_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     DORA Art 6 ICT risk management framework not documented or risk appetite
    #     not formally set by the management body.
    "dora_ict_risk_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # dora_incident_violation → UCL-014 Immutable Audit Event Log / VALIDITY
    #     DORA Art 17 major ICT incident not classified or not reported within SLA.
    "dora_incident_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # dora_resilience_violation → UCL-018 Adversarial Input Detection / VALIDITY
    #     DORA Art 25 TLPT/resilience test not completed within required cycle.
    "dora_resilience_violation": ComplianceViolationEntry(
        control_id="UCL-018",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # ---------------------------------------------------------------------------
    # Group E — US NIST AI RMF (WQ-UNI-448)
    # ---------------------------------------------------------------------------
    # nist_rmf_govern_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     NIST AI RMF Govern function incomplete: risk governance policies not
    #     established or accountability roles not assigned.
    "nist_rmf_govern_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # nist_rmf_map_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     NIST AI RMF Map function incomplete: AI system context or risk categories
    #     not mapped to organisational risk tolerance.
    "nist_rmf_map_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # nist_rmf_measure_violation → UCL-018 Adversarial Input Detection / VALIDITY
    #     NIST AI RMF Measure function incomplete: trustworthiness metrics not
    #     defined or AI risk measurement not performed.
    "nist_rmf_measure_violation": ComplianceViolationEntry(
        control_id="UCL-018",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # nist_rmf_manage_violation → UCL-017 Human Oversight / EXISTENCE
    #     NIST AI RMF Manage function incomplete: identified risks not prioritised
    #     or response plans not enacted.
    "nist_rmf_manage_violation": ComplianceViolationEntry(
        control_id="UCL-017",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # ---------------------------------------------------------------------------
    # Group F — Canada PIPEDA / AIDA (WQ-UNI-448)
    # ---------------------------------------------------------------------------
    # pipeda_consent_violation → UCL-009 Pseudonymisation / EXISTENCE
    #     PIPEDA meaningful consent not obtained or data processed beyond consented
    #     purpose. EXISTENCE violation on UCL-009.
    "pipeda_consent_violation": ComplianceViolationEntry(
        control_id="UCL-009",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # aida_accuracy_violation → UCL-018 Adversarial Input Detection / VALIDITY
    #     AIDA accuracy or bias thresholds not met for the declared impact level.
    "aida_accuracy_violation": ComplianceViolationEntry(
        control_id="UCL-018",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # aida_transparency_violation → UCL-015 Non-Repudiation Binding / EXISTENCE
    #     AIDA disclosure notice required but not generated or delivered.
    "aida_transparency_violation": ComplianceViolationEntry(
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # prohibited_ai_practice → UCL-011 Admissibility Gate / AUTHORITY
    #     Operation constitutes a prohibited AI practice under AIDA; must be blocked.
    "prohibited_ai_practice": ComplianceViolationEntry(
        control_id="UCL-011",
        resolution_type=ResolutionType.AUTHORITY,
    ),
    # --- WQ-UNI-3076: EU AI Act Art 6-8 High-Risk Classification ---
    # high_risk_misclassification → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     A high-risk AI system misclassification means the Art 6(1)/6(2)
    #     classification rules were not properly applied. STRUCTURAL resolution
    #     — the classification assessment must be corrected. UCL-013 is T1 →
    #     BLOCKED_HARD.
    "high_risk_misclassification": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- WQ-UNI-3078: AU Privacy Act s13G Civil Penalties ---
    # au_s13g_civil_penalty_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     A serious or repeated interference with privacy under s13G of the
    #     Privacy Act 1988 (Cth) means the entity's authority to process personal
    #     information has been fundamentally compromised. STRUCTURAL resolution —
    #     the interference must be remediated and penalty exposure addressed.
    #     UCL-013 is T1 → BLOCKED_HARD. Maximum penalty: AUD 50M.
    "au_s13g_civil_penalty_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- WQ-UNI-3079: NZ Privacy Act 2020 Information Privacy Principles (IPPs 1-13) ---
    # nz_ipp_violation → UCL-014 Immutable Audit Event Log / EXISTENCE
    #     An IPP compliance violation means the required privacy principle record
    #     has not been properly established for a New Zealand agency processing
    #     personal information. EXISTENCE violation — the compliance record must
    #     be created or remediated. UCL-014 is T1 → BLOCKED_HARD.
    "nz_ipp_violation": ComplianceViolationEntry(
        control_id="UCL-014",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # --- WQ-UNI-3080: NZ Privacy Act 2020 Part 7 Subpart 3 Notifiable Privacy Breach ---
    # nz_npb_violation → UCL-011 Admissibility Gate / EXISTENCE
    #     NZ NPB violation means a notifiable privacy breach has been detected
    #     but the required notification to the Privacy Commissioner has not been
    #     completed. EXISTENCE violation — the notification record must be created.
    #     UCL-011 Admissibility Gate is T1 → BLOCKED_HARD.
    "nz_npb_violation": ComplianceViolationEntry(
        control_id="UCL-011",
        resolution_type=ResolutionType.EXISTENCE,
    ),
    # nz_npb_late_notification → UCL-003 Encryption at Rest / VALIDITY
    #     NZ NPB notification past the 72-hour window makes the notification
    #     record invalid — it was not submitted within the statutory timeframe.
    #     VALIDITY violation against UCL-003 Encryption at Rest (the notification
    #     record's timeliness guarantee is invalid).
    "nz_npb_late_notification": ComplianceViolationEntry(
        control_id="UCL-003",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # --- WQ-UNI-3082: PCI DSS v4.0 Cross-Reference Framework ---
    # pci_dss_requirement_gap → UCL-003 Encryption at Rest / VALIDITY
    #     A PCI DSS requirement gap means the required security control has not
    #     been properly assessed or implemented. VALIDITY violation — the control
    #     record does not meet PCI DSS compliance requirements. Mapped to UCL-003
    #     as the encryption-at-rest control baseline applies across cardholder data
    #     protection.
    "pci_dss_requirement_gap": ComplianceViolationEntry(
        control_id="UCL-003",
        resolution_type=ResolutionType.VALIDITY,
    ),
    # pci_dss_cde_scope_violation → UCL-013 Authority Legitimacy Gate / STRUCTURAL
    #     A PCI DSS CDE scope violation means a system component's scope within
    #     the cardholder data environment is undetermined or misclassified.
    #     STRUCTURAL resolution — the CDE boundary must be re-assessed and the
    #     component's authority to connect to the CDE must be established.
    #     UCL-013 is T1 → BLOCKED_HARD.
    "pci_dss_cde_scope_violation": ComplianceViolationEntry(
        control_id="UCL-013",
        resolution_type=ResolutionType.STRUCTURAL,
    ),
    # --- WQ-UNI-3081: ISO/IEC 27001:2022 Cross-Reference Framework ---
    # iso_27001_control_gap_violation → UCL-003 Encryption at Rest / VALIDITY
    #     ISO 27001 Annex A control gap means the required ISMS control has not
    #     been assessed or is missing from the security posture. VALIDITY violation
    #     — the control record does not meet ISMS compliance requirements.
    "iso_27001_control_gap_violation": ComplianceViolationEntry(
        control_id="UCL-003",
        resolution_type=ResolutionType.VALIDITY,
    ),
}


# ---------------------------------------------------------------------------
# Public accessor — always prefer this over direct dict access
# ---------------------------------------------------------------------------

def get_compliance_mapping(violation_type: str) -> ComplianceViolationEntry:
    """
    Return the ComplianceViolationEntry for the given violation_type.

    Parameters
    ----------
    violation_type:
        A compliance engine violation_type string as written into
        ControlViolationRecord.violation_type (e.g. "hipaa_audit_violation").

    Returns
    -------
    ComplianceViolationEntry
        The (control_id, resolution_type) pair for this violation type.

    Raises
    ------
    UnmappedViolationTypeError
        If violation_type is not in COMPLIANCE_VIOLATION_MAP. Callers must
        treat this as a fail-closed BLOCKED_HARD condition.
    """
    try:
        return COMPLIANCE_VIOLATION_MAP[violation_type]
    except KeyError:
        raise UnmappedViolationTypeError(
            f"Violation type '{violation_type}' has no entry in "
            f"COMPLIANCE_VIOLATION_MAP. "
            f"This is a fail-closed condition — treat as BLOCKED_HARD. "
            f"Add a mapping entry to compliance_violation_mapper.py to resolve. "
            f"Known types: {sorted(COMPLIANCE_VIOLATION_MAP.keys())}"
        ) from None
