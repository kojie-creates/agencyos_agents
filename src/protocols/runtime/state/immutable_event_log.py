"""
Immutable append-only event log storage — WQ-236, WQ-316, WQ-371, WQ-UNI-191, WQ-UNI-204.

SYSTEM OF RECORD
----------------
This module is the authoritative, reconstructable system of record for all
Orin runtime state.  Every governance decision, system action, override, and
system event MUST be emitted here.  Full system state is derivable by replaying
this log from the beginning.  No other storage layer (snapshot store, in-memory
cache, etc.) is authoritative — those are performance-optimised views derived
from this log.

APPEND-ONLY INVARIANT
---------------------
The log is strictly append-only.  No update or delete operations are exposed at
any API level.  This invariant is a hard architectural constraint; any code path
that mutates or removes an existing record violates the system-of-record
guarantee and must be rejected.

File-based JSON log. No update, no delete. Enforces immutability at API level.
Schema authority: context/governance/causal_trace_schema.md

WQ-316 additions:
  - Write-ahead logging (WAL): each event is pre-written to a .wal sidecar and
    flushed to disk before committing to the primary log.  The WAL entry is
    removed only after the primary write succeeds, making partial failures
    detectable on the next open().
  - Fallback log path: if the primary write fails the event is routed to an
    independent fallback file so no decision is silently lost.
  - Dropped-event detection: detect_dropped_events() finds per-trace sequence
    gaps that indicate missing events.
  - Audit completeness check: audit_completeness() returns a provable pass/fail
    verdict covering WAL residue, fallback spill, and sequence gaps.

WQ-371 additions:
  - SYSTEM_OF_RECORD constant — explicit declaration of authority.
  - APPEND_ONLY constant — explicit declaration of the immutability invariant.
  - EventType enum — canonical registry of all permitted event_type values,
    covering the four mandated categories: decision, action, override,
    system_event.
"""

from __future__ import annotations

import enum
import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, Iterator, List, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.state.crypto_signer import CryptoSigner
    from src.protocols.runtime.state.integrity_breach_handler import IntegrityBreachHandler

# WQ-UNI-240: Module-level import of get_breach_handler. Previously imported
# only inside __init__ and audit_integrity, which caused a latent NameError
# at ImmutableEventLog construction time unless another code path had already
# warmed up the local import. Hoisting to module scope makes the symbol
# unconditionally available and lets tests monkeypatch
# runtime.state.immutable_event_log.get_breach_handler directly.
from src.protocols.runtime.state.integrity_breach_handler import get_breach_handler


# ---------------------------------------------------------------------------
# WQ-371: System-of-record and append-only invariant declarations
# ---------------------------------------------------------------------------

#: Explicit declaration that ImmutableEventLog is the system of record.
#: All Orin runtime state is authoritative here and derived elsewhere.
SYSTEM_OF_RECORD: bool = True

#: Explicit declaration of the append-only invariant.
#: No update or delete operations are permitted at any API level.
APPEND_ONLY: bool = True


# ---------------------------------------------------------------------------
# WQ-371: Canonical event type registry
# ---------------------------------------------------------------------------

class EventType(str, enum.Enum):
    """
    Canonical registry of all permitted event_type values for EventRecord.

    Categories map to the four types mandated by WQ-371:

    decision      — A governance decision was evaluated and recorded.
                    Concrete values: "governance_decision".
    action        — A system-initiated action was executed (e.g. rule
                    application, policy enforcement, automated workflow step).
                    Concrete values: "rule_applied", "policy_enforced",
                    "workflow_step".
    override      — A human or authorised actor overrode a system decision or
                    governance outcome.
                    Concrete values: "human_override", "override_applied".
    system_event  — Infrastructure / bookkeeping events that do not fit the
                    decision/action/override categories.
                    Concrete values: "state_snapshot", "system_log",
                    "audit_export", "retention_deletion".

    When appending events, callers SHOULD use the string values defined here.
    The event log accepts free-form strings for backwards-compatibility, but
    new emitters MUST use a value from this enum.
    """

    # --- decision category ---
    governance_decision = "governance_decision"

    # --- action category ---
    rule_applied = "rule_applied"
    policy_enforced = "policy_enforced"
    workflow_step = "workflow_step"

    # --- override category ---
    human_override = "human_override"
    override_applied = "override_applied"

    # --- system_event category ---
    state_snapshot = "state_snapshot"
    system_log = "system_log"
    audit_export = "audit_export"
    retention_deletion = "retention_deletion"

    # --- rtk category ---
    rtk_cross_framework_violation = "rtk_cross_framework_violation"
    rtk_control_alert = "rtk_control_alert"

    # --- supply chain category ---
    ucl_014_supply_chain_event = "ucl_014_supply_chain_event"

    # --- compliance/violation category ---
    ucl_control_violation = "ucl_control_violation"
    sod_violation = "sod_violation"
    determinism_check_passed = "determinism_check_passed"
    determinism_violation = "determinism_violation"
    actor_attribution = "actor_attribution"
    boundary_check = "boundary_check"
    governance_incident = "governance_incident"

    # --- enforcement/condition category ---
    enforcement_decision = "enforcement_decision"
    condition_evaluation = "condition_evaluation"

    # --- shadow mode category ---
    shadow_decision_recorded = "shadow_decision_recorded"
    shadow_mode_transition = "shadow_mode_transition"

    # --- WQ-UNI-197: role-to-human escalation category ---
    # Classified under "action" per contract §9 (governance-emission action:
    # OBEXGATE hands an escalation trigger off to the customer surface).
    escalation_trigger_sent = "escalation_trigger_sent"
    escalation_trigger_unresolvable = "escalation_trigger_unresolvable"
    escalation_trigger_acknowledged = "escalation_trigger_acknowledged"

    # --- WQ-UNI-199: decision-appeal category ---
    appeal_filed = "appeal_filed"
    appeal_decided = "appeal_decided"

    # --- WQ-UNI-202: SIEM egress category ---
    siem_egress_failure = "siem_egress_failure"

    # --- WQ-UNI-201: alert delivery transport category ---
    # Classified under "action" per contract §5 (governance-emission action:
    # OBEXGATE hands a transport handoff, receives confirmation, or records
    # an audited governance-plane transport mutation).
    alert_dispatched = "alert_dispatched"
    alert_confirmed = "alert_confirmed"
    alert_delivery_failed = "alert_delivery_failed"
    alert_delivery_unconfirmed = "alert_delivery_unconfirmed"
    alert_transport_disabled = "alert_transport_disabled"
    alert_transport_enabled = "alert_transport_enabled"

    # --- WQ-UNI-208: EU AI Act Art-14 human oversight category ---
    # action sub-category
    art14_interpret = "art14_interpret"
    art14_halt = "art14_halt"
    art14_resume = "art14_resume"
    art14_handover = "art14_handover"
    # override sub-category
    art14_override = "art14_override"
    # violation sub-category
    art14_oversight_violation = "art14_oversight_violation"

    # --- WQ-UNI-223: event-triggered report lifecycle category ---
    # Classified under "action" per contract §4.3 (governance-emission action:
    # OBEXGATE generates and delivers a triggered violation report).
    report_immediately_triggered = "report_immediately_triggered"
    report_delivery_confirmed = "report_delivery_confirmed"
    report_delivery_failed = "report_delivery_failed"
    report_delivery_unconfirmed = "report_delivery_unconfirmed"

    # --- WQ-UNI-212: LGPD Article 18 data subject rights category ---
    # Classified under "action" per contract §2.3 (governance-emission action:
    # OBEXGATE assembles evidence and proves the audit trail).
    article18_intake_received = "article18_intake_received"
    article18_timeline_extension_declared = "article18_timeline_extension_declared"
    article18_response_delivered = "article18_response_delivered"
    article18_evidence_redacted = "article18_evidence_redacted"
    article18_cross_border_routing_required = "article18_cross_border_routing_required"
    article18_transfer_prohibited = "article18_transfer_prohibited"

    # --- WQ-UNI-214: LGPD DPO contact surface category ---
    # dpo_public_contact_verified: action (governance observation — URL alive)
    # dpo_public_contact_verification_failed: governance observation (not trigger)
    # dpo_unreachable_violation: violation (Tier-1 LGPD compliance violation)
    dpo_public_contact_verified = "dpo_public_contact_verified"
    dpo_public_contact_verification_failed = "dpo_public_contact_verification_failed"
    dpo_unreachable_violation = "dpo_unreachable_violation"

    # --- WQ-UNI-216: Tenant Isolation category ---
    # cross_tenant_isolation_violation: violation (cross-tenant operation blocked)
    # tenant_context_established: action (new tenant context created)
    # tenant_context_expired: action (tenant context ended/revoked)
    cross_tenant_isolation_violation = "cross_tenant_isolation_violation"
    tenant_context_established = "tenant_context_established"
    tenant_context_expired = "tenant_context_expired"

    # --- WQ-UNI-224: Executive summary report lifecycle category ---
    # executive_summary_scheduled: action (governance emission — OBEXGATE schedules)
    # executive_summary_generated: action (governance emission — OBEXGATE formats)
    # executive_summary_delivered: action (delivery confirmation)
    # executive_summary_delivery_failed: action (delivery failure — all retries exhausted)
    # executive_summary_render_fallback: action (PDF failed, HTML substituted)
    executive_summary_scheduled = "executive_summary_scheduled"
    executive_summary_generated = "executive_summary_generated"
    executive_summary_delivered = "executive_summary_delivered"
    executive_summary_delivery_failed = "executive_summary_delivery_failed"
    executive_summary_render_fallback = "executive_summary_render_fallback"

    # --- WQ-UNI-198: time-source authority category ---
    # Classified under "action" per time_source_integrity_contract.md §5.
    clock_skew_detected = "clock_skew_detected"
    clock_rollback_rejected = "clock_rollback_rejected"
    time_source_authority_initialized = "time_source_authority_initialized"
    enforcement_decision_timed = "enforcement_decision_timed"

    # --- WQ-UNI-217: tier enforcement category ---
    # tier_token_issued: action (valid token presented at admission gate)
    # tier_access_denied: violation (tier insufficient for feature)
    # tier_feature_flag_missing: violation (required flag absent)
    # tier_governance_scope_exceeded: violation (scope limit exceeded)
    tier_token_issued = "tier_token_issued"
    tier_access_denied = "tier_access_denied"
    tier_feature_flag_missing = "tier_feature_flag_missing"
    tier_governance_scope_exceeded = "tier_governance_scope_exceeded"

    # --- WQ-UNI-186: Criticality re-evaluation escalation category ---
    criticality_review_triggered = "criticality_review_triggered"
    criticality_review_decided = "criticality_review_decided"
    tier_change_approved = "tier_change_approved"
    tier_change_rejected = "tier_change_rejected"

    # --- WQ-UNI-219: Usage Visibility API access category ---
    # Classified under "action" per WQ-UNI-219_architect_design.md §4.
    # (governance emission — API access logged for audit completeness).
    # usage_api_events_accessed: action (GET /usage/events endpoint accessed)
    # usage_api_summary_accessed: action (GET /usage/summary endpoint accessed)
    # usage_api_tier_accessed: action (GET /usage/tier endpoint accessed)
    # usage_api_trends_accessed: action (GET /usage/trends endpoint accessed)
    usage_api_events_accessed = "usage_api_events_accessed"
    usage_api_summary_accessed = "usage_api_summary_accessed"
    usage_api_tier_accessed = "usage_api_tier_accessed"
    usage_api_trends_accessed = "usage_api_trends_accessed"

    # --- WQ-UNI-175: EU AI Act Art. 9/10/11/14 violation category ---
    eu_ai_act_art9_violation = "eu_ai_act_art9_violation"
    eu_ai_act_art10_violation = "eu_ai_act_art10_violation"
    eu_ai_act_art11_violation = "eu_ai_act_art11_violation"
    eu_ai_act_art14_violation = "eu_ai_act_art14_violation"

    # --- WQ-UNI-215: LGPD Art-48 breach notification category ---
    # Classified under "action" per WQ-UNI-215_architect_design.md §6
    # (governance emission — OBEXGATE assembles evidence and proves audit trail).
    # Exception: breach_followup_overdue is "violation" per §5.2 (deadline exceeded).
    breach_incident_reported = "breach_incident_reported"
    breach_notification_obligations_declared = "breach_notification_obligations_declared"
    breach_anpd_package_assembled = "breach_anpd_package_assembled"
    breach_data_subject_notification_delivered = "breach_data_subject_notification_delivered"
    breach_followup_scheduled = "breach_followup_scheduled"
    breach_followup_completed = "breach_followup_completed"
    breach_followup_overdue = "breach_followup_overdue"
    breach_evidence_redacted = "breach_evidence_redacted"
    breach_anpd_filed = "breach_anpd_filed"
    breach_classification_review_requested = "breach_classification_review_requested"

    # --- WQ-UNI-225: UK Regulatory Layer category ---
    # Classified under "action" per WQ-UNI-225_architect_design.md §4.
    # Emits from: FCA AI/ML, PRA SS1/23, UK GDPR, UK AISI modules.
    uk_fca_ai_registration_recorded = "uk_fca_ai_registration_recorded"
    uk_fca_consumer_duty_assessed = "uk_fca_consumer_duty_assessed"
    uk_pra_model_inventory_updated = "uk_pra_model_inventory_updated"
    uk_pra_model_validation_recorded = "uk_pra_model_validation_recorded"
    uk_gdpr_divergence_documented = "uk_gdpr_divergence_documented"
    uk_ico_complaint_lodged = "uk_ico_complaint_lodged"
    uk_ico_complaint_response_received = "uk_ico_complaint_response_received"
    uk_aisi_alignment_recorded = "uk_aisi_alignment_recorded"
    uk_regulatory_surface_accessed = "uk_regulatory_surface_accessed"

    # --- WQ-UNI-351: Framework compliance event category ---
    # Additive to existing event types per architect design §10.1.
    # framework_control_mapped: action — framework control mapped to internal control vocabulary
    # framework_report_generated: action — framework compliance report generated
    # framework_art32_coverage_checked: action — Art 32 coverage verified across framework
    framework_control_mapped = "framework_control_mapped"
    framework_report_generated = "framework_report_generated"
    framework_art32_coverage_checked = "framework_art32_coverage_checked"

    # --- WQ-UNI-218: Usage metering category ---
    # Additive to existing event types per usage_metering_contract.md §7.
    # metering_admission: action — work item admitted to OBEXGATE governance
    # metering_enforcement: action — enforcement decision evaluated
    # metering_violation: action — control violation recorded
    # metering_verification: action — verification/validation step performed
    # metering_egress: action — governed output emitted beyond runtime boundary
    # metering_capture_failure: violation — metering capture failed (fail-closed)
    metering_admission = "metering_admission"
    metering_enforcement = "metering_enforcement"
    metering_violation = "metering_violation"
    metering_verification = "metering_verification"
    metering_egress = "metering_egress"
    metering_capture_failure = "metering_capture_failure"

    # --- WQ-UNI-220: Public API surface category ---
    # api_submission_received: action (HTTP submission received and accepted)
    # api_submission_accepted: action (enforcement decision recorded)
    # api_violations_queried: action (read operation; audit-only emission)
    # api_artifacts_exported: action (audit trail artifact generated)
    # api_audit_log_queried: action (read operation; audit-only emission)
    # api_auth_success: system_event (successful authentication)
    # api_auth_failure: system_event (failed authentication attempt)
    # api_rate_limit_exceeded: system_event (rate limit breached)
    api_submission_received = "api_submission_received"
    api_submission_accepted = "api_submission_accepted"
    api_violations_queried = "api_violations_queried"
    api_artifacts_exported = "api_artifacts_exported"
    api_audit_log_queried = "api_audit_log_queried"
    api_auth_success = "api_auth_success"
    api_auth_failure = "api_auth_failure"
    api_rate_limit_exceeded = "api_rate_limit_exceeded"

    # --- WQ-UNI-245: EU AI Act Art 16-29 conformity pack category ---
    # art1629_pack_section_bound: action (section reference bound to pack)
    # art1629_pack_generated: action (complete pack generated)
    # art1629_pack_export_requested: action (pack export requested)
    # art1629_pack_export_completed: action (pack export completed)
    # art1629_pack_incomplete_violation: violation (pack generation attempted incomplete)
    art1629_pack_section_bound = "art1629_pack_section_bound"
    art1629_pack_generated = "art1629_pack_generated"
    art1629_pack_export_requested = "art1629_pack_export_requested"
    art1629_pack_export_completed = "art1629_pack_export_completed"
    art1629_pack_incomplete_violation = "art1629_pack_incomplete_violation"

    # --- WQ-UNI-161: Dispatch Enforcement Bridge category ---
    # dispatch_admission_check: action (enforcement decision recorded at dispatch entry)
    # dispatch_blocked: violation (BLOCKED_HARD at dispatch — ticket held)
    # dispatch_exception_held: violation (BLOCKED_EXCEPTION at dispatch — human attestation required)
    dispatch_admission_check = "dispatch_admission_check"
    dispatch_blocked = "dispatch_blocked"
    dispatch_exception_held = "dispatch_exception_held"

    # --- WQ-UNI-3024: File upload audit category (shared EVF + workflow) ---
    # evf_upload.received: action (upload received and accepted)
    # evf_upload.parsed: action (parse attempted)
    # evf_upload.confirmed: action (practitioner confirmed; emitted by intake-commit, not upload subsystem)
    # evf_upload.discarded: action (practitioner discarded or parse failed)
    # evf_upload.purged: system_event (retention purge executed)
    # evf_upload.isolation_violation: violation (org scope mismatch — write-only, ops alert)
    evf_upload_received = "evf_upload.received"
    evf_upload_parsed = "evf_upload.parsed"
    evf_upload_confirmed = "evf_upload.confirmed"
    evf_upload_discarded = "evf_upload.discarded"
    evf_upload_purged = "evf_upload.purged"
    evf_upload_isolation_violation = "evf_upload.isolation_violation"

    # --- WQ-UNI-3010: Workflow file upload audit category ---
    # workflow_upload.received: action (upload received and accepted)
    # workflow_upload.parsed: action (parse attempted)
    # workflow_upload.confirmed: action (practitioner confirmed)
    # workflow_upload.discarded: action (practitioner discarded or parse failed)
    # workflow_upload.purged: system_event (retention purge executed)
    # workflow_upload.isolation_violation: violation (org scope mismatch)
    workflow_upload_received = "workflow_upload.received"
    workflow_upload_parsed = "workflow_upload.parsed"
    workflow_upload_confirmed = "workflow_upload.confirmed"
    workflow_upload_discarded = "workflow_upload.discarded"
    workflow_upload_purged = "workflow_upload.purged"
    workflow_upload_isolation_violation = "workflow_upload.isolation_violation"

    # --- WQ-UNI-3058: ownership resolution category ---
    ownership_resolved = "ownership_resolved"
    ownership_unresolvable = "ownership_unresolvable"

    # --- WQ-UNI-3059: authority registry category ---
    rule_injected = "rule_injected"
    authority_conflict_detected = "authority_conflict_detected"

    # --- WQ-UNI-3060: contestability category ---
    contestation_filed = "contestation_filed"
    contestation_upheld = "contestation_upheld"
    contestation_overturned = "contestation_overturned"

    # --- WQ-UNI-3041: UK SMCR SMF designation lifecycle category ---
    uk_smcr_smf_designated = "uk_smcr_smf_designated"
    uk_smcr_smf_amended = "uk_smcr_smf_amended"
    uk_smcr_smf_ceased = "uk_smcr_smf_ceased"

    # --- WQ-UNI-3012-C: Bandwidth admission / operational-reachability category ---
    # bandwidth_overflow_allow_monitor: action (governance emission — admission policy applied, action allowed with monitoring)
    # bandwidth_overflow_queue_backpressure: action (governance emission — action queued with backpressure)
    # bandwidth_overflow_reject_saturated: violation (governance emission — action rejected, governance throughput exceeded)
    # bandwidth_override: override (governance emission — human override of REJECT_SATURATED decision)
    bandwidth_overflow_allow_monitor = "bandwidth_overflow_allow_monitor"
    bandwidth_overflow_queue_backpressure = "bandwidth_overflow_queue_backpressure"
    bandwidth_overflow_reject_saturated = "bandwidth_overflow_reject_saturated"
    bandwidth_override = "bandwidth_override"

    # --- WQ-UNI-3012-D: Witness bounded-time-commit claim category ---
    # witness_latency_committed: action (governance emission — Witness committed
    #     within the bounded time T for the action's velocity class).
    # witness_latency_violation: violation (Arbiter verdict — Witness exceeded
    #     the bounded time T and admission policy was misapplied).
    witness_latency_committed = "witness_latency_committed"
    witness_latency_violation = "witness_latency_violation"

    # --- WQ-UNI-515: Enforcement binding snapshot category ---
    # enforcement_snapshot_captured: system_event (snapshot captured at bind time)
    # enforcement_snapshot_replayed: system_event (snapshot replayed for verification)
    enforcement_snapshot_captured = "enforcement_snapshot_captured"
    enforcement_snapshot_replayed = "enforcement_snapshot_replayed"

    # --- MOCK-JW-010: Deployment event category ---
    # deploy_started: system_event (deployment initiated, previous state snapshot)
    # deploy_health_check: system_event (post-deploy health signal evaluation)
    # deploy_promoted: system_event (deploy passed all health gates, now production)
    # deploy_rolled_back: system_event (deploy reverted to previous version)
    deploy_started = "deploy_started"
    deploy_health_check = "deploy_health_check"
    deploy_promoted = "deploy_promoted"
    deploy_rolled_back = "deploy_rolled_back"

    @classmethod
    def category(cls, event_type: str) -> str:
        """
        Return the WQ-371 category name for a given event_type string.

        Returns one of: "decision", "action", "override", "system_event".
        Returns "unknown" for unrecognised values (legacy compatibility).
        """
        _decision = {cls.governance_decision.value, cls.enforcement_decision.value}
        _action = {
            cls.rule_applied.value,
            cls.policy_enforced.value,
            cls.workflow_step.value,
            cls.rtk_cross_framework_violation.value,
            # WQ-UNI-197 escalation emission events are "action" category
            # per role_to_human_escalation_contract.md §9.
            cls.escalation_trigger_sent.value,
            cls.escalation_trigger_unresolvable.value,
            cls.escalation_trigger_acknowledged.value,
            # WQ-UNI-201 alert-delivery transport events are "action" category
            # per alert_delivery_transport_contract.md §5.
            cls.alert_dispatched.value,
            cls.alert_confirmed.value,
            cls.alert_delivery_failed.value,
            cls.alert_delivery_unconfirmed.value,
            cls.alert_transport_disabled.value,
            cls.alert_transport_enabled.value,
            # WQ-UNI-208 Art-14 human oversight events are "action" category
            cls.art14_interpret.value,
            cls.art14_halt.value,
            cls.art14_resume.value,
            cls.art14_handover.value,
            # WQ-UNI-223 report lifecycle events are "action" category
            # per WQ-UNI-223_structural_design.md §4.3.
            cls.report_immediately_triggered.value,
            cls.report_delivery_confirmed.value,
            cls.report_delivery_failed.value,
            cls.report_delivery_unconfirmed.value,
            # WQ-UNI-212 LGPD Art-18 data subject rights events are "action" category
            # per lgpd_article_18_rights_workflow_contract.md §2.3.
            cls.article18_intake_received.value,
            cls.article18_timeline_extension_declared.value,
            cls.article18_response_delivered.value,
            cls.article18_evidence_redacted.value,
            cls.article18_cross_border_routing_required.value,
            cls.article18_transfer_prohibited.value,
            # WQ-UNI-214 LGPD DPO contact surface events:
            # dpo_public_contact_verified: governance observation (URL alive)
            # dpo_public_contact_verification_failed: governance observation (not enforcement trigger)
            cls.dpo_public_contact_verified.value,
            cls.dpo_public_contact_verification_failed.value,
            # WQ-UNI-216 tenant context events are "action" category
            cls.tenant_context_established.value,
            cls.tenant_context_expired.value,
            # WQ-UNI-224 executive summary events are "action" category
            cls.executive_summary_scheduled.value,
            cls.executive_summary_generated.value,
            cls.executive_summary_delivered.value,
            cls.executive_summary_delivery_failed.value,
            cls.executive_summary_render_fallback.value,
            # WQ-UNI-198 time-source authority events are "action" category
            cls.clock_skew_detected.value,
            cls.clock_rollback_rejected.value,
            cls.time_source_authority_initialized.value,
            cls.enforcement_decision_timed.value,
            # WQ-UNI-217 tier enforcement events are "action" category
            cls.tier_token_issued.value,
            # WQ-UNI-215 LGPD Art-48 breach notification events are "action" category
            # per WQ-UNI-215_architect_design.md §6.
            # Exception: breach_followup_overdue is "violation" (see below).
            cls.breach_incident_reported.value,
            cls.breach_notification_obligations_declared.value,
            cls.breach_anpd_package_assembled.value,
            cls.breach_data_subject_notification_delivered.value,
            cls.breach_followup_scheduled.value,
            cls.breach_followup_completed.value,
            cls.breach_evidence_redacted.value,
            cls.breach_anpd_filed.value,
            cls.breach_classification_review_requested.value,
            # WQ-UNI-225 UK regulatory layer events are "action" category
            cls.uk_fca_ai_registration_recorded.value,
            cls.uk_fca_consumer_duty_assessed.value,
            cls.uk_pra_model_inventory_updated.value,
            cls.uk_pra_model_validation_recorded.value,
            cls.uk_gdpr_divergence_documented.value,
            cls.uk_ico_complaint_lodged.value,
            cls.uk_ico_complaint_response_received.value,
            cls.uk_aisi_alignment_recorded.value,
            cls.uk_regulatory_surface_accessed.value,
            # WQ-UNI-218 metering events are "action" category per usage_metering_contract.md §7
            cls.metering_admission.value,
            cls.metering_enforcement.value,
            cls.metering_violation.value,
            cls.metering_verification.value,
            cls.metering_egress.value,
            # WQ-UNI-220 Public API events: api_submission_received, api_submission_accepted,
            # api_violations_queried, api_artifacts_exported, api_audit_log_queried are "action"
            cls.api_submission_received.value,
            cls.api_submission_accepted.value,
            cls.api_violations_queried.value,
            cls.api_artifacts_exported.value,
            cls.api_audit_log_queried.value,
            # WQ-UNI-186 criticality re-evaluation events are "action" category
            cls.criticality_review_triggered.value,
            cls.criticality_review_decided.value,
            cls.tier_change_approved.value,
            cls.tier_change_rejected.value,
            # WQ-UNI-245 Art 16-29 conformity pack events are "action" category
            cls.art1629_pack_section_bound.value,
            cls.art1629_pack_generated.value,
            cls.art1629_pack_export_requested.value,
            cls.art1629_pack_export_completed.value,
            # WQ-UNI-161 dispatch enforcement events are "action" category
            cls.dispatch_admission_check.value,
            # WQ-UNI-3024 upload audit events: received/parsed/confirmed/discarded are "action"
            cls.evf_upload_received.value,
            cls.evf_upload_parsed.value,
            cls.evf_upload_confirmed.value,
            cls.evf_upload_discarded.value,
            # WQ-UNI-3010 workflow upload audit events: received/parsed/confirmed/discarded are "action"
            cls.workflow_upload_received.value,
            cls.workflow_upload_parsed.value,
            cls.workflow_upload_confirmed.value,
            cls.workflow_upload_discarded.value,
            # WQ-UNI-3058 ownership resolution events are "action" category
            cls.ownership_resolved.value,
            cls.ownership_unresolvable.value,
            # WQ-UNI-3059 authority registry events are "action" category
            cls.rule_injected.value,
            # WQ-UNI-3060 contestability events are "action" category
            cls.contestation_filed.value,
            cls.contestation_upheld.value,
            cls.contestation_overturned.value,
            # WQ-UNI-3041 UK SMCR SMF designation lifecycle events are "action" category
            cls.uk_smcr_smf_designated.value,
            cls.uk_smcr_smf_amended.value,
            cls.uk_smcr_smf_ceased.value,
            # WQ-UNI-3012-C bandwidth admission events: ALLOW_WITH_MONITOR and QUEUE_WITH_BACKPRESSURE are "action"
            cls.bandwidth_overflow_allow_monitor.value,
            cls.bandwidth_overflow_queue_backpressure.value,
            # WQ-UNI-3012-D witness_latency_committed is "action" category
            # (governance emission — Witness committed within time bound)
            cls.witness_latency_committed.value,
        }
        _override = {
            cls.human_override.value,
            cls.override_applied.value,
            # WQ-UNI-208 Art-14 override events
            cls.art14_override.value,
            # WQ-UNI-3012-C bandwidth_override is "override" category
            cls.bandwidth_override.value,
        }
        _system = {
            cls.state_snapshot.value, cls.system_log.value, cls.audit_export.value, cls.retention_deletion.value,
            # WQ-UNI-220 Public API system events: api_auth_success, api_auth_failure,
            # api_rate_limit_exceeded are "system_event"
            cls.api_auth_success.value, cls.api_auth_failure.value, cls.api_rate_limit_exceeded.value,
            # WQ-UNI-3024 evf_upload.purged is a system_event (retention purge)
            cls.evf_upload_purged.value,
            # WQ-UNI-3010 workflow_upload.purged is a system_event (retention purge)
            cls.workflow_upload_purged.value,
            # MOCK-JW-010 deployment events are "system_event" category
            cls.deploy_started.value,
            cls.deploy_health_check.value,
            cls.deploy_promoted.value,
            cls.deploy_rolled_back.value,
        }
        _violation = {
            cls.ucl_control_violation.value,
            cls.sod_violation.value,
            cls.determinism_violation.value,
            # WQ-UNI-208 Art-14 oversight violation
            cls.art14_oversight_violation.value,
            # WQ-UNI-214 dpo_unreachable_violation: Tier-1 LGPD compliance violation
            # per WQ-UNI-214_lgpd_dpo_contact.md §3.6
            cls.dpo_unreachable_violation.value,
            # WQ-UNI-216 cross_tenant_isolation_violation: cross-tenant operation blocked
            cls.cross_tenant_isolation_violation.value,
            # WQ-UNI-217 tier enforcement violations
            cls.tier_access_denied.value,
            cls.tier_feature_flag_missing.value,
            cls.tier_governance_scope_exceeded.value,
            # WQ-UNI-218 metering_capture_failure is "violation" category
            cls.metering_capture_failure.value,
            # WQ-UNI-175 EU AI Act Art. 9/10/11/14 violations
            cls.eu_ai_act_art9_violation.value,
            cls.eu_ai_act_art10_violation.value,
            cls.eu_ai_act_art11_violation.value,
            cls.eu_ai_act_art14_violation.value,
            # WQ-UNI-245 Art 16-29 conformity pack incomplete violation
            cls.art1629_pack_incomplete_violation.value,
            # WQ-UNI-215 breach_followup_overdue: violation per WQ-UNI-215 §5.2
            # (follow-up deadline exceeded by 24h)
            cls.breach_followup_overdue.value,
            # WQ-UNI-161 dispatch enforcement violations
            cls.dispatch_blocked.value,
            # WQ-UNI-3024 evf_upload.isolation_violation is a violation (org scope mismatch)
            cls.evf_upload_isolation_violation.value,
            # WQ-UNI-3010 workflow_upload.isolation_violation is a violation (org scope mismatch)
            cls.workflow_upload_isolation_violation.value,
            cls.dispatch_exception_held.value,
            # WQ-UNI-3059 authority conflict is a "violation" category
            cls.authority_conflict_detected.value,
            # WQ-UNI-3012-C bandwidth_overflow_reject_saturated is "violation" category
            cls.bandwidth_overflow_reject_saturated.value,
            # WQ-UNI-3012-D witness_latency_violation is "violation" category
            # (Arbiter verdict — Witness exceeded time bound and policy misapplied)
            cls.witness_latency_violation.value,
        }
        _check = {cls.determinism_check_passed.value, cls.condition_evaluation.value}
        _attribution = {cls.actor_attribution.value}
        _boundary = {cls.boundary_check.value}
        _incident = {cls.governance_incident.value}
        if event_type in _decision:
            return "decision"
        if event_type in _action:
            return "action"
        if event_type in _override:
            return "override"
        if event_type in _system:
            return "system_event"
        if event_type in _violation:
            return "violation"
        if event_type in _check:
            return "check"
        if event_type in _attribution:
            return "attribution"
        if event_type in _boundary:
            return "boundary"
        if event_type in _incident:
            return "incident"
        return "unknown"


# ---------------------------------------------------------------------------
# Canonical event record schema (WQ-236 handoff packet §5)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EventRecord:
    """Canonical event record — immutable once written."""

    event_id: str  # uuid4, set at write time
    trace_id: str  # from causal_trace_schema
    turn_number: int  # from causal_trace_schema
    sequence: int  # from causal_trace_schema
    event_type: str  # from causal_trace_schema.EVENT_TYPES
    payload: dict  # event-specific data
    timestamp: str  # ISO8601 UTC, set at write time

    # WQ-UNI-191: Cryptographic integrity fields
    prev_hash: str = ""        # SHA-256 hex of previous entry ("" for genesis)
    entry_hash: str = ""       # SHA-256 hex of this entry
    entry_signature: str = ""  # Ed25519 signature hex (128 chars)
    public_key: str = ""      # 64-hex-char Ed25519 public key

    # WQ-UNI-204: Data-residency and sovereignty binding.
    # Per-record region/jurisdiction — required for writer-boundary and
    # egress-boundary enforcement. Unset (None) fails closed: no event
    # may be written without an explicit region/jurisdiction declaration.
    region: Optional[str] = None       # e.g. "EU", "US-CA", "SG"
    jurisdiction: Optional[str] = None  # e.g. "EU", "US-CA", "UK"

    # GAP-207-1 (WQ-UNI-238a): AI system identification for Art. 12 traceability.
    # Every event must carry the ai_system_id of the AI system that produced it.
    # Empty string is a construction failure — EU AI Act Art. 12 requires
    # the identification of the AI system to be machine-verifiable and present
    # as a top-level schema field, not buried in payload parsing.
    ai_system_id: str = ""

    # WQ-UNI-295.1: Stratum tag for dispatch / runtime / witness audit-surface
    # partitioning. Optional and defaults to None for backward compatibility —
    # existing JSONL records written before this field was added load without
    # error (absence maps to None). New emitters SHOULD set stratum explicitly.
    stratum: Optional[str] = None

    # GAP-207-3 (WQ-UNI-262): Session identity for Art. 12 period-of-use traceability.
    # Optional and defaults to None for backward compatibility — existing JSONL records
    # written before this field was added load without error.
    # When set, value must be a non-empty string (UUID4 strongly recommended).
    # Callers that require session context MUST raise MissingSessionContext before
    # constructing EventRecord rather than passing an empty string.
    session_id: Optional[str] = None

    # GAP-207-3 (WQ-UNI-262): Session window timestamps for Art. 12 period-of-use.
    # Dict with two ISO8601 UTC keys: "start" and optionally "end".
    # Example: {"start": "2026-04-22T10:00:00+00:00", "end": "2026-04-22T10:45:00+00:00"}
    # "end" is absent while the session is open; present when the session is closed.
    # None means no session window context was captured (pre-field records, or non-session events).
    session_window: Optional[dict] = None

    def __post_init__(self) -> None:
        if not self.ai_system_id:
            raise ValueError(
                "ai_system_id is required on every EventRecord for EU AI Act "
                "Article 12 traceability (WQ-UNI-238a / GAP-207-1)"
            )


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class ImmutableLogError(Exception):
    """Raised when an immutability constraint is violated."""


class MissingSessionContext(Exception):
    """
    Raised by callers when a session_id is required for an EventRecord
    but no active session context is available.

    This exception is NOT raised inside EventRecord.__post_init__.
    It is the caller's responsibility to raise it before constructing
    an EventRecord in any context where session tracking is mandatory.

    Example usage:
        if session_id is None:
            raise MissingSessionContext(
                "session_id is required for Art. 12 period-of-use logging "
                "(WQ-UNI-262 / GAP-207-3)"
            )
    """


# ---------------------------------------------------------------------------
# WQ-316: Audit completeness result
# ---------------------------------------------------------------------------


@dataclass
class AuditCompletenessReport:
    """
    Provable audit completeness verdict.

    passed         — True only when all three sub-checks pass.
    wal_residue    — List of WAL entry IDs still present (unflushed = possible loss).
    fallback_spill — List of event_ids routed to the fallback log (primary failures).
    sequence_gaps  — Dict mapping trace_id → list of (expected_seq, found_seq) tuples.
    """

    passed: bool
    wal_residue: List[str]
    fallback_spill: List[str]
    sequence_gaps: Dict[str, List[tuple]]


# ---------------------------------------------------------------------------
# ImmutableEventLog — append-only file-based storage
# ---------------------------------------------------------------------------


class ImmutableEventLog:
    """
    Append-only event log with no-update/no-delete constraint enforcement.

    Events are written one JSON record per line to a log file.
    No update or delete operations are exposed.
    Thread-safe for single-writer multi-reader scenarios.
    """

    # Binding mode constants
    MODE_CO_CREATED = "co-created"
    MODE_TRACE_FIRST = "trace-first"
    MODE_DECISION_FIRST = "decision-first"

    def __init__(
        self,
        log_path: str | Path,
        *,
        fallback_path: Optional[str | Path] = None,
        wal_path: Optional[str | Path] = None,
        enable_crypto: bool = True,
    ) -> None:
        self._log_path = Path(log_path)
        # WQ-316: fallback log — independent file; activated when primary write fails.
        self._fallback_path: Optional[Path] = Path(fallback_path) if fallback_path else None
        # WQ-316: WAL directory — each pending write gets a <event_id>.wal sidecar.
        #   If wal_path is not supplied, default to a "wal" sub-directory next to the log.
        self._wal_dir: Path = Path(wal_path) if wal_path else self._log_path.parent / "wal"
        self._lock = threading.Lock()
        # Read cache (perf): parsed+sorted records keyed by the log file's
        # (st_mtime_ns, st_size) signature. Append-only growth always changes the
        # size, so any write invalidates the cache on the next read. A shallow
        # copy is returned so the "fresh list each call" contract holds (records
        # are frozen dataclasses, so sharing them is safe).
        self._read_cache: Optional[list[EventRecord]] = None
        self._read_cache_sig: Optional[tuple[int, int]] = None
        # Track seen event_ids to reject duplicates (duplicate append raises error)
        self._known_ids: set[str] = set()
        # Per-turn sequence counter for governance decisions (auto-increment)
        self._gov_dec_seq_per_turn: dict[int, int] = {}
        # WQ-UNI-191: Cryptographic signer (lazy init to avoid import issues on empty DB)
        self._enable_crypto = enable_crypto
        self._signer: Optional["CryptoSigner"] = None
        # WQ-UNI-240: get_breach_handler is imported at module scope (see top of file).
        self._breach_handler: "IntegrityBreachHandler" = get_breach_handler()
        self._load_known_ids()

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    # --- WQ-UNI-191: Hash chain helpers ---

    def _get_last_entry(self) -> Optional[EventRecord]:
        """Return the last entry in the log, or None if empty."""
        records = self._read_all_ordered()
        return records[-1] if records else None

    def _get_signer(self) -> "CryptoSigner":
        """Lazily initialize and return the CryptoSigner."""
        if self._signer is None:
            from src.protocols.runtime.state.crypto_signer import CryptoSigner

            self._signer = CryptoSigner()
        return self._signer

    def _check_not_breached(self) -> None:
        """Raise EventLogIntegrityError if the log is in breach state."""
        if self._breach_handler.is_breached():
            from src.protocols.runtime.state.integrity_breach_handler import EventLogIntegrityError

            record = self._breach_handler.get_breach_record()
            raise EventLogIntegrityError(
                message="Event log is in fail-closed breach state; writes are rejected",
                failed_sequences=record.failed_sequences if record else [],
                failure_details=record.failure_details if record else {},
                breach_type=record.breach_type if record else "unknown",
            )

    # --- WQ-316: known_ids loader ---

    def _load_known_ids(self) -> None:
        """Scan existing log to populate known event_ids (idempotent on read)."""
        if not self._log_path.exists():
            return
        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                self._known_ids.add(record["event_id"])

    def _regenerate_crypto_fields(self, record: EventRecord) -> tuple[bool, EventRecord]:
        """
        Regenerate cryptographic fields (entry_hash, entry_signature, public_key) for an EventRecord.
        
        This is needed when co_create_governance_decision passes existing EventRecord instances
        that were not created by append_event (which regenerates crypto fields).
        
        Governance decision events (sequence=0) are intentionally excluded from crypto fields.
        
        Args:
            record: EventRecord to regenerate fields for.
            
        Returns:
            Tuple of (should_regenerate, regenerated_record):
                - True and record if crypto fields should be regenerated
                - False and record if regeneration is skipped (e.g., governance decision)
        """
        # Skip crypto fields for governance decision events (sequence=0)
        if record.sequence == 0:
            return (False, record)
        
        if self._enable_crypto:
            signer = self._get_signer()
            public_key_hex = signer.public_key_hex
            canonical = canonical_form_for_hash(
                event_id=record.event_id,
                trace_id=record.trace_id,
                turn_number=record.turn_number,
                sequence=record.sequence,
                event_type=record.event_type,
                payload=dict(record.payload),
                timestamp=record.timestamp,
                prev_hash=record.prev_hash,
                region=record.region or "",
                jurisdiction=record.jurisdiction or "",
                ai_system_id=record.ai_system_id or "",
            )
            entry_hash = sha256_hex(canonical)
            entry_signature = signer.sign(canonical)
            return (True, EventRecord(
                event_id=record.event_id,
                trace_id=record.trace_id,
                turn_number=record.turn_number,
                sequence=record.sequence,
                event_type=record.event_type,
                payload=dict(record.payload),
                timestamp=record.timestamp,
                prev_hash=record.prev_hash,
                entry_hash=entry_hash,
                entry_signature=entry_signature,
                public_key=public_key_hex,
                region=record.region or "",
                jurisdiction=record.jurisdiction or "",
                ai_system_id=record.ai_system_id or "",
            ))
        # No crypto enabled - return as-is
        return (False, record)

    def _write_line(self, record: EventRecord) -> None:
        """
        Append a single JSON line to the log file.

        WQ-316 protocol:
          1. Write event to a per-event WAL file (flushed + fsynced) BEFORE
             touching the primary log.  This makes the pending write visible
             to crash-recovery tools.
          2. Append to the primary log (flushed + fsynced).
          3. Remove the WAL file (atomic on POSIX; best-effort on Windows).
          If step 2 fails, fall back to the fallback log so the event is not
          silently dropped; the WAL file is left in place as evidence.
        """
        line = json.dumps(asdict(record), ensure_ascii=False) + "\n"

        # Step 1 — WAL pre-write
        self._wal_dir.mkdir(parents=True, exist_ok=True)
        wal_file = self._wal_dir / f"{record.event_id}.wal"
        wal_file.write_text(line, encoding="utf-8")
        # Flush WAL entry to durable storage before touching the primary log.
        with open(wal_file, "a", encoding="utf-8") as wf:
            wf.flush()
            os.fsync(wf.fileno())

        # Step 2 — Primary write
        try:
            with open(self._log_path, "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
        except OSError as primary_exc:
            # Step 2 failed — route to fallback so the event is not lost.
            if self._fallback_path is not None:
                try:
                    self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(self._fallback_path, "a", encoding="utf-8") as fb:
                        fb.write(line)
                        fb.flush()
                        os.fsync(fb.fileno())
                except OSError as fallback_exc:
                    # Both paths failed — WAL file remains as evidence.
                    raise ImmutableLogError(
                        f"Primary write failed ({primary_exc}) and fallback write also "
                        f"failed ({fallback_exc}) for event_id {record.event_id!r}. "
                        f"WAL entry preserved at {wal_file}"
                    ) from fallback_exc
                # Fallback succeeded — do NOT remove WAL (signals spill to audit).
                return
            # No fallback configured — raise with WAL evidence path.
            raise ImmutableLogError(
                f"Primary write failed for event_id {record.event_id!r}; "
                f"no fallback configured. WAL entry preserved at {wal_file}"
            ) from primary_exc

        # Step 3 — Remove WAL file (primary succeeded; entry is committed).
        try:
            wal_file.unlink()
        except OSError:
            pass  # Non-fatal: stale WAL files are detected by audit_completeness().

    def _read_all_ordered(self) -> list[EventRecord]:
        """
        Read all records in timestamp order.
        Returns a new list each call (deterministic read).
        """
        if not self._log_path.exists():
            return []
        st = self._log_path.stat()
        sig = (st.st_mtime_ns, st.st_size)
        if self._read_cache is not None and self._read_cache_sig == sig:
            # Cache hit: return a fresh list (frozen records are safe to share).
            return list(self._read_cache)
        records: list[EventRecord] = []
        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                records.append(EventRecord(**json.loads(line)))
        records.sort(key=lambda r: r.timestamp)
        self._read_cache = records
        self._read_cache_sig = sig
        return list(records)

    # -----------------------------------------------------------------------
    # Public API — append (no update, no delete)
    # -----------------------------------------------------------------------

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "",
        jurisdiction: str = "",
        ai_system_id: str,
        event_id: str | None = None,
        stratum: Optional[str] = None,
    ) -> str:
        """
        Append a single event and return its event_id.

        Raises ImmutableLogError if the event_id already exists in the log.
        Raises ImmutableLogError if region or jurisdiction is absent or empty
            (WQ-UNI-204: unbound records fail closed — no global/unspecified bucket).
        Raises ValueError if ai_system_id is absent or empty
            (WQ-UNI-238a / GAP-207-1: EU AI Act Art. 12 traceability requires
            every event to carry the AI system that produced it).
        Raises EventLogIntegrityError if the log is in breach state (WQ-UNI-191).
        Timestamp is captured at write time.

        WQ-UNI-191: Each entry carries prev_hash (linking to previous entry),
        entry_hash (SHA-256 of entry), entry_signature (Ed25519), and public_key.

        WQ-UNI-204: region and jurisdiction are required per-record binding fields.
        Keyword-only arguments with empty-string defaults preserve backward
        compatibility with existing call sites that omit them; those callers
        will receive a clear ImmutableLogError indicating the new requirement.

        WQ-UNI-238a / GAP-207-1: ai_system_id is a required keyword-only argument.
        Every event must carry the ai_system_id of the AI system that produced it.
        Call sites that do not provide ai_system_id will receive a clear TypeError.
        """
        # WQ-UNI-238a: fail-closed — AI system identification is required
        if not ai_system_id:
            raise ValueError(
                "ai_system_id is required for EU AI Act Art. 12 traceability "
                "(WQ-UNI-238a / GAP-207-1)"
            )
        # WQ-UNI-204: fail-closed — unbound records are rejected
        if not region or not jurisdiction:
            raise ImmutableLogError(
                f"WQ-UNI-204 jurisdiction boundary violation: "
                f"region={region!r} and jurisdiction={jurisdiction!r} are required. "
                f"No global or unspecified jurisdiction bucket is permitted."
            )
        with self._lock:
            # WQ-UNI-191: Check breach state before accepting writes
            if self._enable_crypto:
                self._check_not_breached()

            if event_id is None:
                event_id = str(uuid.uuid4())
                while event_id in self._known_ids:
                    event_id = str(uuid.uuid4())
            elif event_id in self._known_ids:
                raise ImmutableLogError(
                    f"event_id {event_id!r} already exists in the log"
                )

            timestamp = datetime.now(timezone.utc).isoformat()

            # WQ-UNI-191: Build cryptographic fields
            if self._enable_crypto:
                last_entry = self._get_last_entry()
                prev_hash = last_entry.entry_hash if last_entry else ""

                signer = self._get_signer()
                public_key_hex = signer.public_key_hex

                # Compute canonical form for hashing (excludes entry_hash, entry_signature)
                from src.protocols.runtime.state.chain_verifier import canonical_form_for_hash

                canonical = canonical_form_for_hash(
                    event_id=event_id,
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    event_type=event_type,
                    payload=dict(payload),
                    timestamp=timestamp,
                    prev_hash=prev_hash,
                    region=region,
                    jurisdiction=jurisdiction,
                    ai_system_id=ai_system_id,
                )

                from src.protocols.runtime.state.crypto_signer import sha256_hex

                entry_hash = sha256_hex(canonical)
                entry_signature = signer.sign(canonical)

                record = EventRecord(
                    event_id=event_id,
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    event_type=event_type,
                    payload=dict(payload),
                    timestamp=timestamp,
                    prev_hash=prev_hash,
                    entry_hash=entry_hash,
                    entry_signature=entry_signature,
                    public_key=public_key_hex,
                    region=region,
                    jurisdiction=jurisdiction,
                    ai_system_id=ai_system_id,
                )
            else:
                # Legacy path: no cryptographic fields
                record = EventRecord(
                    event_id=event_id,
                    trace_id=trace_id,
                    turn_number=turn_number,
                    sequence=sequence,
                    event_type=event_type,
                    payload=dict(payload),
                    timestamp=timestamp,
                    region=region,
                    jurisdiction=jurisdiction,
                    ai_system_id=ai_system_id,
                )

            self._write_line(record)
            self._known_ids.add(event_id)
            return event_id

    # -----------------------------------------------------------------------
    # Public API — query (read-only)
    # -----------------------------------------------------------------------

    def get_events(
        self,
        trace_id: str | None = None,
        org_id: str | None = None,
        workflow_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[EventRecord]:
        """
        Retrieve events ordered by timestamp.

        Filters (all optional, combinable):
            trace_id     — return all events for this trace_id
            org_id       — return events whose payload contains org_id
            workflow_id  — return events whose payload contains workflow_id
            start_date   — ISO8601 UTC, inclusive lower bound on timestamp
            end_date     — ISO8601 UTC, inclusive upper bound on timestamp

        When trace_id is provided, events are further sorted by [sequence, timestamp].
        When filtering by org/workflow, events are sorted by timestamp only.
        Returns a fresh list on every call (deterministic retrieval).
        """
        records = self._read_all_ordered()

        if trace_id is not None:
            records = [r for r in records if r.trace_id == trace_id]
            records.sort(key=lambda r: (r.sequence, r.timestamp))
        else:
            if org_id is not None:
                records = [
                    r for r in records if r.payload.get("org_id") == org_id
                ]
            if workflow_id is not None:
                records = [
                    r for r in records if r.payload.get("workflow_id") == workflow_id
                ]

        if start_date is not None:
            records = [r for r in records if r.timestamp >= start_date]
        if end_date is not None:
            records = [r for r in records if r.timestamp <= end_date]

        return records

    def stream_events(
        self,
        trace_id: str | None = None,
        org_id: str | None = None,
        workflow_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> Iterator[EventRecord]:
        """
        Streaming equivalent of get_events() for memory-efficient iteration.

        Returns a generator that yields EventRecord objects one at a time,
        reading the JSONL log line-by-line without loading the full log
        into memory. Filters are applied in the same order as get_events().

        Note: Because records are filtered during iteration (not collected
        first), the ordering guarantees match those of get_events() only
        when no org_id / workflow_id filter is applied (timestamp order).
        When org_id / workflow_id filters are active, records are returned
        in timestamp order as each line is read.
        """
        if not self._log_path.exists():
            return

        with open(self._log_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                record = EventRecord(**json.loads(line))

                # Apply trace_id filter first (most selective)
                if trace_id is not None and record.trace_id != trace_id:
                    continue
                if org_id is not None and record.payload.get("org_id") != org_id:
                    continue
                if workflow_id is not None and record.payload.get("workflow_id") != workflow_id:
                    continue
                if start_date is not None and record.timestamp < start_date:
                    continue
                if end_date is not None and record.timestamp > end_date:
                    continue

                yield record

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _get_active_turn_number(self, trace_id: str) -> int:
        """
        Return the current active turn number for the given trace_id.

        Derived from the most recent event in the log for this trace_id.
        Raises ImmutableLogError if no events exist for the trace_id.
        """
        records = self._read_all_ordered()
        trace_records = [r for r in records if r.trace_id == trace_id]
        if not trace_records:
            raise ImmutableLogError(
                f"No events found for trace_id {trace_id!r}; cannot determine active turn"
            )
        # Most recent by timestamp
        most_recent = max(trace_records, key=lambda r: r.timestamp)
        return most_recent.turn_number

    def _next_gov_dec_sequence(self, turn_number: int) -> int:
        """Return the next auto-incremented sequence number for governance decisions on this turn."""
        current = self._gov_dec_seq_per_turn.get(turn_number, 0)
        next_seq = current + 1
        self._gov_dec_seq_per_turn[turn_number] = next_seq
        return next_seq

    # -----------------------------------------------------------------------
    # Governance Decision co-creation API
    # -----------------------------------------------------------------------

    def co_create_governance_decision(
        self,
        trace_events: list[EventRecord],
        decision_record: dict,
        mode: str = MODE_CO_CREATED,
    ) -> str:
        """
        Atomically co-create trace events and a governance decision record.

        In co-created mode (default): writes trace events and the governance
        decision in a single atomic batch -- all succeed or all fail.

        In trace-first mode: writes trace events first, then the governance
        decision. If the decision write fails, the trace already exists;
        this is a detectable incomplete state.

        In decision-first mode: writes the governance decision first (with
        a stub trace_id), then writes trace events, then backfills the
        decision's trace_id via a correction event.

        Args:
            trace_events: List of EventRecord to co-create with this decision.
            decision_record: Dict containing required governance decision fields:
                - trace_id: str
                - turn_number: int
                - governance_action: str
                - binding_invariant: str
                - authoritative_artifact: str
                - created_at: str (ISO8601 UTC)
            mode: Binding mode -- co-created (default), trace-first, decision-first.

        Returns:
            The decision_id of the governance decision event (format: gdec_{turn_number}_{sequence}).

        Raises ImmutableLogError:
            - On turn_number mismatch with active turn.
            - On any partial failure in co-created mode (atomicity violated).
            - On invalid mode.
        """
        valid_modes = (self.MODE_CO_CREATED, self.MODE_TRACE_FIRST, self.MODE_DECISION_FIRST)
        if mode not in valid_modes:
            raise ImmutableLogError(
                f"Unknown binding mode {mode!r}; must be one of {valid_modes}"
            )

        trace_id = decision_record["trace_id"]
        turn_number = decision_record["turn_number"]
        governance_action = decision_record["governance_action"]
        binding_invariant = decision_record["binding_invariant"]
        authoritative_artifact = decision_record["authoritative_artifact"]
        created_at = decision_record["created_at"]

        # Validate turn_number matches active turn for co-created and trace-first modes.
        # The active turn is either:
        #   (a) the most recent turn_number already in the log for this trace_id, OR
        #   (b) if trace_events are provided, the turn_number of the first trace event
        #       (which will become the active turn once written).
        if mode in (self.MODE_CO_CREATED, self.MODE_TRACE_FIRST):
            try:
                active_turn = self._get_active_turn_number(trace_id)
            except ImmutableLogError:
                # No existing events for this trace_id; use turn_number from trace_events
                if trace_events:
                    active_turn = trace_events[0].turn_number
                else:
                    raise
            if turn_number != active_turn:
                raise ImmutableLogError(
                    f"Governance decision turn_number {turn_number} does not match active turn {active_turn}"
                )

        # Auto-generate decision_id: gdec_{turn_number}_{sequence}
        sequence = self._next_gov_dec_sequence(turn_number)
        decision_id = f"gdec_{turn_number}_{sequence}"

        # Build the governance decision event payload (per Section 2.2 of the contract)
        gov_dec_payload = {
            "decision_id": decision_id,
            "trace_id": trace_id,
            "turn_number": turn_number,
            "governance_action": governance_action,
            "binding_invariant": binding_invariant,
            "authoritative_artifact": authoritative_artifact,
            "created_at": created_at,
        }

        # WQ-238B: Transfer any additional fields from decision_record (e.g. override
        # metadata: override_id, applied, approved_by, reason) into the stored payload.
        # These fields are built by override_service.py but were being dropped at the
        # event-log boundary. Core governance fields are enumerated above; anything
        # else is preserved for audit completeness.
        _core_fields = {
            "decision_id", "trace_id", "turn_number",
            "governance_action", "binding_invariant",
            "authoritative_artifact", "created_at",
        }
        for _key, _val in decision_record.items():
            if _key not in _core_fields:
                gov_dec_payload[_key] = _val

        # Prepare the governance decision event record
        gov_dec_event = EventRecord(
            event_id=str(uuid.uuid4()),
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=0,  # governance decision events are not trace events; sequence=0 placeholder
            event_type="governance_decision",
            payload=gov_dec_payload,
            timestamp=datetime.now(timezone.utc).isoformat(),
            ai_system_id="obexgate",
        )

        if mode == self.MODE_CO_CREATED:
            # Atomic batch: pre-validate ALL event_ids, then write all events.
            # If any validation fails, no events are written (true atomicity).
            # If any write fails mid-batch, ImmutableLogError is raised but
            # partial state may exist; this is unavoidable with append-only files
            # and is caught by the repair protocol.
            with self._lock:
                # WQ191: Get chain-tip hash for genesis linkage (or "" for empty log)
                last_entry = self._get_last_entry()
                last_hash = last_entry.entry_hash if last_entry else ""

                # Pre-validate all event_ids for duplicates BEFORE any writes
                all_ids = [ev.event_id for ev in trace_events] + [gov_dec_event.event_id]
                for eid in all_ids:
                    if eid in self._known_ids:
                        raise ImmutableLogError(
                            f"event_id {eid!r} already exists in the log"
                        )

                # WQ191: Seal and write each trace event with proper chain linkage
                for idx, ev in enumerate(trace_events):
                    prev_hash = last_hash if idx == 0 else None
                    if not ev.entry_hash:
                        if prev_hash is None:
                            raise ImmutableLogError("prev_hash not available for chain linkage")
                        ev, _regenerated = self._regenerate_crypto_fields(ev)
                    self._write_line(ev)
                    self._known_ids.add(ev.event_id)

                # WQ191: Chain-tip advancement after all trace events
                last_hash = trace_events[-1].entry_hash if trace_events else ""

                # WQ191: Governance decision (sequence=0) — compute crypto fields for chain linkage
                if not gov_dec_event.entry_hash:
                    prev_gdec_hash = last_hash
                    if self._enable_crypto:
                        signer = self._get_signer()
                        public_key_hex = signer.public_key_hex

                        canonical = canonical_form_for_hash(
                            event_id=gov_dec_event.event_id,
                            trace_id=trace_id,
                            turn_number=turn_number,
                            sequence=0,
                            event_type="governance_decision",
                            payload=dict(gov_dec_payload),
                            timestamp=gov_dec_event.timestamp,
                            prev_hash=prev_gdec_hash,
                            region=gov_dec_event.region or "",
                            jurisdiction=gov_dec_event.jurisdiction or "",
                            ai_system_id=gov_dec_event.ai_system_id or "",
                        )

                        entry_hash = sha256_hex(canonical)
                        entry_signature = signer.sign(canonical)

                        gov_dec_event = EventRecord(
                            event_id=gov_dec_event.event_id,
                            trace_id=trace_id,
                            turn_number=turn_number,
                            sequence=0,
                            event_type="governance_decision",
                            payload=dict(gov_dec_payload),
                            timestamp=gov_dec_event.timestamp,
                            prev_hash=prev_gdec_hash,
                            entry_hash=entry_hash,
                            entry_signature=entry_signature,
                            public_key=public_key_hex,
                            region=gov_dec_event.region or "",
                            jurisdiction=gov_dec_event.jurisdiction or "",
                            ai_system_id=gov_dec_event.ai_system_id or "",
                        )

                self._write_line(gov_dec_event)
                self._known_ids.add(gov_dec_event.event_id)
            return decision_id

        elif mode == self.MODE_TRACE_FIRST:
            # Trace-first: trace exists without governance decision is a
            # detectable incomplete state (Section 3.2 of the contract).
            # Write trace events first, then validate decision's turn_number
            # against the now-established active turn, then write decision.
            with self._lock:
                # Write trace events
                for ev in trace_events:
                    if ev.event_id in self._known_ids:
                        raise ImmutableLogError(
                            f"event_id {ev.event_id!r} already exists in the log"
                        )
                    self._write_line(ev)
                    self._known_ids.add(ev.event_id)

                # Validate turn_number against now-established active turn
                try:
                    active_turn = self._get_active_turn_number(trace_id)
                except ImmutableLogError:
                    active_turn = turn_number  # New trace; this turn_number is the active one

                if turn_number != active_turn:
                    raise ImmutableLogError(
                        f"Governance decision turn_number {turn_number} does not match active turn {active_turn}"
                    )

                # Write governance decision
                try:
                    self._write_line(gov_dec_event)
                    self._known_ids.add(gov_dec_event.event_id)
                except Exception as exc:
                    raise ImmutableLogError(
                        f"Trace-first partial failure for trace_id {trace_id!r}: {exc}"
                    ) from exc
            return decision_id

        elif mode == self.MODE_DECISION_FIRST:
            # Decision-first: stub decision first, then trace, then backfill.
            # Decision-first mode does not validate turn_number against an
            # active turn (governance authority is established before execution).
            stub_trace_id = "pending"
            stub_event = EventRecord(
                event_id=str(uuid.uuid4()),
                trace_id=stub_trace_id,
                turn_number=turn_number,
                sequence=0,
                event_type="governance_decision",
                payload={**dict(gov_dec_payload), "trace_id": stub_trace_id},
                timestamp=datetime.now(timezone.utc).isoformat(),
                ai_system_id="obexgate",
            )

            backfill_event = EventRecord(
                event_id=str(uuid.uuid4()),
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=0,
                event_type="governance_decision",
                payload=dict(gov_dec_payload),
                timestamp=datetime.now(timezone.utc).isoformat(),
                ai_system_id="obexgate",
            )

            with self._lock:
                # Step 1: Write stub decision (with "pending" trace_id)
                self._write_line(stub_event)
                self._known_ids.add(stub_event.event_id)

                # Step 2: Write trace events
                for ev in trace_events:
                    if ev.event_id in self._known_ids:
                        raise ImmutableLogError(
                            f"event_id {ev.event_id!r} already exists in the log"
                        )
                    self._write_line(ev)
                    self._known_ids.add(ev.event_id)

                # Step 3: Backfill confirmed trace_id via correction event
                try:
                    self._write_line(backfill_event)
                    self._known_ids.add(backfill_event.event_id)
                except Exception as exc:
                    raise ImmutableLogError(
                        f"Decision-first partial failure for trace_id {trace_id!r}: {exc}"
                    ) from exc
            return decision_id

        # Should not reach here; mode is validated above
        raise ImmutableLogError(f"Unreachable: invalid mode {mode!r}")

    # -----------------------------------------------------------------------
    # WQ-316: Dropped-event detection and audit completeness
    # -----------------------------------------------------------------------

    def detect_dropped_events(self) -> Dict[str, List[tuple]]:
        """
        Detect per-trace sequence gaps that indicate missing events.

        For every trace_id in the log, events (excluding governance_decision
        sequence=0 placeholders) are sorted by sequence number.  Any
        discontinuity — i.e. where next_seq != prev_seq + 1 — is recorded as
        a (expected, found) pair.

        Returns:
            Dict[trace_id, List[(expected_seq, found_seq)]]
            Empty dict means no gaps detected.
        """
        records = self._read_all_ordered()

        # Group by trace_id, exclude governance_decision placeholder events
        by_trace: Dict[str, List[int]] = {}
        for r in records:
            if r.event_type == "governance_decision":
                continue
            by_trace.setdefault(r.trace_id, []).append(r.sequence)

        gaps: Dict[str, List[tuple]] = {}
        for trace_id, seqs in by_trace.items():
            sorted_seqs = sorted(seqs)
            trace_gaps: List[tuple] = []
            for idx in range(1, len(sorted_seqs)):
                prev = sorted_seqs[idx - 1]
                curr = sorted_seqs[idx]
                if curr != prev + 1:
                    trace_gaps.append((prev + 1, curr))
            if trace_gaps:
                gaps[trace_id] = trace_gaps

        return gaps

    def audit_completeness(self) -> AuditCompletenessReport:
        """
        Return a provable audit completeness verdict.

        Checks:
          1. WAL residue — any .wal files in the WAL directory represent
             events that were pre-written but whose primary-log commit
             status is unknown.
          2. Fallback spill — any events present in the fallback log that
             are not in the primary log (primary write failed for these).
          3. Sequence gaps — as detected by detect_dropped_events().

        passed is True only when all three sub-checks are clean.
        """
        # Check 1: WAL residue
        wal_residue: List[str] = []
        if self._wal_dir.exists():
            for wal_file in self._wal_dir.glob("*.wal"):
                wal_residue.append(wal_file.stem)  # stem == event_id

        # Check 2: Fallback spill
        # Any event present in the fallback log is evidence of a primary-write
        # failure, regardless of whether the event_id is in known_ids.  The
        # fallback file's existence and non-emptiness is itself the signal.
        fallback_spill: List[str] = []
        if self._fallback_path is not None and self._fallback_path.exists():
            with open(self._fallback_path, "r", encoding="utf-8") as fb:
                for line in fb:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                        eid = rec.get("event_id", "")
                        if eid:
                            fallback_spill.append(eid)
                    except json.JSONDecodeError:
                        pass

        # Check 3: Sequence gaps
        sequence_gaps = self.detect_dropped_events()

        passed = not wal_residue and not fallback_spill and not sequence_gaps
        return AuditCompletenessReport(
            passed=passed,
            wal_residue=wal_residue,
            fallback_spill=fallback_spill,
            sequence_gaps=sequence_gaps,
        )

    # -----------------------------------------------------------------------
    # WQ-UNI-191: Cryptographic integrity audit
    # -----------------------------------------------------------------------

    def verify_chain(self) -> list:
        """
        WQ-ARCH-10: Non-raising chain-integrity check for the independent
        Witness verifier (runtime.witness.verifier.verify_chain_independently).

        Distinct from audit_integrity(): that method is fail-closed and RAISES
        EventLogIntegrityError on a broken chain (breach handler). This method
        does NOT raise — it RETURNS the list of failed records so the witness
        can classify the chain into a PASS/BLOCK verdict.

        Independently re-derives chain integrity via the shared SHA-256 recompute
        (runtime.state.chain_verifier.verify_chain), exactly as audit_integrity
        does, then returns a list shaped for verify_chain_independently(store):
        empty list = clean chain (PASS); non-empty = broken (BLOCK).

        Returns:
            list: The failed SEQUENCE NUMBERS (sorted), or [] if the chain is
                clean. These are sequence ids, NOT §11 receipt_ids;
                verify_chain_independently only lists them in its verdict reasons,
                so any stable per-record identifier satisfies its contract.
        """
        records = self._read_all_ordered()
        from src.protocols.runtime.state.chain_verifier import verify_chain as _recompute_chain

        ok, failures_by_seq = _recompute_chain(records)
        return [] if ok else sorted(failures_by_seq.keys())

    def audit_integrity(self) -> "AuditIntegrityReport":
        """
        WQ-UNI-191: Combined completeness + integrity audit.

        Verifies the cryptographic hash chain integrity of the log AND the
        completeness checks from audit_completeness(). Returns fail-closed
        EventLogIntegrityError if any integrity check fails.

        Raises:
            EventLogIntegrityError: If chain verification fails.

        Returns:
            AuditIntegrityReport with passed=True only when all checks pass.
        """
        from dataclasses import dataclass
        from typing import Dict as TypingDict

        @dataclass(frozen=True)
        class AuditIntegrityReport:
            passed: bool
            chain_verification_failures: TypingDict[int, list]
            wal_residue: list
            fallback_spill: list
            sequence_gaps: TypingDict[str, list]
            entries_verified: int

        # Step 1: Verify hash chain integrity
        records = self._read_all_ordered()
        from src.protocols.runtime.state.chain_verifier import verify_chain

        chain_ok, failures_by_seq = verify_chain(records)

        if not chain_ok:
            failed_seqs = list(failures_by_seq.keys())
            # Classify breach type
            if len(failed_seqs) == 1 and failed_seqs[0] == 0:
                breach_type = "genesis_failure"
            elif len(failed_seqs) > len(records) * 0.5:
                breach_type = "bulk_modification"
            else:
                breach_type = "chain_break"

            # WQ-UNI-240: get_breach_handler is imported at module scope.
            from src.protocols.runtime.state.integrity_breach_handler import (
                EventLogIntegrityError,
            )

            bh = get_breach_handler()
            bh.set_breached(
                breach_id=f"integrity-{uuid.uuid4().hex[:8]}",
                failed_sequences=failed_seqs,
                failure_details=failures_by_seq,
                entries_verified=len(records),
                breach_type=breach_type,
            )
            raise EventLogIntegrityError(
                message=f"Chain integrity check failed: {len(failed_seqs)} entries failed verification",
                failed_sequences=failed_seqs,
                failure_details=failures_by_seq,
                breach_type=breach_type,
            )

        # Step 2: Completeness check (no breach, run standard completeness)
        completeness = self.audit_completeness()

        return AuditIntegrityReport(
            passed=chain_ok and completeness.passed,
            chain_verification_failures=failures_by_seq,
            wal_residue=completeness.wal_residue,
            fallback_spill=completeness.fallback_spill,
            sequence_gaps=completeness.sequence_gaps,
            entries_verified=len(records),
        )

    # -----------------------------------------------------------------------
    # Expose immutability constraints explicitly — no update/delete methods exist
    # -----------------------------------------------------------------------

    # Intentional absence: no `update_event()`, no `delete_event()`, no `append_or_update()`