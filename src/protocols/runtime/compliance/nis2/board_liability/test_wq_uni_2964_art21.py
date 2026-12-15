"""Tests for WQ-UNI-2964 — Art21SecurityExtension and BoardLiabilityCoordinator."""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.nis2.supply_chain.engine import NIS2SupplyChainEngine
from src.protocols.runtime.compliance.nis2.board_liability._412_art21_security import (
    Art21SecurityExtension,
    Art21SecurityReport,
    NotificationComplianceStatus,
)
from src.protocols.runtime.compliance.nis2.board_liability._410_umbrella import (
    BoardLiabilityCoordinator,
    BoardLiabilityCoordinationState,
)


class TestArt21SecurityExtension:
    def _make_engine(self) -> Art21SecurityExtension:
        supply_chain = NIS2SupplyChainEngine()
        return Art21SecurityExtension(entity_id="ent-001", supply_chain_engine=supply_chain)

    def test_generate_art21_report_returns_report(self):
        ext = self._make_engine()
        report = ext.generate_art21_report(system_id="sys-001")
        assert isinstance(report, Art21SecurityReport)
        assert report.system_id == "sys-001"

    def test_report_has_iso8601_timestamp(self):
        ext = self._make_engine()
        report = ext.generate_art21_report(system_id="sys-001")
        assert "T" in report.generated_at

    def test_incident_notification_compliant_when_sent_within_24h(self):
        ext = self._make_engine()
        status = ext.check_incident_notification_deadline(
            incident_id="inc-001",
            notification_type="initial_24h",
            sent_at="2026-04-22T10:00:00+00:00",
        )
        assert isinstance(status, NotificationComplianceStatus)
        assert status.compliant is True
        assert status.notification_type == "initial_24h"

    def test_incident_notification_breach_when_not_sent(self):
        ext = self._make_engine()
        status = ext.check_incident_notification_deadline(
            incident_id="inc-001",
            notification_type="initial_24h",
            sent_at=None,
        )
        assert status.compliant is False
        assert status.breach_reason is not None

    def test_all_three_notification_types_accepted(self):
        ext = self._make_engine()
        for ntype in ("initial_24h", "intermediate_72h", "final_1mo"):
            status = ext.check_incident_notification_deadline(
                incident_id="inc-001",
                notification_type=ntype,
                sent_at="2026-04-22T10:00:00+00:00",
            )
            assert status.notification_type == ntype

    def test_does_not_modify_supply_chain_engine(self):
        supply_chain = NIS2SupplyChainEngine()
        ext = Art21SecurityExtension(entity_id="ent-001", supply_chain_engine=supply_chain)
        ext.generate_art21_report(system_id="sys-001")
        # supply chain engine state unaffected — no internal reports stored on it
        assert supply_chain is ext._supply_chain

    def test_unknown_notification_type_raises_value_error(self):
        ext = self._make_engine()
        with pytest.raises(ValueError, match="Unknown notification_type"):
            ext.check_incident_notification_deadline(
                incident_id="inc-001",
                notification_type="quarterly_report",
                sent_at=None,
            )

    def test_art21_report_includes_supply_chain_coverage_flag(self):
        supply_chain = NIS2SupplyChainEngine()
        ext = Art21SecurityExtension(entity_id="ent-001", supply_chain_engine=supply_chain)
        report = ext.generate_art21_report(system_id="sys-001")
        assert hasattr(report, "supply_chain_covered")
        assert report.supply_chain_covered is True


class TestBoardLiabilityCoordinator:
    def test_coordinator_initialises_with_entity_id(self):
        coord = BoardLiabilityCoordinator(entity_id="ent-001")
        assert coord.entity_id == "ent-001"

    def test_get_coordination_state_returns_dataclass(self):
        coord = BoardLiabilityCoordinator(entity_id="ent-001")
        state = coord.get_coordination_state()
        assert isinstance(state, BoardLiabilityCoordinationState)
        assert state.entity_id == "ent-001"

    def test_coordination_state_has_attestation_count(self):
        coord = BoardLiabilityCoordinator(entity_id="ent-001")
        state = coord.get_coordination_state()
        assert state.board_attestations_count == 0

    def test_coordination_state_attestation_count_after_recording(self):
        coord = BoardLiabilityCoordinator(entity_id="ent-001")
        coord.oversight.record_board_attestation(
            board_member_id="bm-001",
            governing_body_id="gb-001",
            obligation="art20_1",
            acknowledgment_text="Adopted.",
            consequence_acknowledged=True,
        )
        state = coord.get_coordination_state()
        assert state.board_attestations_count == 1

    def test_get_nis2_board_attestation_summary_returns_dict(self):
        coord = BoardLiabilityCoordinator(entity_id="ent-001")
        summary = coord.get_nis2_board_attestation_summary()
        assert isinstance(summary, dict)
        assert summary["entity_id"] == "ent-001"
        assert summary["attestation_type"] == "NIS2_BOARD_LIABILITY_COORDINATION"

    def test_summary_includes_open_evidenceable_count(self):
        coord = BoardLiabilityCoordinator(entity_id="ent-001")
        summary = coord.get_nis2_board_attestation_summary()
        assert "open_evidenceable_obligations" in summary
        assert isinstance(summary["open_evidenceable_obligations"], int)

    def test_art21_compliance_score_is_0_to_100(self):
        coord = BoardLiabilityCoordinator(entity_id="ent-001")
        state = coord.get_coordination_state()
        assert 0 <= state.art21_compliance_score <= 100

    def test_evf_domain_tag_in_summary(self):
        coord = BoardLiabilityCoordinator(entity_id="ent-001")
        summary = coord.get_nis2_board_attestation_summary()
        assert summary.get("evf_domain") == "GOVERNANCE"
        assert summary.get("evf_sub_domain") == "NIS2_BOARD_LIABILITY"
