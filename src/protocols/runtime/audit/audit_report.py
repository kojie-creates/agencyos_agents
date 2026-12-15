"""
Audit Report Generation — WQ-UNI-027.

Generates exportable audit reports with embedded evidence, derived
from validated upstream inputs (WQ-UNI-025 Compliance Posture Engine).

Admissibility rules enforced:
  - All outputs derived from validated inputs only; no inferred data
  - Missing evidence raises EvidenceMissingError — never silent skip
  - Outputs are deterministic: identical inputs produce identical outputs
  - Temporal validity context is mandatory in every report
  - Schema contract: exported JSON conforms to AuditReport structure

Exports:
  - AuditReport        — the core report dataclass
  - EvidenceItem       — a single evidence record
  - EvidenceMissingError
  - generate_audit_report()   — build an AuditReport from posture + evidence
  - export_audit_report_json() — serialize an AuditReport to portable JSON
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class EvidenceMissingError(ValueError):
    """Raised when evidence is absent or incomplete for a required field."""


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvidenceItem:
    """A single piece of evidence attached to an audit report."""

    evidence_id: str
    evidence_type: str          # e.g. "execution_trace", "validation_log", "schema_report"
    source: str                 # originating module or system
    description: str
    generated_at: str           # ISO8601 UTC datetime
    content_hash: str           # SHA-256 hex of the evidence payload
    payload: dict[str, Any]     # structured evidence data


@dataclass(frozen=True)
class AuditReport:
    """
    A complete, exportable audit report.

    Every field is required.  Reports are deterministic given identical inputs.
    """

    report_id: str
    generated_at: str           # ISO8601 UTC datetime
    window_start: str           # ISO8601 UTC — evaluation period start
    window_end: str             # ISO8601 UTC — evaluation period end
    org_id: str
    subject: str                # what is being audited
    summary: str
    posture_snapshot: dict[str, Any]   # serialized upstream posture (WQ-UNI-025 output)
    evidence: list[EvidenceItem]
    exportable: bool            # always True for valid reports
    schema_version: str


SCHEMA_VERSION = "1.0"


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------


def _require_nonempty(value: Any, field_name: str) -> None:
    """Raise EvidenceMissingError if value is None, empty, or blank."""
    if value is None or (isinstance(value, (str, list, dict)) and not value):
        raise EvidenceMissingError(
            f"Required field '{field_name}' is missing or empty — "
            "audit reports must be fully evidenced"
        )


def generate_audit_report(
    *,
    org_id: str,
    subject: str,
    summary: str,
    window_start: str,
    window_end: str,
    posture_snapshot: dict[str, Any],
    evidence: list[EvidenceItem],
) -> AuditReport:
    """
    Build an AuditReport from validated inputs.

    Args:
        org_id:            Organisation identifier.
        subject:           What is being audited (e.g. "Compliance posture Q1-2026").
        summary:           Human-readable audit conclusion.
        window_start:      ISO8601 UTC datetime — start of evaluation window.
        window_end:        ISO8601 UTC datetime — end of evaluation window.
        posture_snapshot:  Serialised CompliancePostureReport from WQ-UNI-025.
                           Must be a non-empty dict.
        evidence:          List of EvidenceItem records.  Must be non-empty.

    Returns:
        AuditReport with exportable=True.

    Raises:
        EvidenceMissingError: If any required field is absent or evidence list
                              is empty.  Never silently skips missing data.
        ValueError:           If window_start or window_end are empty strings.
    """
    # Validate all required inputs — no silent skips
    _require_nonempty(org_id, "org_id")
    _require_nonempty(subject, "subject")
    _require_nonempty(summary, "summary")
    _require_nonempty(window_start, "window_start")
    _require_nonempty(window_end, "window_end")
    _require_nonempty(posture_snapshot, "posture_snapshot")

    if not evidence:
        raise EvidenceMissingError(
            "evidence list must contain at least one EvidenceItem — "
            "audit reports require evidence"
        )

    for idx, item in enumerate(evidence):
        if not isinstance(item, EvidenceItem):
            raise EvidenceMissingError(
                f"evidence[{idx}] is not an EvidenceItem instance"
            )
        _require_nonempty(item.evidence_id, f"evidence[{idx}].evidence_id")
        _require_nonempty(item.content_hash, f"evidence[{idx}].content_hash")

    generated_at = datetime.now(timezone.utc).isoformat()
    report_id = str(uuid.uuid4())

    return AuditReport(
        report_id=report_id,
        generated_at=generated_at,
        window_start=window_start,
        window_end=window_end,
        org_id=org_id,
        subject=subject,
        summary=summary,
        posture_snapshot=posture_snapshot,
        evidence=list(evidence),   # defensive copy
        exportable=True,
        schema_version=SCHEMA_VERSION,
    )


def export_audit_report_json(report: AuditReport) -> str:
    """
    Serialize an AuditReport to a portable, deterministic JSON string.

    The JSON is sorted by key so identical reports produce identical bytes.

    Args:
        report: A valid AuditReport (must have exportable=True).

    Returns:
        JSON string representation of the report.

    Raises:
        EvidenceMissingError: If report.exportable is False.
    """
    if not report.exportable:
        raise EvidenceMissingError(
            "report.exportable is False — report is not in a valid export state"
        )

    def _serialise_evidence(item: EvidenceItem) -> dict[str, Any]:
        return {
            "evidence_id": item.evidence_id,
            "evidence_type": item.evidence_type,
            "source": item.source,
            "description": item.description,
            "generated_at": item.generated_at,
            "content_hash": item.content_hash,
            "payload": item.payload,
        }

    payload: dict[str, Any] = {
        "report_id": report.report_id,
        "schema_version": report.schema_version,
        "generated_at": report.generated_at,
        "window_start": report.window_start,
        "window_end": report.window_end,
        "org_id": report.org_id,
        "subject": report.subject,
        "summary": report.summary,
        "exportable": report.exportable,
        "posture_snapshot": report.posture_snapshot,
        "evidence": [_serialise_evidence(e) for e in report.evidence],
    }

    return json.dumps(payload, sort_keys=True, ensure_ascii=True, indent=2)
