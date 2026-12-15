"""
ReportReproducer — WQ-272.

Re-runs a compliance report from stored ReportRecord inputs and verifies
that the resulting report hash matches the originally stored hash.

Design:
  - Constructor injection for ReportRegistry and ExecutionHasher.
  - Fire-and-forget pattern for any auxiliary writes — failures caught/logged,
    never re-raised.
  - Returns a ReproductionResult with a match flag and the reproduced report.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.audit.compliance_report import (
    ComplianceReportInput,
    ComplianceReport,
    generate_compliance_report,
)
from src.protocols.runtime.determinism.hasher import ExecutionHasher
from src.protocols.runtime.report_registry.registry import ReportRegistry
from src.protocols.runtime.report_registry.schema import ReportRecord

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ReproductionResult:
    """
    Result of a report reproduction attempt.

    Fields:
        report_id:        The report_id that was reproduced.
        hash_matches:     True if the reproduced report hash equals the stored hash.
        stored_hash:      Hash stored in the ReportRecord (from original generation).
        reproduced_hash:  Hash computed from the freshly-generated report.
        report:           The freshly-generated ComplianceReport (or None on error).
        error:            Human-readable error message when reproduction failed.
    """

    report_id: str
    hash_matches: bool
    stored_hash: str
    reproduced_hash: str
    report: ComplianceReport | None
    error: str | None = None


# ---------------------------------------------------------------------------
# Canonical report serialisation for hashing
# ---------------------------------------------------------------------------

def _canonical_report_dict(report: ComplianceReport) -> dict[str, Any]:
    """
    Return a stable, hash-friendly dict representation of the report.

    Strips fields that legitimately differ between regenerations (report_id,
    generated_at) and retains all content fields.  The same deterministic
    inputs will always produce the same canonical dict.
    """
    d = report.to_dict()
    # Remove fields that are intentionally non-deterministic across runs
    d.pop("report_id", None)
    d.pop("generated_at", None)
    return d


def compute_report_hash(report: ComplianceReport, hasher: ExecutionHasher) -> str:
    """Compute the canonical SHA-256 hash for a ComplianceReport."""
    return hasher.hash(_canonical_report_dict(report))


# ---------------------------------------------------------------------------
# ReportReproducer
# ---------------------------------------------------------------------------

class ReportReproducer:
    """
    Reproduces a compliance report from stored inputs and verifies the hash.

    Usage::

        registry = ReportRegistry()
        hasher = ExecutionHasher()
        reproducer = ReportReproducer(registry=registry, hasher=hasher)

        result = reproducer.reproduce("some-report-id")
        assert result.hash_matches
    """

    def __init__(
        self,
        registry: ReportRegistry,
        hasher: ExecutionHasher | None = None,
    ) -> None:
        self._registry = registry
        self._hasher = hasher if hasher is not None else ExecutionHasher()

    def reproduce(self, report_id: str) -> ReproductionResult:
        """
        Re-generate the report identified by report_id and verify its hash.

        Steps:
          1. Look up ReportRecord by report_id.
          2. Reconstruct ComplianceReportInput from stored query_params.
          3. Re-run generate_compliance_report with those inputs.
          4. Compute hash of reproduced report.
          5. Compare against stored report_hash.

        Returns:
            ReproductionResult with hash_matches=True when hashes agree.

        The result always includes hash_matches, stored_hash, and reproduced_hash
        (even when reproduction fails — reproduced_hash will be empty string and
        hash_matches will be False).
        """
        record = self._registry.get(report_id)
        if record is None:
            return ReproductionResult(
                report_id=report_id,
                hash_matches=False,
                stored_hash="",
                reproduced_hash="",
                report=None,
                error=f"No ReportRecord found for report_id={report_id!r}",
            )

        # Reconstruct input from stored query_params
        qp = record.query_params
        report_input = ComplianceReportInput(
            window_start_iso=qp.get("window_start_iso"),
            window_end_iso=qp.get("window_end_iso"),
            event_log_path=qp.get("event_log_path", "runtime_state/wq236_event_log.jsonl"),
            snapshot_ref=qp.get("snapshot_ref"),
        )

        # Re-generate
        try:
            report = generate_compliance_report(report_input)
        except Exception as exc:
            logger.error(
                "ReportReproducer: failed to regenerate report %s: %s",
                report_id,
                exc,
            )
            return ReproductionResult(
                report_id=report_id,
                hash_matches=False,
                stored_hash=record.report_hash,
                reproduced_hash="",
                report=None,
                error=f"Report regeneration failed: {exc}",
            )

        # Hash reproduced report
        try:
            reproduced_hash = compute_report_hash(report, self._hasher)
        except Exception as exc:
            logger.error(
                "ReportReproducer: failed to hash reproduced report %s: %s",
                report_id,
                exc,
            )
            return ReproductionResult(
                report_id=report_id,
                hash_matches=False,
                stored_hash=record.report_hash,
                reproduced_hash="",
                report=report,
                error=f"Hash computation failed: {exc}",
            )

        hash_matches = reproduced_hash == record.report_hash

        if not hash_matches:
            logger.warning(
                "ReportReproducer: hash mismatch for report_id=%s "
                "stored=%s reproduced=%s",
                report_id,
                record.report_hash,
                reproduced_hash,
            )

        return ReproductionResult(
            report_id=report_id,
            hash_matches=hash_matches,
            stored_hash=record.report_hash,
            reproduced_hash=reproduced_hash,
            report=report,
            error=None,
        )
