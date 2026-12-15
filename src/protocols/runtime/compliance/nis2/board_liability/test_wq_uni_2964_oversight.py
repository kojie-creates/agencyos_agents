"""Tests for WQ-UNI-2964 — BoardOversightEngine (Art 20 evidenceable obligations)."""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.nis2.board_liability._411_oversight import (
    BoardMemberAttestation,
    BoardOversightEngine,
    BoardOversightObligation,
)


class TestBoardMemberAttestation:
    def test_record_attestation_returns_immutable_record(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        attestation = engine.record_board_attestation(
            board_member_id="bm-001",
            governing_body_id="gb-001",
            obligation="art20_risk_acceptance",
            acknowledgment_text="I accept the ICT risk framework.",
            consequence_acknowledged=True,
        )
        assert isinstance(attestation, BoardMemberAttestation)
        assert attestation.board_member_id == "bm-001"
        assert attestation.governing_body_id == "gb-001"
        assert attestation.obligation == "art20_risk_acceptance"
        assert attestation.consequence_acknowledged is True

    def test_attestation_has_unique_id(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        a1 = engine.record_board_attestation(
            board_member_id="bm-001",
            governing_body_id="gb-001",
            obligation="art20_risk_acceptance",
            acknowledgment_text="Acknowledged.",
            consequence_acknowledged=True,
        )
        a2 = engine.record_board_attestation(
            board_member_id="bm-002",
            governing_body_id="gb-001",
            obligation="art20_oversight_duty",
            acknowledgment_text="Acknowledged.",
            consequence_acknowledged=False,
        )
        assert a1.attestation_id != a2.attestation_id

    def test_attestation_has_iso8601_timestamp(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        attestation = engine.record_board_attestation(
            board_member_id="bm-001",
            governing_body_id="gb-001",
            obligation="art20_risk_acceptance",
            acknowledgment_text="OK",
            consequence_acknowledged=True,
        )
        assert "T" in attestation.attested_at
        assert attestation.attested_at.endswith("+00:00") or attestation.attested_at.endswith("Z")

    def test_attestations_are_stored_and_retrievable(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        engine.record_board_attestation(
            board_member_id="bm-001",
            governing_body_id="gb-001",
            obligation="art20_risk_acceptance",
            acknowledgment_text="Accepted.",
            consequence_acknowledged=True,
        )
        engine.record_board_attestation(
            board_member_id="bm-002",
            governing_body_id="gb-001",
            obligation="art20_oversight_duty",
            acknowledgment_text="Noted.",
            consequence_acknowledged=True,
        )
        attestations = engine.get_attestations()
        assert len(attestations) == 2


class TestBoardOversightObligations:
    def test_get_obligations_returns_all_art20_obligations(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        obligations = engine.get_obligations()
        article_refs = {o.article_ref for o in obligations}
        assert "art20_1" in article_refs
        assert "art20_2" in article_refs
        assert "art20_3" in article_refs
        assert "art20_4" in article_refs

    def test_obligation_without_attestation_is_pending(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        obligations = engine.get_obligations()
        for o in obligations:
            assert o.compliance_status in ("PENDING", "EVIDENCEABLE")
            assert o.attestation is None

    def test_obligation_with_attestation_is_compliant(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        engine.record_board_attestation(
            board_member_id="bm-001",
            governing_body_id="gb-001",
            obligation="art20_1",
            acknowledgment_text="ICT risk framework adopted.",
            consequence_acknowledged=True,
        )
        obligations = engine.get_obligations()
        art20_1 = next(o for o in obligations if o.article_ref == "art20_1")
        assert art20_1.compliance_status == "COMPLIANT"
        assert art20_1.attestation is not None

    def test_open_evidenceable_count_decreases_after_attestation(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        before = engine.open_evidenceable_count()
        engine.record_board_attestation(
            board_member_id="bm-001",
            governing_body_id="gb-001",
            obligation="art20_1",
            acknowledgment_text="Framework adopted.",
            consequence_acknowledged=True,
        )
        after = engine.open_evidenceable_count()
        assert after == before - 1

    def test_obligations_are_evidenceable_not_runtime_gates(self):
        engine = BoardOversightEngine(entity_id="ent-001")
        for obligation in engine.get_obligations():
            assert obligation.compliance_status != "BLOCKED"
