"""
ReportRecord schema — WQ-272.

Frozen dataclass representing a stored compliance report registration entry.
Binds a report_id to its generation inputs, event log snapshot reference,
rule version set, and a content hash for reproducibility verification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class ReportRecord:
    """
    Immutable record of a compliance report generation event.

    Fields:
        report_id:               Stable identifier for this report (UUID str).
        generated_at:            UTC datetime when the report was generated.
        query_params:            Dict of all input parameters used to generate
                                 the report (window bounds, log path, etc.).
        event_log_snapshot_ref:  Opaque reference to the event log snapshot used
                                 (e.g. content hash of the JSONL file, or a
                                 snapshot_ref from ComplianceReportInput).
        rule_version_set:        Ordered list of rule version IDs active at
                                 report generation time (e.g. ["GOV-R001@v2",
                                 "GOV-R006@v1"]).  Empty list when no rule
                                 versioning metadata is available.
        report_hash:             SHA-256 hex digest of the canonical report
                                 content, enabling byte-for-byte reproducibility
                                 checks.
    """

    report_id: str
    generated_at: datetime
    query_params: dict  # type: ignore[type-arg]
    event_log_snapshot_ref: str
    rule_version_set: list  # type: ignore[type-arg]
    report_hash: str
