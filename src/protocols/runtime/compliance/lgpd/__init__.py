# coding: utf-8
"""
runtime.compliance.lgpd -- LGPD Compliance Module.

Provides:
  - WQ-UNI-212: LGPD Article 18 Data Subject Rights Workflow
  - WQ-UNI-214: LGPD DPO/Encarregado Contact Surface
  - WQ-UNI-215: LGPD Article 48 Breach Notification Workflow

Design constraints:
    - Frozen dataclasses — no mutation after construction
    - All timestamps ISO8601 UTC
    - Consequence ownership stamps per WQ-UNI-176 on every evidence pack
    - No delivery mechanism — evidence assembly and audit trail only
    - No PII in evidence pack — WQ-UNI-194 redaction applied at assembly
    - No deletion — anonymization or blocking only per WQ-UNI-191
    - All events emitted to ImmutableEventLog with trace_id binding
"""

from __future__ import annotations

from src.protocols.runtime.compliance.lgpd.article_18_workflow import (
    RIGHT_ID,
    RIGHT_ID_values,
    Article18IntakeRequest,
    Article18EvidenceItem,
    Article18EvidencePack,
    IntakeValidationError,
    EvidenceAssemblyError,
    CONSEQUENCE_OWNER_MAP,
    DEFAULT_RESPONSE_WINDOW_DAYS,
    RESPONSE_CHANNELS,
    EVIDENCE_TYPE_MAP,
    assemble_evidence_pack,
    record_intake_acknowledgement,
    record_response_delivery,
    record_timeline_extension,
    record_evidence_redaction,
    record_cross_border_routing,
    record_transfer_prohibited,
)

from src.protocols.runtime.compliance.lgpd.dpo_contact import (
    DpoRecord,
    DpoRecordConstructionError,
    DpoUnreachableError,
    RoleNotDeclaredError,
    VerificationResult,
    verify_dpo_public_contact,
    emit_dpo_escalation_trigger,
    record_dpo_unreachable_violation,
    _load_dpo_record,
    _validate_email_format,
    _derive_dpo_event_class,
)

from src.protocols.runtime.compliance.lgpd.breach_notification import (
    # Enums
    BreachCategory,
    BreachSeverity,
    BreachEvidenceType,
    # Core dataclasses
    BreachIncidentIntake,
    BreachEvidenceItem,
    ANPDBreachPackage,
    # Error types
    BreachIncidentConstructionError,
    BreachEvidenceAssemblyError,
    BreachFollowupOverdueError,
    BreachClassificationError,
    # Constants
    ANPD_NOTIFICATION_WINDOW_HOURS,
    NOTIFICATION_CHANNELS,
    VALID_HARM_LEVELS,
    BREACH_CONSEQUENCE_OWNER_MAP,
    SEVERITY_EVIDENCE_MAP,
    # Pure functions
    compute_severity,
    # Assembly
    assemble_breach_evidence_pack,
    # Event emission
    record_breach_incident,
    emit_breach_obligations,
    emit_breach_obligations_for_intake,
    emit_anpd_package_assembled,
    emit_data_subject_notification_delivered,
    emit_breach_evidence_redacted,
    # Follow-up
    schedule_followup,
    complete_followup,
    check_overdue_followups,
    # DPO routing
    route_to_dpo,
    # Filing record
    record_anpd_filed,
    record_classification_review_requested,
)

__all__ = [
    # Right identifiers (WQ-UNI-212)
    "RIGHT_ID",
    "RIGHT_ID_values",
    # Core dataclasses (WQ-UNI-212)
    "Article18IntakeRequest",
    "Article18EvidenceItem",
    "Article18EvidencePack",
    # Errors (WQ-UNI-212)
    "IntakeValidationError",
    "EvidenceAssemblyError",
    # Ownership map (WQ-UNI-212)
    "CONSEQUENCE_OWNER_MAP",
    # Constants (WQ-UNI-212)
    "DEFAULT_RESPONSE_WINDOW_DAYS",
    "RESPONSE_CHANNELS",
    "EVIDENCE_TYPE_MAP",
    # Engine functions (WQ-UNI-212)
    "assemble_evidence_pack",
    "record_intake_acknowledgement",
    "record_response_delivery",
    "record_timeline_extension",
    "record_evidence_redaction",
    "record_cross_border_routing",
    "record_transfer_prohibited",
    # DPO Record (WQ-UNI-214)
    "DpoRecord",
    # Error types (WQ-UNI-214)
    "DpoRecordConstructionError",
    "DpoUnreachableError",
    "RoleNotDeclaredError",
    # Verification (WQ-UNI-214)
    "VerificationResult",
    "verify_dpo_public_contact",
    # Emission (WQ-UNI-214)
    "emit_dpo_escalation_trigger",
    "record_dpo_unreachable_violation",
    # Helpers (exposed for testing)
    "_load_dpo_record",
    "_validate_email_format",
    "_derive_dpo_event_class",
    # Breach notification enums (WQ-UNI-215)
    "BreachCategory",
    "BreachSeverity",
    "BreachEvidenceType",
    # Breach notification dataclasses (WQ-UNI-215)
    "BreachIncidentIntake",
    "BreachEvidenceItem",
    "ANPDBreachPackage",
    # Breach notification errors (WQ-UNI-215)
    "BreachIncidentConstructionError",
    "BreachEvidenceAssemblyError",
    "BreachFollowupOverdueError",
    "BreachClassificationError",
    # Breach notification constants (WQ-UNI-215)
    "ANPD_NOTIFICATION_WINDOW_HOURS",
    "NOTIFICATION_CHANNELS",
    "VALID_HARM_LEVELS",
    "BREACH_CONSEQUENCE_OWNER_MAP",
    "SEVERITY_EVIDENCE_MAP",
    # Breach notification pure functions (WQ-UNI-215)
    "compute_severity",
    # Breach notification assembly (WQ-UNI-215)
    "assemble_breach_evidence_pack",
    # Breach notification event emission (WQ-UNI-215)
    "record_breach_incident",
    "emit_breach_obligations",
    "emit_breach_obligations_for_intake",
    "emit_anpd_package_assembled",
    "emit_data_subject_notification_delivered",
    "emit_breach_evidence_redacted",
    # Breach notification follow-up (WQ-UNI-215)
    "schedule_followup",
    "complete_followup",
    "check_overdue_followups",
    # Breach notification DPO routing (WQ-UNI-215)
    "route_to_dpo",
    # Breach notification filing record (WQ-UNI-215)
    "record_anpd_filed",
    "record_classification_review_requested",
]
