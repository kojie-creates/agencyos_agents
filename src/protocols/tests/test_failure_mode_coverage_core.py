"""
Tests for Failure Mode Coverage Core — WQ-UNI-3359, WQ-UNI-3368, WQ-UNI-3369, WQ-UNI-3374.

Covers:
- Ingestion verification states and enforcement
- Generation/prompt provenance
- Auditor export provenance/ingestion/uncertainty/limitation sections
- Uncertainty states on evidence envelope
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pytest

from src.protocols.runtime.decision_artifact.claim_provenance import (
    ClaimOrigin,
    ClaimSupportStatus,
    GenerationProvenanceCategory,
    INGESTION_GATE_PASSING,
    INGESTION_GATE_BLOCKING,
    is_long_form_source_backed,
    make_claim_record,
    resolve_ingestion_gate,
)

# ---------------------------------------------------------------------------
# WQ-UNI-3374 — Ingestion Verification Gate
# ---------------------------------------------------------------------------


class TestIngestionVerificationState:
    """IngestionVerificationState enum has required values."""

    def test_enum_values_present(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import IngestionVerificationState

        assert IngestionVerificationState.not_ingested.value == "not_ingested"
        assert IngestionVerificationState.partially_ingested.value == "partially_ingested"
        assert IngestionVerificationState.checkpointed.value == "checkpointed"
        assert IngestionVerificationState.human_adjudicated.value == "human_adjudicated"
        assert IngestionVerificationState.verified.value == "verified"
        assert IngestionVerificationState.stale.value == "stale"
        assert IngestionVerificationState.invalid.value == "invalid"

    def test_default_is_not_ingested(self) -> None:
        """New envelope defaults to not_ingested — model self-attestation
        is never accepted as ingestion proof without independent gate."""
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-001",
            receipt_id="r-001",
            layer_id="local:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
        )
        assert env.ingestion_verification == "not_ingested"

    def test_explicit_ingestion_verification(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-002",
            receipt_id="r-002",
            layer_id="enterprise:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
            ingestion_verification="human_adjudicated",
        )
        assert env.ingestion_verification == "human_adjudicated"

    def test_ingestion_verification_in_to_dict(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-003",
            receipt_id="r-003",
            layer_id="local:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
            ingestion_verification="partially_ingested",
        )
        d = env.to_dict()
        assert d["ingestion_verification"] == "partially_ingested"

    def test_ingestion_verification_in_shared_fields(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import is_shared_field

        assert is_shared_field("ingestion_verification")

    def test_claim_provenance_with_ingestion_verified(self) -> None:
        """make_claim_record accepts ingestion_verified and ref."""
        from src.protocols.runtime.decision_artifact.claim_provenance import (
            ClaimOrigin,
            make_claim_record,
        )

        record = make_claim_record(
            decision_id="dec-001",
            claim_text="Source material was ingested and verified.",
            origin=ClaimOrigin.evidence,
            ingestion_verified=True,
            ingestion_verification_ref="ingest-ev-001",
        )
        assert record.ingestion_verified is True
        assert record.ingestion_verification_ref == "ingest-ev-001"

    def test_claim_provenance_default_ingestion_not_verified(self) -> None:
        """Default is ingestion not verified — must opt in via independent gate."""
        from src.protocols.runtime.decision_artifact.claim_provenance import (
            ClaimOrigin,
            make_claim_record,
        )

        record = make_claim_record(
            decision_id="dec-002",
            claim_text="This claim has no ingestion gate.",
            origin=ClaimOrigin.model_derived,
        )
        assert record.ingestion_verified is False
        assert record.ingestion_verification_ref is None

    def test_canonical_json_includes_ingestion_fields(self) -> None:
        from src.protocols.runtime.decision_artifact.claim_provenance import (
            ClaimOrigin,
            make_claim_record,
        )

        record = make_claim_record(
            decision_id="dec-003",
            claim_text="Ingestion in canonical JSON.",
            origin=ClaimOrigin.evidence,
            ingestion_verified=True,
            ingestion_verification_ref="ingest-ev-002",
        )
        payload = json.loads(record.canonical_json())
        assert payload["ingestion_verified"] is True
        assert payload["ingestion_verification_ref"] == "ingest-ev-002"


# ---------------------------------------------------------------------------
# WQ-UNI-3359 — Prompt and Generation Provenance
# ---------------------------------------------------------------------------


class TestGenerationProvenanceCategory:
    """GenerationProvenanceCategory covers all required provenance states."""

    def test_enum_values_present(self) -> None:
        from src.protocols.runtime.decision_artifact.claim_provenance import GenerationProvenanceCategory

        assert GenerationProvenanceCategory.human_authored.value == "human_authored"
        assert GenerationProvenanceCategory.model_assisted.value == "model_assisted"
        assert GenerationProvenanceCategory.model_generated.value == "model_generated"
        assert GenerationProvenanceCategory.source_backed.value == "source_backed"
        assert GenerationProvenanceCategory.unsupported.value == "unsupported"
        assert GenerationProvenanceCategory.disputed.value == "disputed"
        assert GenerationProvenanceCategory.unknown.value == "unknown"

    def test_prompt_provenance_record_human(self) -> None:
        """Human-authored content has human_authored category."""
        from src.protocols.runtime.decision_artifact.claim_provenance import (
            GenerationProvenanceCategory,
            PromptProvenanceRecord,
        )

        record = PromptProvenanceRecord(
            prompt_id="p-001",
            prompt_text_hash="abc123",
            model_id=None,
            generation_category=GenerationProvenanceCategory.human_authored,
            ingestion_verified=True,
            ingestion_verification_ref="ingest-ev-003",
        )
        assert record.generation_category == GenerationProvenanceCategory.human_authored
        assert record.model_id is None
        assert record.ingestion_verified is True

    def test_prompt_provenance_record_model_generated(self) -> None:
        """Model-generated content tracks model_id and ingestion state."""
        from src.protocols.runtime.decision_artifact.claim_provenance import (
            GenerationProvenanceCategory,
            PromptProvenanceRecord,
        )

        record = PromptProvenanceRecord(
            prompt_id="p-002",
            prompt_text_hash="def456",
            model_id="claude-opus-4-7",
            generation_category=GenerationProvenanceCategory.model_generated,
            ingestion_verified=False,  # No independent ingestion gate
            ingestion_verification_ref=None,
        )
        assert record.model_id == "claude-opus-4-7"
        assert record.ingestion_verified is False

    def test_prompt_provenance_with_parent_chain(self) -> None:
        """Chained generations track parent prompt."""
        from src.protocols.runtime.decision_artifact.claim_provenance import (
            GenerationProvenanceCategory,
            PromptProvenanceRecord,
        )

        child = PromptProvenanceRecord(
            prompt_id="p-003",
            prompt_text_hash="ghi789",
            model_id="claude-sonnet-4-6",
            generation_category=GenerationProvenanceCategory.model_assisted,
            ingestion_verified=True,
            ingestion_verification_ref="ingest-ev-004",
            parent_prompt_id="p-002",
        )
        assert child.parent_prompt_id == "p-002"

    def test_claim_provenance_with_generation_provenance(self) -> None:
        """ClaimProvenanceRecord accepts generation_provenance."""
        from src.protocols.runtime.decision_artifact.claim_provenance import (
            ClaimOrigin,
            GenerationProvenanceCategory,
            make_claim_record,
        )

        record = make_claim_record(
            decision_id="dec-004",
            claim_text="Model-generated claim with provenance.",
            origin=ClaimOrigin.model_derived,
            generation_provenance=GenerationProvenanceCategory.model_generated,
        )
        assert record.generation_provenance == GenerationProvenanceCategory.model_generated

    def test_canonical_json_includes_generation_provenance(self) -> None:
        from src.protocols.runtime.decision_artifact.claim_provenance import (
            ClaimOrigin,
            GenerationProvenanceCategory,
            make_claim_record,
        )

        record = make_claim_record(
            decision_id="dec-005",
            claim_text="Provenance in JSON.",
            origin=ClaimOrigin.human_attested,
            generation_provenance=GenerationProvenanceCategory.human_authored,
        )
        payload = json.loads(record.canonical_json())
        assert payload["generation_provenance"] == "human_authored"


# ---------------------------------------------------------------------------
# WQ-UNI-3369 — Uncertainty UX Standard
# ---------------------------------------------------------------------------


class TestUncertaintyState:
    """UncertaintyState enum covers all required uncertainty states."""

    def test_enum_values_present(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import UncertaintyState

        assert UncertaintyState.unknown.value == "unknown"
        assert UncertaintyState.disputed.value == "disputed"
        assert UncertaintyState.stale.value == "stale"
        assert UncertaintyState.degraded.value == "degraded"
        assert UncertaintyState.partial.value == "partial"
        assert UncertaintyState.superseded.value == "superseded"
        assert UncertaintyState.corrected.value == "corrected"

    def test_default_is_unknown(self) -> None:
        """New envelope defaults to unknown uncertainty — never silently green."""
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-010",
            receipt_id="r-010",
            layer_id="local:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
        )
        assert env.uncertainty_state == "unknown"

    def test_explicit_uncertainty(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-011",
            receipt_id="r-011",
            layer_id="enterprise:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
            uncertainty_state="disputed",
        )
        assert env.uncertainty_state == "disputed"

    def test_uncertainty_in_to_dict(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-012",
            receipt_id="r-012",
            layer_id="lan:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
            uncertainty_state="stale",
        )
        d = env.to_dict()
        assert d["uncertainty_state"] == "stale"

    def test_uncertainty_in_shared_fields(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import is_shared_field

        assert is_shared_field("uncertainty_state")


# ---------------------------------------------------------------------------
# WQ-UNI-3368 — Independent Auditor Evidence Export
# ---------------------------------------------------------------------------


class TestAuditExportNewSections:
    """AuditExport has 4 new sections for independent auditor review."""

    def test_audit_export_has_new_sections(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExport

        export = AuditExport(
            metadata={},
            evidence_inventory={},
            accepted_evidence=[],
            rejected_evidence_references=[],
            conflict_reports=[],
            gap_inventory=[],
            regulatory_attention_flags=[],
            sync_history=[],
            layer_provenance={},
            evidence_origin_breakdown={},
            integrity_metadata={},
            disclaimer="",
        )
        assert hasattr(export, "provenance_status")
        assert hasattr(export, "ingestion_verification")
        assert hasattr(export, "uncertainty_status")
        assert hasattr(export, "limitations")

    def test_audit_export_to_dict_includes_new_sections(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExport

        export = AuditExport(
            metadata={},
            evidence_inventory={},
            accepted_evidence=[],
            rejected_evidence_references=[],
            conflict_reports=[],
            gap_inventory=[],
            regulatory_attention_flags=[],
            sync_history=[],
            layer_provenance={},
            evidence_origin_breakdown={},
            integrity_metadata={},
            disclaimer="",
            provenance_status=[{"evidence_id": "e-001", "evidence_origin": "unknown"}],
            ingestion_verification=[{"evidence_id": "e-001", "ingestion_verification": "not_ingested"}],
            uncertainty_status=[{"evidence_id": "e-001", "uncertainty_state": "unknown"}],
            limitations=[{"category": "test", "evidence_count": 1, "detail": "Test limit."}],
        )
        d = export.to_dict()
        assert "provenance_status" in d
        assert "ingestion_verification" in d
        assert "uncertainty_status" in d
        assert "limitations" in d
        assert d["provenance_status"][0]["evidence_origin"] == "unknown"
        assert d["ingestion_verification"][0]["ingestion_verification"] == "not_ingested"
        assert d["uncertainty_status"][0]["uncertainty_state"] == "unknown"
        assert d["limitations"][0]["category"] == "test"


class TestAuditExportAssemblerSections:
    """AuditExportAssembler builds new provenance/ingestion/uncertainty/limitation sections."""

    def test_provenance_status_includes_generation_provenance(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-020",
                "layer_id": "local:device-a",
                "evidence_origin": "model_derived",
                "generation_provenance": "model_generated",
                "sync_status": "local",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "abc",
                "previous_evidence_hash": "",
            }
        ]
        export = assembler.assemble(evidence)
        assert len(export.provenance_status) == 1
        ps = export.provenance_status[0]
        assert ps["evidence_id"] == "e-020"
        assert ps["evidence_origin"] == "model_derived"
        assert ps["generation_provenance"] == "model_generated"

    def test_ingestion_verification_section(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-021",
                "layer_id": "enterprise:tenant-a",
                "evidence_origin": "human_attested",
                "ingestion_verification": "human_adjudicated",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "def",
                "previous_evidence_hash": "",
                "sync_status": "enterprise_reconciled",
            }
        ]
        export = assembler.assemble(evidence)
        assert len(export.ingestion_verification) == 1
        iv = export.ingestion_verification[0]
        assert iv["evidence_id"] == "e-021"
        assert iv["ingestion_verification"] == "human_adjudicated"

    def test_uncertainty_status_section(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-022",
                "layer_id": "local:device-b",
                "evidence_origin": "disputed",
                "uncertainty_state": "disputed",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "ghi",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        assert len(export.uncertainty_status) == 1
        us = export.uncertainty_status[0]
        assert us["evidence_id"] == "e-022"
        assert us["uncertainty_state"] == "disputed"

    def test_limitations_section_counts_non_verified(self) -> None:
        """Limitations section reports non-verified ingestion as a limit."""
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-030",
                "layer_id": "local:device-a",
                "evidence_origin": "model_derived",
                "ingestion_verification": "not_ingested",
                "uncertainty_state": "unknown",
                "generation_provenance": "unknown",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "jkl",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        categories = {lim["category"] for lim in export.limitations}
        assert "ingestion_not_verified" in categories

    def test_limitations_reports_weak_origins(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-031",
                "layer_id": "local:device-a",
                "evidence_origin": "disputed",
                "ingestion_verification": "verified",
                "uncertainty_state": "unknown",
                "generation_provenance": "source_backed",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "mno",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        categories = {lim["category"] for lim in export.limitations}
        assert "weak_evidence_origin" in categories

    def test_limitations_reports_uncertain_evidence(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-032",
                "layer_id": "local:device-a",
                "evidence_origin": "system_observed",
                "ingestion_verification": "verified",
                "uncertainty_state": "degraded",
                "generation_provenance": "source_backed",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "pqr",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        categories = {lim["category"] for lim in export.limitations}
        assert "evidence_uncertainty" in categories

    def test_limitations_reports_generation_provenance_unknown(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-033",
                "layer_id": "local:device-a",
                "evidence_origin": "system_observed",
                "ingestion_verification": "verified",
                "uncertainty_state": "unknown",
                "generation_provenance": "unsupported",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "stu",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        categories = {lim["category"] for lim in export.limitations}
        assert "generation_provenance_unknown" in categories

    def test_limitations_fallback_when_clean(self) -> None:
        """Clean evidence with only unknown uncertainty gets evidence_uncertainty limit,
        not empty list. Unknown uncertainty is a meaningful limitation."""
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-040",
                "layer_id": "enterprise:tenant-a",
                "evidence_origin": "human_attested",
                "ingestion_verification": "verified",
                "uncertainty_state": "unknown",
                "generation_provenance": "human_authored",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "vwx",
                "previous_evidence_hash": "",
                "sync_status": "enterprise_reconciled",
            }
        ]
        export = assembler.assemble(evidence)
        assert len(export.limitations) > 0
        # unknown uncertainty is flagged as a limitation per WQ-UNI-3369
        categories = {lim["category"] for lim in export.limitations}
        assert "evidence_uncertainty" in categories

    def test_limitations_multiple_categories(self) -> None:
        """Evidence with multiple issues reports all relevant limitation categories."""
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-050",
                "layer_id": "local:device-a",
                "evidence_origin": "unknown",
                "ingestion_verification": "not_ingested",
                "uncertainty_state": "disputed",
                "generation_provenance": "unknown",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "yza",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        categories = {lim["category"] for lim in export.limitations}
        assert "ingestion_not_verified" in categories
        assert "evidence_uncertainty" in categories
        assert "weak_evidence_origin" in categories
        assert "generation_provenance_unknown" in categories

    def test_disclaimer_updated_with_aggregation_warning(self) -> None:
        """Disclaimer warns against aggregating per-evidence states."""
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        export = assembler.assemble([])
        assert "aggregated into a single compliant state" in export.disclaimer


# ---------------------------------------------------------------------------
# WQ-UNI-3359: generation_provenance on SharedEvidenceEnvelope
# ---------------------------------------------------------------------------


class TestGenerationProvenanceOnEnvelope:
    """SharedEvidenceEnvelope carries generation_provenance field."""

    def test_default_is_unknown(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-060",
            receipt_id="r-060",
            layer_id="local:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
        )
        assert env.generation_provenance == "unknown"

    def test_explicit_generation_provenance(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-061",
            receipt_id="r-061",
            layer_id="enterprise:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
            generation_provenance="source_backed",
        )
        assert env.generation_provenance == "source_backed"

    def test_generation_provenance_in_to_dict(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import SharedEvidenceEnvelope

        env = SharedEvidenceEnvelope(
            evidence_id="e-062",
            receipt_id="r-062",
            layer_id="lan:test",
            sequence_number=1,
            timestamp="2026-05-12T00:00:00.000000Z",
            generation_provenance="model_generated",
        )
        d = env.to_dict()
        assert d["generation_provenance"] == "model_generated"

    def test_generation_provenance_in_shared_fields(self) -> None:
        from src.protocols.runtime.evidence.shared_envelope import is_shared_field

        assert is_shared_field("generation_provenance")


# ---------------------------------------------------------------------------
# WQ-UNI-3374 — ingestion verification in evidence inventory
# ---------------------------------------------------------------------------


class TestIngestionVerificationInAuditExport:
    """AuditExport inventory includes ingestion_verification in evidence items."""

    def test_accepted_evidence_includes_ingestion_verification(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-070",
                "layer_id": "local:device-a",
                "evidence_origin": "model_derived",
                "ingestion_verification": "not_ingested",
                "uncertainty_state": "unknown",
                "generation_provenance": "model_generated",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "abc",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        assert len(export.accepted_evidence) == 1
        env = export.accepted_evidence[0]
        assert env["ingestion_verification"] == "not_ingested"
        assert env["uncertainty_state"] == "unknown"
        assert env["generation_provenance"] == "model_generated"


# ---------------------------------------------------------------------------
# WQ-UNI-3374 — Ingestion Gate Enforcement (resolve_ingestion_gate)
# ---------------------------------------------------------------------------


class TestIngestionGateFrostsets:
    """INGESTION_GATE_PASSING and INGESTION_GATE_BLOCKING contain correct states."""

    def test_gate_passing_states(self) -> None:
        assert "checkpointed" in INGESTION_GATE_PASSING
        assert "human_adjudicated" in INGESTION_GATE_PASSING
        assert "verified" in INGESTION_GATE_PASSING
        # not_ingested must NOT be in passing
        assert "not_ingested" not in INGESTION_GATE_PASSING
        # model self-attestation values must NOT be in passing
        assert "self_attested" not in INGESTION_GATE_PASSING

    def test_gate_blocking_states(self) -> None:
        assert "not_ingested" in INGESTION_GATE_BLOCKING
        assert "partially_ingested" in INGESTION_GATE_BLOCKING
        assert "stale" in INGESTION_GATE_BLOCKING
        assert "invalid" in INGESTION_GATE_BLOCKING


class TestIsLongFormSourceBacked:
    """is_long_form_source_backed identifies claims that need ingestion gate."""

    def test_evidence_with_refs_is_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.evidence, ("ref-1",)) is True

    def test_human_attested_with_refs_is_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.human_attested, ("ref-1",)) is True

    def test_system_observed_with_refs_is_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.system_observed, ("ref-1",)) is True

    def test_external_signed_with_refs_is_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.external_signed, ("ref-1",)) is True

    def test_model_derived_not_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.model_derived, ("ref-1",)) is False

    def test_inference_not_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.inference, ("ref-1",)) is False

    def test_assertion_not_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.assertion, ("ref-1",)) is False

    def test_unknown_not_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.unknown, ("ref-1",)) is False

    def test_disputed_not_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.disputed, ("ref-1",)) is False

    def test_no_refs_not_source_backed(self) -> None:
        assert is_long_form_source_backed(ClaimOrigin.evidence, ()) is False
        assert is_long_form_source_backed(ClaimOrigin.human_attested, ()) is False


class TestResolveIngestionGate:
    """resolve_ingestion_gate enforces ingestion gate on long-form source-backed claims."""

    GATE_REFS = ("ref-1", "ref-2")

    # -- Gate passing: checkpointed / human_adjudicated / verified --

    def test_checkpointed_allows_supported(self) -> None:
        result = resolve_ingestion_gate(
            "checkpointed", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported

    def test_human_adjudicated_allows_supported(self) -> None:
        result = resolve_ingestion_gate(
            "human_adjudicated", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported

    def test_verified_allows_supported(self) -> None:
        result = resolve_ingestion_gate(
            "verified", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported

    # -- Gate blocking: not_ingested / partially_ingested / stale / invalid --

    def test_not_ingested_blocks_supported(self) -> None:
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.unsupported_due_to_unverified_ingestion

    def test_partially_ingested_blocks_supported(self) -> None:
        result = resolve_ingestion_gate(
            "partially_ingested", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.unsupported_due_to_unverified_ingestion

    def test_stale_blocks_supported(self) -> None:
        result = resolve_ingestion_gate(
            "stale", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.unsupported_due_to_unverified_ingestion

    def test_invalid_blocks_supported(self) -> None:
        result = resolve_ingestion_gate(
            "invalid", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.unsupported_due_to_unverified_ingestion

    def test_unknown_ingestion_blocks_supported(self) -> None:
        """Unknown/unrecognized ingestion state also blocks."""
        result = resolve_ingestion_gate(
            "unknown", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.unsupported_due_to_unverified_ingestion

    # -- Gate does not apply to non-source-backed origins --

    def test_model_derived_not_blocked(self) -> None:
        """Ingestion gate does not apply to model_derived claims."""
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.model_derived,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported

    def test_inference_not_blocked(self) -> None:
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.inference,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported

    def test_assertion_not_blocked(self) -> None:
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.assertion,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported

    def test_unsupported_assertion_not_blocked(self) -> None:
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.unsupported_assertion,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported

    def test_discourse_derived_not_blocked(self) -> None:
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.discourse_derived,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported

    # -- Gate does not downgrade already non-supported statuses --

    def test_unsupported_unchanged(self) -> None:
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.unsupported,
        )
        assert result == ClaimSupportStatus.unsupported

    def test_unknown_support_unchanged(self) -> None:
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.unknown,
        )
        assert result == ClaimSupportStatus.unknown

    def test_partial_support_unchanged(self) -> None:
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.partial,
        )
        assert result == ClaimSupportStatus.partial

    # -- Model self-attestation is not accepted as ingestion proof --

    def test_model_self_attestation_not_accepted(self) -> None:
        """Model self-attestation (not_ingested) fails gate even with
        evidence origin and support_refs."""
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.evidence,
            self.GATE_REFS, ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.unsupported_due_to_unverified_ingestion

    # -- No support_refs means gate does not apply --

    def test_no_refs_gate_not_applied(self) -> None:
        """Claims without support_refs are not long-form source-backed."""
        result = resolve_ingestion_gate(
            "not_ingested", ClaimOrigin.evidence,
            (), ClaimSupportStatus.supported,
        )
        assert result == ClaimSupportStatus.supported


class TestHighRiskProofIngestionGate:
    """can_satisfy_high_risk_proof respects ingestion gate."""

    def test_high_risk_with_ingestion_verified_passes(self) -> None:
        record = make_claim_record(
            decision_id="dec-hr-001",
            claim_text="Verified high-risk claim.",
            origin=ClaimOrigin.evidence,
            support_status=ClaimSupportStatus.supported,
            support_refs=["ref-1"],
            ingestion_verified=True,
            ingestion_verification_ref="ingest-ev-001",
        )
        assert record.can_satisfy_high_risk_proof() is True

    def test_high_risk_without_ingestion_fails(self) -> None:
        record = make_claim_record(
            decision_id="dec-hr-002",
            claim_text="Unverified high-risk claim.",
            origin=ClaimOrigin.evidence,
            support_status=ClaimSupportStatus.supported,
            support_refs=["ref-1"],
            ingestion_verified=False,
        )
        assert record.can_satisfy_high_risk_proof() is False

    def test_high_risk_model_derived_not_affected(self) -> None:
        """Model-derived claims already blocked by HIGH_RISK_INSUFFICIENT_ORIGINS
        before ingestion gate check."""
        record = make_claim_record(
            decision_id="dec-hr-003",
            claim_text="Model-derived high-risk.",
            origin=ClaimOrigin.model_derived,
            support_status=ClaimSupportStatus.supported,
            support_refs=["ref-1"],
            ingestion_verified=False,
        )
        # Fails because origin is insufficient, not because of ingestion
        assert record.can_satisfy_high_risk_proof() is False


class TestAuditExportIngestionGateLimitation:
    """AuditExport limitation section reports ingestion gate blockages."""

    def test_ingestion_gate_blocked_limitation_reported(self) -> None:
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        # Source-backed evidence with blocked ingestion
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-100",
                "layer_id": "local:device-a",
                "evidence_origin": "evidence",
                "ingestion_verification": "not_ingested",
                "uncertainty_state": "unknown",
                "generation_provenance": "source_backed",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "aaa",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        categories = {lim["category"] for lim in export.limitations}
        assert "ingestion_gate_blocked" in categories

    def test_ingestion_gate_blocked_counts_only_source_backed(self) -> None:
        """Model-derived evidence with not_ingested should NOT count as gate blocked."""
        from src.protocols.runtime.evidence.audit_export import AuditExportAssembler

        assembler = AuditExportAssembler()
        evidence: list[dict[str, Any]] = [
            {
                "evidence_id": "e-101",
                "layer_id": "local:device-a",
                "evidence_origin": "model_derived",  # NOT source-backed
                "ingestion_verification": "not_ingested",
                "uncertainty_state": "unknown",
                "generation_provenance": "model_generated",
                "timestamp": "2026-05-12T00:00:00.000000Z",
                "evidence_type": "decision",
                "integrity_hash": "bbb",
                "previous_evidence_hash": "",
                "sync_status": "local",
            }
        ]
        export = assembler.assemble(evidence)
        categories = {lim["category"] for lim in export.limitations}
        assert "ingestion_gate_blocked" not in categories


# ---------------------------------------------------------------------------
# New ClaimSupportStatus value
# ---------------------------------------------------------------------------


class TestUnsupportedDueToUnverifiedIngestion:
    """unsupported_due_to_unverified_ingestion is a valid support status."""

    def test_status_value_exists(self) -> None:
        assert ClaimSupportStatus.unsupported_due_to_unverified_ingestion.value == (
            "unsupported_due_to_unverified_ingestion"
        )

    def test_status_is_not_supported(self) -> None:
        status = ClaimSupportStatus.unsupported_due_to_unverified_ingestion
        assert status != ClaimSupportStatus.supported

    def test_make_claim_record_accepts_new_status(self) -> None:
        record = make_claim_record(
            decision_id="dec-100",
            claim_text="Blocked by ingestion gate.",
            origin=ClaimOrigin.evidence,
            support_status=ClaimSupportStatus.unsupported_due_to_unverified_ingestion,
            support_refs=["ref-1"],
            ingestion_verified=False,
        )
        assert record.support_status == ClaimSupportStatus.unsupported_due_to_unverified_ingestion
        assert record.can_satisfy_high_risk_proof() is False
