# coding: utf-8
# WQ-UNI-210
"""
runtime/compliance/eu_ai_act/art72_post_market_monitoring_schema.py -- WQ-UNI-210

EU AI Act Article 72 (post-market monitoring) + Article 73 (serious incident
reporting) schema definitions.

Defines the frozen dataclasses for:
    - MonitoringPlan                 Art 72(3) post-market monitoring plan
    - TelemetryRecord                records collected from subsystem surfaces
    - SeriousIncidentReport          Art 73 serious-incident report with 15-day
                                     reportable deadline
    - ART72MonitoringPackage         regulator-readable export aggregate

Design constraints:
    - All dataclasses frozen (immutable once constructed)
    - No entries ever deleted; superseded entries retain audit trail (WQ-UNI-191)
    - All timestamps ISO8601 UTC
    - No raw payloads stored in TelemetryRecord; only payload_hash and non-PII
      summary (WQ-UNI-194 PII discipline at writer boundary)
    - entry_hash provides tamper-evidence via SHA-256

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 72 (post-market monitoring)
    - Regulation (EU) 2024/1689 (EU AI Act), Article 73 (serious incident reporting)
    - Art 72(1): providers shall establish and document a post-market monitoring
      system proportionate to the nature of the AI system and its risks
    - Art 72(2): actively and systematically collect, document and analyse
      relevant data on performance throughout the lifetime
    - Art 72(3): post-market monitoring plan per Commission template
    - Art 73(2): providers shall report serious incidents to market surveillance
      authorities of the Member States where the incident occurred immediately
      after having established a causal link, and no later than 15 days
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# TelemetrySourceKind -- where post-market signals come from
# ---------------------------------------------------------------------------

class TelemetrySourceKind(str, Enum):
    """
    Closed taxonomy of telemetry sources contributing to Art-72 monitoring.

    Sources are adapter endpoints; each has a dedicated observe_* method on
    ART72PostMarketMonitoringEngine.
    """
    EXCEPTION_ANALYTICS = "exception_analytics"    # WQ-UNI-166 governance health
    DRIFT_DETECTION = "drift_detection"            # WQ-UNI-041 behavioral drift
    EVF_VERIFICATION = "evf_verification"          # EVF deployability surface
    DEPLOYER_FEEDBACK = "deployer_feedback"        # structured deployer signals
    FIELD_REPORT = "field_report"                  # incident-adjacent field reports


# ---------------------------------------------------------------------------
# IncidentSeverity -- Art-73 reportability gate
# ---------------------------------------------------------------------------

class IncidentSeverity(str, Enum):
    """
    Closed severity taxonomy for post-market incidents.

    Per Art 73: only SERIOUS and CRITICAL incidents are reportable to market
    surveillance authorities. MINOR and MAJOR are tracked for internal
    monitoring and Art-9 feedback but do not trigger the 15-day clock.
    """
    MINOR = "minor"           # tracked, not reportable
    MAJOR = "major"           # tracked, not reportable
    SERIOUS = "serious"       # Art-73 reportable, 15-day deadline
    CRITICAL = "critical"     # Art-73 reportable, 15-day deadline


REPORTABLE_SEVERITIES: frozenset[IncidentSeverity] = frozenset({
    IncidentSeverity.SERIOUS,
    IncidentSeverity.CRITICAL,
})


# ---------------------------------------------------------------------------
# TelemetryRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TelemetryRecord:
    """
    A single post-market telemetry record.

    Fields:
        record_id:      Unique identifier (UUID).
        source:         TelemetrySourceKind producing this record.
        observed_at:    ISO8601 UTC timestamp of observation.
        summary:        Caller-provided non-PII summary string.
                        Raw payload MUST NOT be stored here (WQ-UNI-194).
        severity:       0.0 - 1.0 normalized severity of the signal.
        payload_hash:   SHA-256 hex of the originating payload. Anchors the
                        record to an external store without carrying the
                        payload itself.
        trace_id:       Causal trace id for cross-system correlation.
        entry_hash:     SHA-256 hex of the record for tamper-evidence.

    Invariants:
        - summary is a non-empty caller-provided string (no inference).
        - severity is in [0.0, 1.0].
        - payload_hash is a non-empty hex digest; if the original payload did
          not exist (synthetic record), caller passes sha256(b"") explicitly.
    """
    record_id: str
    source: TelemetrySourceKind
    observed_at: str
    summary: str
    severity: float
    payload_hash: str
    trace_id: str
    entry_hash: str = field(default="")


# ---------------------------------------------------------------------------
# SeriousIncidentReport -- Art 73 contract
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SeriousIncidentReport:
    """
    Art-73 serious incident report.

    Fields:
        report_id:            Unique identifier (UUID).
        ai_system_id:         Identifier of the AI system involved.
        provider_name:        Legal name of the provider (reporter).
        incident_type:        Short canonical incident category label.
        description:          Human-readable description of the event.
        circumstances:        Circumstances in which the incident occurred.
        corrective_actions:   Corrective actions taken (may be empty string
                              at first assembly; superseded later once actions
                              are applied).
        severity:             IncidentSeverity classification.
        detected_at:          ISO8601 UTC timestamp the incident was detected.
        reportable_deadline:  ISO8601 UTC timestamp by which the provider must
                              notify the competent market surveillance
                              authority. Derived = detected_at + 15 days.
                              Set only for severities in REPORTABLE_SEVERITIES.
        notified_authority:   True once the provider has recorded authority
                              notification (mark_authority_notified supersedes
                              the record to set this to True).
        superseded_by:        report_id of the superseding entry, if any.
        entry_hash:           SHA-256 hex tamper-evidence anchor.

    Invariants (enforced at engine construction):
        - Non-reportable severities carry reportable_deadline="".
        - Reportable severities carry reportable_deadline = detected_at + 15d.
        - Superseded records are never mutated; successor holds new state.
    """
    report_id: str
    ai_system_id: str
    provider_name: str
    incident_type: str
    description: str
    circumstances: str
    corrective_actions: str
    severity: IncidentSeverity
    detected_at: str
    reportable_deadline: str
    notified_authority: bool = False
    superseded_by: Optional[str] = None
    entry_hash: str = field(default="")


# ---------------------------------------------------------------------------
# MonitoringPlan -- Art 72(3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MonitoringPlan:
    """
    Art 72(3) post-market monitoring plan.

    Fields:
        plan_id:                    Unique identifier (UUID).
        ai_system_id:               Identifier of the AI system covered.
        provider_name:              Legal name of the provider.
        data_collection_sources:    Tuple of TelemetrySourceKind enumerating
                                    the source surfaces this plan draws from.
        collection_cadence:         Human-readable cadence descriptor
                                    (e.g. "continuous", "daily", "weekly").
        performance_metrics:        Tuple of metric identifiers tracked.
        thresholds:                 Tuple of (metric, threshold) frozen pairs.
                                    Used as immutable key/value mapping so the
                                    dataclass remains hashable.
        reportable_incident_types:  Tuple of incident_type labels the plan
                                    explicitly treats as reportable.
        art9_feedback_channel:      True when threshold breach re-opens the
                                    Art-9 risk management cycle.
        created_at:                 ISO8601 UTC timestamp of plan creation.
        superseded_by:              plan_id of the superseding plan, if any.
        entry_hash:                 SHA-256 hex tamper-evidence anchor.
    """
    plan_id: str
    ai_system_id: str
    provider_name: str
    data_collection_sources: tuple[TelemetrySourceKind, ...]
    collection_cadence: str
    performance_metrics: tuple[str, ...]
    thresholds: tuple[tuple[str, float], ...]
    reportable_incident_types: tuple[str, ...]
    art9_feedback_channel: bool
    created_at: str
    superseded_by: Optional[str] = None
    entry_hash: str = field(default="")


# ---------------------------------------------------------------------------
# ART72MonitoringPackage -- regulator-facing export
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ART72MonitoringPackage:
    """
    Regulator-readable export of the Art-72 post-market monitoring state.

    Fields:
        package_id:             Unique identifier (UUID).
        provider_name:          Legal name of the provider.
        system_id:              Identifier of the AI system covered.
        monitoring_plan:        Currently active MonitoringPlan (not superseded).
                                May be None if no plan has been registered yet.
        telemetry_summary:      Tuple of (source_label, count) pairs summarising
                                telemetry by source.
        active_incidents:       Tuple of active (non-superseded)
                                SeriousIncidentReport records.
        review_triggers_fired:  Total count of Art-9 review triggers fired
                                from this engine.
        generated_at:           ISO8601 UTC timestamp of package generation.
    """
    package_id: str
    provider_name: str
    system_id: str
    monitoring_plan: Optional[MonitoringPlan]
    telemetry_summary: tuple[tuple[str, int], ...]
    active_incidents: tuple[SeriousIncidentReport, ...]
    review_triggers_fired: int
    generated_at: str
