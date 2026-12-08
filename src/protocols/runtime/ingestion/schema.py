# WQ-UNI-010
"""
WQ-UNI-010 — External System Compliance Ingestion.

Schema definitions for external compliance record ingestion:
  - IngestionStatus: pass/fail/partial disposition for an ingested record.
  - ExternalComplianceRecord: normalized compliance record from an external system.
  - IngestionResult: outcome of a single ingest() call, including error details.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, List


class IngestionStatus(str, enum.Enum):
    """
    Disposition assigned to an ingested compliance record.

    Values:
        passed:  The control was evaluated and found compliant.
        failed:  The control was evaluated and found non-compliant.
        partial: Evidence was incomplete or the evaluation was inconclusive.
    """
    PASSED = "passed"
    FAILED = "failed"
    PARTIAL = "partial"


@dataclass(frozen=True)
class ExternalComplianceRecord:
    """
    Normalized compliance record sourced from an external system.

    Fields:
        source_system:  Identifier of the originating system (e.g. "servicenow", "jira").
        source_id:      Record identifier within the source system.
        framework_id:   Compliance framework this record belongs to (e.g. "SOC2", "ISO27001").
        control_id:     Specific control reference within the framework.
        status:         IngestionStatus disposition for this control.
        evidence:       Arbitrary key/value evidence payload attached to the record.
        ingested_at:    ISO8601 UTC timestamp of when the record was ingested.
    """
    source_system: str
    source_id: str
    framework_id: str
    control_id: str
    status: IngestionStatus
    evidence: Dict
    ingested_at: str


@dataclass(frozen=True)
class IngestionResult:
    """
    Outcome of a single ExternalComplianceStore.ingest() call.

    Fields:
        record_id:  Opaque identifier for the stored record (source_system:source_id).
        success:    True if the record was accepted and stored without errors.
        errors:     List of validation or storage error messages (empty on success).
    """
    record_id: str
    success: bool
    errors: List[str] = field(default_factory=list)
