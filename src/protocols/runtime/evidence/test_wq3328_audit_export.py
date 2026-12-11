"""
WQ-UNI-3328 — Audit export assembly for cross-layer evidence.

Tests:
  - Export includes accepted evidence
  - Export includes rejected evidence references
  - Export includes conflict reports
  - Export includes gap inventory
  - Export includes regulatory attention
  - Export includes layer provenance
  - Export includes evidence_origin breakdown
  - Export includes integrity metadata
  - Unresolved/unfavourable evidence not omitted
  - JSON serialisation
  - Existing 3320/3321/3323/3324/3325/3326/3327 tests continue passing
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.protocols.runtime.evidence.audit_export import AuditExportAssembler
from src.protocols.runtime.evidence.conflict_detector import (
    ConflictDetector,
    ConflictDimension,
)
from src.protocols.runtime.evidence.gap_detector import GapDetector, GapCategory, GapSeverity
from src.protocols.runtime.evidence.idempotency import EnterpriseIdempotencyLayer
from src.protocols.runtime.evidence.regulatory_propagator import (
    DiscoveryAdvisory,
    RegulatoryAttentionPropagator,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TS = "2026-05-10T12:00:00.123456789Z"
_UUID = "00000000-0000-4000-8000-000000000001"


def _make_envelope(**overrides: Any) -> dict[str, Any]:
    """Return a valid evidence envelope dict."""
    base: dict[str, Any] = {
        "evidence_id": _UUID,
        "receipt_id": "00000000-0000-4000-8000-000000000002",
        "layer_id": "local:device-abc",
        "sequence_number": 1,
        "timestamp": _TS,
        "reference_time_source": "ntp",
        "evidence_origin": "system_observed",
        "evidence_type": "decision",
        "action_hash": "ab" * 32,
        "policy_version": "v2.1.0",
        "policy_hash": "ef" * 32,
        "regulatory_attention": False,
        "regulatory_domains": [],
        "data_class": [],
        "jurisdiction": [],
        "sync_status": "local",
        "integrity_hash": "cd" * 32,
        "previous_evidence_hash": "",
        "signature": None,
        "layer_payload": None,
    }
    base.update(overrides)
    return base


def _make_accepted_envelope(
    eid_suffix: str,
    layer: str = "local:device-abc",
    etype: str = "decision",
    origin: str = "system_observed",
    status: str = "local",
    **overrides: Any,
) -> dict[str, Any]:
    """Return an accepted evidence envelope."""
    eid = f"00000000-0000-4000-8000-{eid_suffix:012d}"
    return _make_envelope(
        evidence_id=eid,
        layer_id=layer,
        evidence_type=etype,
        evidence_origin=origin,
        sync_status=status,
        integrity_hash=f"cd{eid_suffix:064d}"[:64] or "cd" * 32,
        receipt_id=f"00000000-0000-4000-8000-{eid_suffix + 1000:012d}",
        **overrides,
    )


def _make_envelope_with_regulatory(
    eid_suffix: int,
    domains: list[str] | None = None,
    layer: str = "local:device-abc",
    advisory_only: bool | None = None,
) -> dict[str, Any]:
    """Return an evidence envelope with regulatory_attention=True."""
    env = _make_accepted_envelope(eid_suffix, layer=layer)
    env["regulatory_attention"] = True
    env["regulatory_domains"] = domains or ["HIPAA"]
    env["jurisdiction"] = ["US"]
    if advisory_only is not None:
        lp = env.get("layer_payload") or {}
        if not isinstance(lp, dict):
            lp = {}
        lp["advisory_only"] = advisory_only
        env["layer_payload"] = lp
    return env


# ===========================================================================
# 1. Export includes accepted evidence
# ===========================================================================


class TestAcceptedEvidence:
    """Accepted evidence must appear in the export."""

    def test_all_evidence_included(self):
        """All evidence in the input list appears as accepted_evidence."""
        envs = [
            _make_accepted_envelope(1),
            _make_accepted_envelope(2),
            _make_accepted_envelope(3),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        assert len(export.accepted_evidence) == 3
        eids = {e["evidence_id"] for e in export.accepted_evidence}
        assert eids == {
            "00000000-0000-4000-8000-000000000001",
            "00000000-0000-4000-8000-000000000002",
            "00000000-0000-4000-8000-000000000003",
        }

    def test_empty_evidence_list(self):
        """Empty evidence list produces empty accepted_evidence."""
        assembler = AuditExportAssembler()
        export = assembler.assemble([])
        assert export.accepted_evidence == []
        assert export.evidence_inventory["total_count"] == 0


# ===========================================================================
# 2. Export includes rejected evidence references
# ===========================================================================


class TestRejectedEvidenceReferences:
    """Rejected / permanent_failure evidence must appear in export."""

    def test_permanent_failure_included(self):
        """Evidence with sync_status=permanent_failure is in rejected_references."""
        envs = [
            _make_accepted_envelope(1),
            _make_accepted_envelope(
                2, status="permanent_failure",
                layer_payload={"failure_reason": "max retries exceeded"},
            ),
            _make_accepted_envelope(3),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        assert len(export.rejected_evidence_references) >= 1
        rejected_eids = {r["evidence_id"] for r in export.rejected_evidence_references}
        assert "00000000-0000-4000-8000-000000000002" in rejected_eids

    def test_integrity_check_failure_included(self):
        """integrity_check_failure evidence type appears in rejected."""
        envs = [
            _make_accepted_envelope(1),
            _make_accepted_envelope(2, etype="integrity_check_failure"),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        assert len(export.rejected_evidence_references) >= 1

    def test_no_rejected(self):
        """No permanent_failure evidence means empty rejected section."""
        envs = [_make_accepted_envelope(1), _make_accepted_envelope(2)]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)
        assert export.rejected_evidence_references == []


# ===========================================================================
# 3. Export includes conflict reports
# ===========================================================================


class TestConflictReports:
    """Conflict reports must appear in export, including unresolved."""

    def test_conflict_reports_included(self):
        """All conflict reports (resolved + unresolved) appear in export."""
        detector = ConflictDetector(detection_layer="enterprise:tenant-1")

        # Feed conflicting evidence
        env_a = _make_accepted_envelope(1, layer="local:device-abc", status="local")
        env_b = _make_accepted_envelope(2, layer="enterprise:tenant-1", status="enterprise_reconciled")
        env_a["action_hash"] = "aa" * 32
        env_b["action_hash"] = "aa" * 32
        env_a["evidence_origin"] = "system_observed"
        env_b["evidence_origin"] = "model_derived"

        detector.observe_evidence(env_a)
        conflicts = detector.observe_evidence(env_b)

        assert len(conflicts) >= 1  # evidence_origin_dispute

        assembler = AuditExportAssembler(conflict_detector=detector)
        export = assembler.assemble([env_a, env_b])

        assert len(export.conflict_reports) >= 1
        report = export.conflict_reports[0]
        assert "conflict_id" in report
        assert report["resolution_status"] in ("detected", "unresolved")

    def test_no_conflict_detector(self):
        """No conflict reports when detector not provided."""
        envs = [_make_accepted_envelope(1)]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)
        assert export.conflict_reports == []


# ===========================================================================
# 4. Export includes gap inventory
# ===========================================================================


class TestGapInventory:
    """Gap investigations must appear in export, including open."""

    def test_gap_inventory_included(self):
        """All open and closed gap investigations appear in export."""
        detector = GapDetector()

        # Create a gap via sequence gap detection
        env1 = _make_accepted_envelope(1, layer="local:device-abc")
        env1["sequence_number"] = 1
        env1["timestamp"] = "2026-05-10T12:00:00.000000Z"

        env2 = _make_accepted_envelope(2, layer="local:device-abc")
        env2["sequence_number"] = 5  # Gap: 2, 3, 4
        env2["timestamp"] = "2026-05-10T12:01:00.000000Z"

        detector.observe_evidence(env1)
        gaps = detector.observe_evidence(env2)

        assert len(gaps) >= 1  # sequence_gap detected

        assembler = AuditExportAssembler(gap_detector=detector)
        export = assembler.assemble([env1, env2])

        assert len(export.gap_inventory) >= 1
        assert any(g["category"] == "sequence_gap" for g in export.gap_inventory)

    def test_no_gap_detector(self):
        """No gap inventory when detector not provided."""
        assembler = AuditExportAssembler()
        export = assembler.assemble([])
        assert export.gap_inventory == []


# ===========================================================================
# 5. Export includes regulatory attention
# ===========================================================================


class TestRegulatoryAttentionFlags:
    """Regulatory attention must appear in export."""

    def test_regulatory_attention_included(self):
        """Evidence with regulatory_attention=True appears in flags."""
        envs = [
            _make_envelope_with_regulatory(1, domains=["HIPAA"]),
            _make_accepted_envelope(2),  # No regulatory attention
            _make_envelope_with_regulatory(3, domains=["GDPR"], layer="enterprise:tenant-1"),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        assert len(export.regulatory_attention_flags) >= 2
        flagged = [f for f in export.regulatory_attention_flags
                   if f.get("evidence_id") != "<regulatory_propagator_state>"]
        assert len(flagged) == 2

    def test_advisory_only_preserved(self):
        """advisory_only state preserved when present in layer_payload."""
        env = _make_envelope_with_regulatory(1, advisory_only=True)
        assembler = AuditExportAssembler()
        export = assembler.assemble([env])

        flagged = [f for f in export.regulatory_attention_flags
                   if f.get("advisory_only") is not None]
        assert len(flagged) >= 1
        assert flagged[0]["advisory_only"] is True

    def test_propagator_state_included(self):
        """When propagator provided, its state appears in flags."""
        propagator = RegulatoryAttentionPropagator()
        advisory = DiscoveryAdvisory(
            discovery_id="disc-001",
            triggered_domains=("GDPR",),
            confidence="high",
        )
        propagator.ingest_advisory(advisory)

        envs = [_make_envelope_with_regulatory(1)]
        assembler = AuditExportAssembler(regulatory_propagator=propagator)
        export = assembler.assemble(envs)

        state_entries = [f for f in export.regulatory_attention_flags
                         if f.get("evidence_id") == "<regulatory_propagator_state>"]
        assert len(state_entries) == 1
        assert state_entries[0]["propagator_state"]["discovery_state"] == "regulated_attention"

    def test_no_regulatory_attention(self):
        """No regulatory attention flags when no evidence has it."""
        envs = [_make_accepted_envelope(1)]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        non_state = [f for f in export.regulatory_attention_flags
                     if f.get("evidence_id") != "<regulatory_propagator_state>"]
        assert len(non_state) == 0


# ===========================================================================
# 6. Export includes layer provenance
# ===========================================================================


class TestLayerProvenance:
    """Layer provenance must appear with per-layer views preserved."""

    def test_layer_provenance_preserved(self):
        """Local, LAN, Enterprise layers each appear separately."""
        envs = [
            _make_accepted_envelope(1, layer="local:device-abc"),
            _make_accepted_envelope(2, layer="local:device-abc"),
            _make_accepted_envelope(3, layer="lan:site-xyz"),
            _make_accepted_envelope(4, layer="enterprise:tenant-1"),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        pl = export.layer_provenance["per_layer"]
        assert "local" in pl
        assert "lan" in pl
        assert "enterprise" in pl
        assert pl["local"]["evidence_count"] == 2
        assert pl["lan"]["evidence_count"] == 1
        assert pl["enterprise"]["evidence_count"] == 1

    def test_layer_provenance_note_present(self):
        """Layer provenance includes disclaimer about not collapsing views."""
        assembler = AuditExportAssembler()
        export = assembler.assemble([])
        note = export.layer_provenance.get("note", "")
        assert "Layer views are preserved separately" in note
        assert "Do not collapse" in note


# ===========================================================================
# 7. Export includes evidence_origin breakdown
# ===========================================================================


class TestEvidenceOriginBreakdown:
    """Evidence origin breakdown must appear in export."""

    def test_origin_breakdown_included(self):
        """Origin breakdown shows counts per origin per layer."""
        envs = [
            _make_accepted_envelope(1, layer="local:device-abc", origin="system_observed"),
            _make_accepted_envelope(2, layer="local:device-abc", origin="human_attested"),
            _make_accepted_envelope(3, layer="lan:site-xyz", origin="system_observed"),
            _make_accepted_envelope(4, layer="enterprise:tenant-1", origin="model_derived"),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        ob = export.evidence_origin_breakdown
        assert "per_layer" in ob
        assert "total_breakdown" in ob

        total = ob["total_breakdown"]
        assert total.get("system_observed", 0) == 2
        assert total.get("human_attested", 0) == 1
        assert total.get("model_derived", 0) == 1


# ===========================================================================
# 8. Export includes integrity metadata
# ===========================================================================


class TestIntegrityMetadata:
    """Integrity metadata must appear in export."""

    def test_hash_chain_issues_included(self):
        """Evidence with integrity issues appear in integrity_metadata."""
        envs = [
            _make_accepted_envelope(1),
            _make_accepted_envelope(2, etype="integrity_check_failure"),
            _make_accepted_envelope(3),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        im = export.integrity_metadata
        assert im["hash_chain_issue_count"] >= 1

    def test_idempotency_audit_included(self):
        """Idempotency duplicate attempts appear when layer provided."""
        idempotency = EnterpriseIdempotencyLayer()
        idempotency.log_duplicate_attempt("dup-eid-1", {"integrity_hash": "aa"})
        idempotency.log_duplicate_attempt("dup-eid-2", {"integrity_hash": "bb"})

        assembler = AuditExportAssembler(idempotency_layer=idempotency)
        export = assembler.assemble([])

        dedup = export.integrity_metadata["idempotency"]
        assert len(dedup["duplicate_attempts"]) == 2

    def test_clock_skew_disputes_counted(self):
        """Clock skew dispute count in integrity metadata."""
        envs = [
            _make_accepted_envelope(1, etype="clock_skew_dispute"),
            _make_accepted_envelope(2, etype="clock_skew_dispute"),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        assert export.integrity_metadata["clock_skew_dispute_count"] == 2


# ===========================================================================
# 9. Unresolved/unfavourable evidence is not omitted
# ===========================================================================


class TestUnresolvedEvidencePreserved:
    """Unfavourable, unresolved, stale, conflicted evidence must appear."""

    def test_stale_evidence_included(self):
        """Evidence with stale sync_status appears in accepted_evidence."""
        envs = [
            _make_accepted_envelope(1, status="local"),
            _make_accepted_envelope(2, status="enterprise_reconciled"),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        assert len(export.accepted_evidence) == 2

    def test_unresolved_conflicts_included(self):
        """Unresolved conflicts appear (not filtered to resolved only)."""
        detector = ConflictDetector()
        env_a = _make_accepted_envelope(1, layer="local:device-abc", status="local")
        env_b = _make_accepted_envelope(2, layer="enterprise:tenant-1", status="enterprise_reconciled")
        env_a["action_hash"] = "aa" * 32
        env_b["action_hash"] = "aa" * 32
        env_a["evidence_origin"] = "human_attested"
        env_b["evidence_origin"] = "model_derived"

        detector.observe_evidence(env_a)
        detector.observe_evidence(env_b)

        # Do NOT resolve — leave as detected/unresolved

        assembler = AuditExportAssembler(conflict_detector=detector)
        export = assembler.assemble([env_a, env_b])

        unresolved = [
            r for r in export.conflict_reports
            if r["resolution_status"] in ("detected", "unresolved")
        ]
        assert len(unresolved) >= 1, "unresolved conflicts must appear"

    def test_regulatory_unreachable_included(self):
        """regulatory_classification=unavailable still produces evidence."""
        envs = [_make_envelope_with_regulatory(1)]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)
        assert len(export.regulatory_attention_flags) >= 1


# ===========================================================================
# 10. JSON serialisation
# ===========================================================================


class TestJsonSerialisation:
    """AuditExport must be fully JSON-serialisable."""

    def test_export_serialises_to_json(self):
        """Full export round-trips through json.dumps/loads without error."""
        detector = ConflictDetector()
        gap_detector = GapDetector()
        idempotency = EnterpriseIdempotencyLayer()
        propagator = RegulatoryAttentionPropagator()

        envs = [
            _make_accepted_envelope(1, layer="local:device-abc"),
            _make_accepted_envelope(2, layer="lan:site-xyz"),
            _make_envelope_with_regulatory(3, layer="enterprise:tenant-1"),
        ]

        assembler = AuditExportAssembler(
            conflict_detector=detector,
            gap_detector=gap_detector,
            regulatory_propagator=propagator,
            idempotency_layer=idempotency,
        )
        export = assembler.assemble(envs)

        # Serialise to JSON
        json_str = json.dumps(export.to_dict(), default=str)
        assert isinstance(json_str, str)
        assert len(json_str) > 0

        # Deserialise back
        obj = json.loads(json_str)
        assert isinstance(obj, dict)
        assert obj["metadata"]["total_evidence_count"] == 3
        assert len(obj["accepted_evidence"]) == 3

    def test_json_handles_none_values(self):
        """None values do not break JSON serialisation."""
        env = _make_accepted_envelope(1)
        env["policy_version"] = None
        env["signature"] = None

        assembler = AuditExportAssembler()
        export = assembler.assemble([env])
        json_str = json.dumps(export.to_dict(), default=str)
        obj = json.loads(json_str)
        assert obj["metadata"]["total_evidence_count"] == 1

    def test_json_handles_empty_export(self):
        """Empty export serialises to valid JSON."""
        assembler = AuditExportAssembler()
        export = assembler.assemble([])
        json_str = json.dumps(export.to_dict(), default=str)
        obj = json.loads(json_str)
        assert obj["metadata"]["total_evidence_count"] == 0
        assert obj["accepted_evidence"] == []


# ===========================================================================
# 11. Metadata and disclaimer
# ===========================================================================


class TestExportMetadata:
    """Export must have metadata and disclaimer."""

    def test_metadata_present(self):
        """Export metadata includes time, count, version."""
        envs = [_make_accepted_envelope(1)]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs, audit_window_start="2026-05-01T00:00:00Z")

        meta = export.metadata
        assert meta["total_evidence_count"] == 1
        assert meta["audit_window_start"] == "2026-05-01T00:00:00Z"
        assert meta["assembler_version"] == "1.0.0"

    def test_disclaimer_present(self):
        """Export carries disclaimer about not being compliance certification."""
        assembler = AuditExportAssembler()
        export = assembler.assemble([])
        assert "does not constitute legal certification" in export.disclaimer


# ===========================================================================
# 12. Evidence inventory details
# ===========================================================================


class TestEvidenceInventory:
    """Evidence inventory provides per-layer, per-type, per-status counts."""

    def test_inventory_counts(self):
        """Inventory reflects correct per-layer and per-type counts."""
        envs = [
            _make_accepted_envelope(1, layer="local:device-abc", etype="decision"),
            _make_accepted_envelope(2, layer="local:device-abc", etype="decision"),
            _make_accepted_envelope(3, layer="lan:site-xyz", etype="conflict_report"),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        inv = export.evidence_inventory
        assert inv["total_count"] == 3
        assert inv["per_layer"].get("local:device-abc") == 2
        assert inv["per_layer"].get("lan:site-xyz") == 1
        assert inv["per_type"].get("decision") == 2
        assert inv["per_type"].get("conflict_report") == 1


# ===========================================================================
# 13. Sync history
# ===========================================================================


class TestSyncHistory:
    """Sync history from acknowledgements and evidence sync status."""

    def test_acknowledgements_included(self):
        """Batch acknowledgements appear in sync_history."""
        acks = [
            {
                "batch_id": "batch-001",
                "enterprise_received_at": "2026-05-10T12:00:00Z",
                "status": "accepted",
                "accepted_evidence_ids": ["eid-1", "eid-2"],
                "rejected_evidence_ids": [],
                "next_expected_sequence": 3,
            }
        ]
        envs = [_make_accepted_envelope(1)]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs, sync_acknowledgements=acks)

        ack_entries = [h for h in export.sync_history
                       if h.get("source") == "batch_acknowledgement"]
        assert len(ack_entries) == 1
        assert ack_entries[0]["batch_id"] == "batch-001"

    def test_sync_status_summary_included(self):
        """Per-layer sync status summary appears in sync_history."""
        envs = [
            _make_accepted_envelope(1, layer="local:device-abc", status="local"),
            _make_accepted_envelope(2, layer="local:device-abc", status="relayed_to_lan"),
            _make_accepted_envelope(3, layer="enterprise:tenant-1", status="enterprise_reconciled"),
        ]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)

        summaries = [h for h in export.sync_history
                     if h.get("source") == "evidence_sync_status_summary"]
        assert len(summaries) == 1
        summary = summaries[0]["per_layer"]
        assert "local:device-abc" in summary
        assert "enterprise:tenant-1" in summary


# ===========================================================================
# 14. Integrity metadata — idempotency
# ===========================================================================


class TestIntegrityIdempotency:
    """Idempotency audit signals appear when layer is provided."""

    def test_no_idempotency_when_not_provided(self):
        """Empty idempotency section when no layer provided."""
        envs = [_make_accepted_envelope(1)]
        assembler = AuditExportAssembler()
        export = assembler.assemble(envs)
        dedup = export.integrity_metadata["idempotency"]
        assert dedup["duplicate_attempts"] == []
        assert dedup["evidence_id_count"] == 0

    def test_empty_hash_counted(self):
        """Evidence with empty integrity_hash counted."""
        env1 = _make_accepted_envelope(1)
        env2 = _make_accepted_envelope(2)
        env2["integrity_hash"] = ""

        assembler = AuditExportAssembler()
        export = assembler.assemble([env1, env2])

        assert export.integrity_metadata["empty_hash_count"] == 1
