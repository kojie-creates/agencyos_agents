"""Export serializers for evidence bundles — WQ-UNI-3236 (MOCK-BR-002 §3).

Provides format-specific serializers for EvidenceBundle:
  - JSONExporter: pretty-printed JSON (SOC 2 auditor-ready)
  - CSVExporter: flattened CSV for spreadsheet consumption

All exporters follow the EvidenceExporter protocol.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Protocol

from src.protocols.runtime.reporting.evidence_packager.bundle_schema import EvidenceBundle


class EvidenceExporter(Protocol):
    """Protocol for evidence bundle export serializers."""

    def export(self, bundle: EvidenceBundle) -> str:
        """Serialise the bundle to a string in the target format."""
        ...


class JSONExporter:
    """Export evidence bundle as pretty-printed JSON.

    The output is structured for direct consumption by SOC 2 auditors:
      - Risk register (from compliance monitor scores)
      - Control attestations (from manifest satisfied requirements)
      - Enforcement records (from compliance monitor violations)
      - Compliance snapshots (from executive summary, if available)
      - Audit trail with timestamps
      - Hash chain for tamper evidence
    """

    def __init__(self, indent: int = 2) -> None:
        """Initialise with optional indent level (default 2)."""
        self._indent = indent

    def export(self, bundle: EvidenceBundle) -> str:
        """Serialise the evidence bundle as pretty-printed JSON string."""
        return json.dumps(bundle.as_dict(), indent=self._indent, default=str)


class CSVExporter:
    """Export evidence bundle as flattened CSV.

    Each row represents a single enforcement record or requirement entry.
    Suitable for import into spreadsheet applications for analysis.
    """

    def export(self, bundle: EvidenceBundle) -> str:
        """Serialise the evidence bundle as a CSV string.

        The CSV contains one row per enforcement record or requirement:
          - bundle_id, generated_at, org_id, framework_id (repeated per row)
          - category: "enforcement_record" | "requirement" | "risk_entry"
          - key fields flattened for spreadsheet consumption
        """
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "bundle_id",
            "generated_at",
            "org_id",
            "framework_id",
            "category",
            "identifier",
            "status",
            "detail",
            "hash_chain",
        ])

        bundle_dict = bundle.as_dict()
        base_row = [
            bundle.bundle_id,
            bundle.generated_at,
            bundle.org_id,
            bundle.framework_id,
        ]

        # Enforcement records
        for record in bundle.enforcement_records:
            writer.writerow(base_row + [
                "enforcement_record",
                record.get("violation_id", ""),
                record.get("violation_kind", ""),
                record.get("reason", ""),
                bundle.hash_chain,
            ])

        # Requirements from manifest
        for req in bundle.manifest.get("requirements", []):
            writer.writerow(base_row + [
                "requirement",
                req.get("req_id", ""),
                req.get("status", ""),
                req.get("title", ""),
                bundle.hash_chain,
            ])

        # Risk register entries
        for record in bundle.enforcement_records:
            if isinstance(record, dict) and record.get("section") == "risk_register":
                for entry in record.get("entries", []):
                    writer.writerow(base_row + [
                        "risk_entry",
                        entry.get("procedure_id", ""),
                        str(entry.get("score", "")),
                        f"violations={entry.get('violation_count', '')}",
                        bundle.hash_chain,
                    ])

        # Trust receipt entries
        for receipt in bundle.trust_receipts:
            writer.writerow(base_row + [
                "trust_receipt",
                receipt.get("receipt_id", ""),
                receipt.get("boundary_state", ""),
                f"action={receipt.get('action_id', '')} "
                f"prod={receipt.get('production_event', '')} "
                f"sim={receipt.get('simulated', '')}",
                bundle.hash_chain,
            ])

        # Integrity posture summary rows
        posture = bundle.integrity_posture
        if posture:
            mc = posture.get("mode_counts", {})
            writer.writerow(base_row + [
                "posture",
                "mode_counts",
                "",
                f"observe={mc.get('observe',0)} warn={mc.get('warn',0)} gate={mc.get('gate',0)}",
                bundle.hash_chain,
            ])
            writer.writerow(base_row + [
                "posture",
                "provenance",
                f"unknown={posture.get('unknown_origin_count',0)}",
                f"disputed={posture.get('disputed_count',0)}",
                bundle.hash_chain,
            ])
            writer.writerow(base_row + [
                "posture",
                "degraded",
                f"overdue_observe={posture.get('overdue_observe_count',0)}",
                f"degraded_warn={posture.get('degraded_warn_count',0)}",
                bundle.hash_chain,
            ])

        return output.getvalue()
