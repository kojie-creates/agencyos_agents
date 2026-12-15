# WQ-UNI-376
"""
WQ-UNI-376 — NIS2 Article 22/23 Incident Reporting Schema.

Implements the notification schema for NIS2 Directive (EU) 2022/2555
Articles 22 (Incident classification) and 23 (Notification obligations).

This module provides frozen dataclasses for:
  - IncidentSignificance: NIS2 Art. 22 significance classification
  - NotificationPhase: Three-phase notification workflow (24h/72h/1mo)
  - NotificationContent: Standardized notification content per Art. 23
  - CrossBorderImpact: Art. 22(3) cross-border impact assessment
  - CompetentAuthority: EU national competent authority reference
  - NotificationTimeline: Full notification lifecycle tracking
  - NotificationRecord: Individual notification submission record

Dependencies:
  - WQ-UNI-110: incident_response schema (base incident types)
  - UCL-014: Immutable audit event log
  - WQ-UNI-084: NIS2AlignmentEngine (competent authority definitions)

NIS2 Art. 22 Requirements:
  - Incident significance classification (substantial impact or real potential)
  - Cross-border impact consideration (affects other EU member states)
  - NIS2 applies to ESSENTIAL and IMPORTANT entities

NIS2 Art. 23 Requirements:
  - Initial notification within 24 hours
  - Follow-up notification within 72 hours
  - Final notification within 1 month
  - Notification content: description, severity, impact, mitigation, root cause

Admissibility rules:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. NotificationPhase is exhaustive — no implicit states.
  4. All records carry ISO8601 timestamps for temporal validity.
  5. UCL-014 binding required for all notification state transitions.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class NotificationPhase(str, enum.Enum):
    """
    Three-phase notification workflow per NIS2 Art. 23.

    Values:
        INITIAL       — Initial notification within 24 hours of significance determination.
        FOLLOW_UP     — Follow-up notification within 72 hours.
        FINAL        — Final notification within 1 month of incident closure.
        NOT_REQUIRED — Incident does not require competent authority notification.
    """
    INITIAL = "initial"
    FOLLOW_UP = "follow_up"
    FINAL = "final"
    NOT_REQUIRED = "not_required"


class IncidentSignificance(str, enum.Enum):
    """
    NIS2 Art. 22 incident significance classification.

    A "significant incident" per NIS2 Art. 22(1) has substantial impact
    or real potential to become substantial, or affects other EU member states.

    Values:
        SIGNIFICANT         — Incident meets NIS2 Art. 22 significance criteria.
        NOT_SIGNIFICANT     — Incident does not meet significance threshold.
        PENDING_ASSESSMENT  — Significance assessment is in progress.
    """
    SIGNIFICANT = "significant"
    NOT_SIGNIFICANT = "not_significant"
    PENDING_ASSESSMENT = "pending_assessment"


class CrossBorderStatus(str, enum.Enum):
    """
    Cross-border impact status per NIS2 Art. 22(3).

    Values:
        NONE          — No cross-border impact detected.
        POTENTIAL    — Real potential for cross-border impact.
        CONFIRMED    — Cross-border impact confirmed.
    """
    NONE = "none"
    POTENTIAL = "potential"
    CONFIRMED = "confirmed"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CrossBorderImpact:
    """
    NIS2 Art. 22(3) cross-border impact assessment.

    Fields:
        has_cross_border_impact:  Whether the incident affects or may affect
                                   systems or services in other EU member states.
        affected_jurisdictions:    Tuple of ISO 3166-1 alpha-2 country codes
                                   for affected EU member states.
        status:                   CrossBorderStatus enum value.
        assessment_basis:         Human-readable justification for the assessment.
        assessed_at:              ISO8601 UTC timestamp when assessment was made.
    """
    has_cross_border_impact: bool
    affected_jurisdictions: Tuple[str, ...]
    status: CrossBorderStatus
    assessment_basis: str
    assessed_at: str

    def to_dict(self) -> dict:
        return {
            "has_cross_border_impact": self.has_cross_border_impact,
            "affected_jurisdictions": list(self.affected_jurisdictions),
            "status": self.status.value,
            "assessment_basis": self.assessment_basis,
            "assessed_at": self.assessed_at,
        }


@dataclass(frozen=True)
class CompetentAuthority:
    """
    EU national competent authority reference for NIS2 notifications.

    Fields:
        authority_id:         Unique identifier for this authority.
        name:                 Official name of the competent authority.
        country_code:         ISO 3166-1 alpha-2 country code.
        contact_email:        Notification contact email address.
        notification_endpoint: URL or system reference for notifications.
        applicable_directives: Tuple of applicable directive identifiers
                               (e.g., "NIS2", "CER").
    """
    authority_id: str
    name: str
    country_code: str
    contact_email: str
    notification_endpoint: str
    applicable_directives: Tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "authority_id": self.authority_id,
            "name": self.name,
            "country_code": self.country_code,
            "contact_email": self.contact_email,
            "notification_endpoint": self.notification_endpoint,
            "applicable_directives": list(self.applicable_directives),
        }


@dataclass(frozen=True)
class NotificationContent:
    """
    Standardized notification content per NIS2 Art. 23(3).

    Required content for all three notification phases.

    Fields:
        description:          Description of the incident.
        severity:             Severity level of the incident.
        impact:               Impact assessment of the incident.
        mitigation:           Mitigation measures taken or planned.
        root_cause:            Root cause of the incident (required for final).
        affected_systems:     Tuple of affected system/service identifiers.
        cross_border_affected: Whether the incident affects other EU member states.
        measures_taken:       Tuple of specific measures taken in response.
    """
    description: str
    severity: str
    impact: str
    mitigation: str
    root_cause: Optional[str] = None
    affected_systems: Tuple[str, ...] = field(default_factory=tuple)
    cross_border_affected: bool = False
    measures_taken: Tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "description": self.description,
            "severity": self.severity,
            "impact": self.impact,
            "mitigation": self.mitigation,
            "root_cause": self.root_cause,
            "affected_systems": list(self.affected_systems),
            "cross_border_affected": self.cross_border_affected,
            "measures_taken": list(self.measures_taken),
        }


@dataclass(frozen=True)
class NotificationRecord:
    """
    Immutable record of a notification submission to a competent authority.

    Fields:
        notification_id:       Unique identifier for this notification.
        incident_id:           Reference to the parent IncidentRecord.
        phase:                 NotificationPhase (INITIAL/FOLLOW_UP/FINAL).
        competent_authority_id: Reference to the CompetentAuthority.
        submitted_at:          ISO8601 UTC timestamp of submission.
        deadline:              ISO8601 UTC deadline for this phase.
        content:               NotificationContent submitted.
        submitted_by:          ID of the submitting actor.
        ucl_014_binding:       Reference to UCL-014 immutable log entry.
    """
    notification_id: str
    incident_id: str
    phase: NotificationPhase
    competent_authority_id: str
    submitted_at: str
    deadline: str
    content: NotificationContent
    submitted_by: str
    ucl_014_binding: str

    def to_dict(self) -> dict:
        return {
            "notification_id": self.notification_id,
            "incident_id": self.incident_id,
            "phase": self.phase.value,
            "competent_authority_id": self.competent_authority_id,
            "submitted_at": self.submitted_at,
            "deadline": self.deadline,
            "content": self.content.to_dict(),
            "submitted_by": self.submitted_by,
            "ucl_014_binding": self.ucl_014_binding,
        }


@dataclass(frozen=True)
class NotificationTimeline:
    """
    Full notification lifecycle tracking for an incident.

    Aggregates all notification state for a single incident including:
    - Significance classification
    - Cross-border impact assessment
    - All notification records (initial/follow-up/final)
    - Deadline status

    Fields:
        incident_id:              Reference to the IncidentRecord.
        significance:              Current IncidentSignificance classification.
        significance_determined_at: ISO8601 UTC timestamp of significance determination.
        significance_basis:         Justification for significance classification.
        notifications:             Tuple of all NotificationRecord for this incident.
        cross_border_impact:       CrossBorderImpact assessment result.
        next_deadline:             ISO8601 UTC of next notification deadline (or None).
        overdue:                   Whether any deadline has been missed.
    """
    incident_id: str
    significance: IncidentSignificance
    significance_determined_at: str
    significance_basis: str
    notifications: Tuple[NotificationRecord, ...] = field(default_factory=tuple)
    cross_border_impact: Optional[CrossBorderImpact] = None
    next_deadline: Optional[str] = None
    overdue: bool = False

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "significance": self.significance.value,
            "significance_determined_at": self.significance_determined_at,
            "significance_basis": self.significance_basis,
            "notifications": [n.to_dict() for n in self.notifications],
            "cross_border_impact": (
                self.cross_border_impact.to_dict()
                if self.cross_border_impact else None
            ),
            "next_deadline": self.next_deadline,
            "overdue": self.overdue,
        }


# ---------------------------------------------------------------------------
# Standard EU Competent Authorities (pre-configured)
# ---------------------------------------------------------------------------

# These are representative examples. In production, these would be
# loaded from a configuration or external authority registry.
_STANDARD_COMPETENT_AUTHORITIES: Tuple[CompetentAuthority, ...] = (
    CompetentAuthority(
        authority_id="nis2-ca-de-bsi",
        name="Bundesamt fur Sicherheit in der Informationstechnik",
        country_code="DE",
        contact_email="nis2@bsi.bund.de",
        notification_endpoint="https://nis2-reporting.bsi.bund.de",
        applicable_directives=("NIS2",),
    ),
    CompetentAuthority(
        authority_id="nis2-ca-fr-anssi",
        name="Agence Nationale de la Securite des Systemes d'Information",
        country_code="FR",
        contact_email="notifications@ssi.gouv.fr",
        notification_endpoint="https://nis2.ssi.gouv.fr",
        applicable_directives=("NIS2",),
    ),
    CompetentAuthority(
        authority_id="nis2-ca-nl-dutchnv",
        name="Nationaal Cyber Security Centrum",
        country_code="NL",
        contact_email="nis2@ncsc.nl",
        notification_endpoint="https://nis2.ncsc.nl",
        applicable_directives=("NIS2",),
    ),
    CompetentAuthority(
        authority_id="nis2-ca-es-ccn",
        name="Centro Criptologico Nacional",
        country_code="ES",
        contact_email="nis2@ccn.cni.es",
        notification_endpoint="https://nis2.ccn.cni.es",
        applicable_directives=("NIS2",),
    ),
)


def get_standard_competent_authorities() -> Tuple[CompetentAuthority, ...]:
    """
    Return the tuple of standard EU competent authorities.

    Returns:
        Tuple of CompetentAuthority records for standard EU jurisdictions.
    """
    return _STANDARD_COMPETENT_AUTHORITIES


def get_competent_authority_by_country(
    country_code: str,
) -> Optional[CompetentAuthority]:
    """
    Look up a competent authority by ISO 3166-1 alpha-2 country code.

    Args:
        country_code: Two-letter ISO 3166-1 alpha-2 country code.

    Returns:
        CompetentAuthority if found, None otherwise.
    """
    for ca in _STANDARD_COMPETENT_AUTHORITIES:
        if ca.country_code == country_code.upper():
            return ca
    return None
