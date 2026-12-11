"""
WQ-UNI-448 Group B — Tests for regulatory_surface_factory Group B engines.

Covers: LGPD Art20/33, EU AI Act Art9/14/16-29/72, SOC2 Privacy CC/Availability,
HIPAA Security Rule / Disclosure Accounting, DORA Third-Party, NIS2 Supply Chain.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import pytest

from src.protocols.runtime.compliance.regulatory_surface_factory import (
    build_regulatory_surface,
    RegulatorySurface,
)


class MockImmutableEventLog:
    def __init__(self) -> None:
        self._events: list = []
        self._lock = threading.Lock()

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        ai_system_id: Optional[str] = None,
        event_id: Optional[str] = None,
    ) -> str:
        eid = event_id or str(uuid.uuid4())

        @dataclass(frozen=True)
        class _Ev:
            event_id: str
            event_type: str
            payload: dict

        with self._lock:
            self._events.append(_Ev(event_id=eid, event_type=event_type, payload=payload))
        return eid

    def get_events(self) -> list:
        with self._lock:
            return list(self._events)


@pytest.fixture()
def event_log() -> MockImmutableEventLog:
    return MockImmutableEventLog()


@pytest.fixture()
def surface(event_log: MockImmutableEventLog) -> RegulatorySurface:
    return build_regulatory_surface(
        event_log,  # type: ignore[arg-type]
        system_id="test-system",
        provider_name="TestProvider",
    )


# ---------------------------------------------------------------------------
# Structural: all Group B engines present
# ---------------------------------------------------------------------------

def test_group_b_engines_all_present(surface: RegulatorySurface) -> None:
    assert surface.lgpd_art20 is not None
    assert surface.lgpd_art33 is not None
    assert surface.art9 is not None
    assert surface.art14 is not None
    assert surface.art16_29 is not None
    assert surface.art72 is not None
    assert surface.soc2_pcc is not None
    assert surface.soc2_avail is not None
    assert surface.hipaa_sec is not None
    assert surface.hipaa_disc is not None
    assert surface.dora_tp is not None
    assert surface.nis2_sc is not None


# ---------------------------------------------------------------------------
# LGPD Art 20 — lgpd_art20_explanation_violation
# ---------------------------------------------------------------------------

def test_lgpd_art20_violation_on_denied_explanation(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    response = surface.lgpd_art20.request_explanation(
        request_id="req-001",
        data_subject_id="ds-001",
        system_id="sys-001",
        request_payload={"question": "why rejected?"},
        trace_id="trace-001",
        explanation=None,
    )
    assert not response.provided
    assert len(event_log.get_events()) >= 1


def test_lgpd_art20_compliant_with_explanation(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    response = surface.lgpd_art20.request_explanation(
        request_id="req-002",
        data_subject_id="ds-001",
        system_id="sys-001",
        request_payload={"question": "why rejected?"},
        trace_id="trace-002",
        explanation="The model scored below threshold.",
    )
    assert response.provided
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# LGPD Art 33 — lgpd_art33_cross_border_violation
# ---------------------------------------------------------------------------

def test_lgpd_art33_violation_on_invalid_basis(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    record = surface.lgpd_art33.validate_transfer(
        transfer_id="xfer-001",
        destination_jurisdiction="US",
        legal_basis="none",
        data_subject_id="ds-001",
        data_categories=("health",),
        transfer_volume=100,
        trace_id="trace-001",
    )
    assert not record.valid_basis
    assert len(event_log.get_events()) >= 1


def test_lgpd_art33_compliant_with_sccs(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    record = surface.lgpd_art33.validate_transfer(
        transfer_id="xfer-002",
        destination_jurisdiction="EU",
        legal_basis="sccs",
        data_subject_id="ds-001",
        data_categories=("health",),
        transfer_volume=100,
        trace_id="trace-002",
    )
    assert record.valid_basis
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# EU AI Act Art 14 — eu_ai_act_art14_human_oversight_violation
# ---------------------------------------------------------------------------

def test_art14_violation_on_mode_mismatch(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.art14.assess_oversight_mode(
        decision_id="dec-001",
        required_mode="human_in_the_loop",
        applied_mode="human_on_the_loop",
    )
    assert not result
    assert len(event_log.get_events()) >= 1


def test_art14_compliant_on_mode_match(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.art14.assess_oversight_mode(
        decision_id="dec-002",
        required_mode="human_in_the_loop",
        applied_mode="human_in_the_loop",
    )
    assert result
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# SOC 2 Privacy CC — engine type check
# ---------------------------------------------------------------------------

def test_soc2_pcc_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.soc2.privacy_cc import PrivacyCCEngine
    assert isinstance(surface.soc2_pcc, PrivacyCCEngine)


# ---------------------------------------------------------------------------
# SOC 2 Availability — engine type check
# ---------------------------------------------------------------------------

def test_soc2_avail_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.availability.engine import AvailabilityEngine
    assert isinstance(surface.soc2_avail, AvailabilityEngine)


# ---------------------------------------------------------------------------
# HIPAA Security Rule — evaluate_security_rule_compliance
# ---------------------------------------------------------------------------

def _make_assessment(all_pass: bool) -> object:
    from src.protocols.runtime.compliance.hipaa_security_rule import (
        SecurityRuleAssessment,
        AdministrativeSafeguardAssessment,
        PhysicalSafeguardAssessment,
        TechnicalSafeguardAssessment,
    )
    now = datetime.now(timezone.utc).isoformat()
    return SecurityRuleAssessment(
        assessment_id="asmnt-001",
        system_id="sys-001",
        administrative=AdministrativeSafeguardAssessment(
            assessment_id="admin-001",
            security_management_process=all_pass,
            assigned_security_officer=all_pass,
            workforce_security_established=all_pass,
            information_access_management=all_pass,
            security_awareness_training_program=all_pass,
            security_incident_procedures=all_pass,
            contingency_plan_evaluation=all_pass,
            ucl_control_refs=("UCL-014",),
            assessed_at=now,
            assessed_by="engineering",
        ),
        physical=PhysicalSafeguardAssessment(
            assessment_id="phys-001",
            facility_access_controls_policy=True,
            workstation_use_policy=True,
            workstation_security_policy=True,
            device_and_media_controls_policy=True,
            ucl_control_refs=("UCL-003",),
            assessed_at=now,
            assessed_by="engineering",
        ),
        technical=TechnicalSafeguardAssessment(
            assessment_id="tech-001",
            access_control_required=True,
            unique_user_identification=True,
            emergency_access_procedure=True,
            audit_controls_implemented=True,
            integrity_controls_implemented=True,
            transmission_security_implemented=True,
            ucl_control_refs=("UCL-003",),
            assessed_at=now,
            assessed_by="engineering",
        ),
    )


def test_hipaa_sec_not_ready_on_failed_admin(surface: RegulatorySurface) -> None:
    report = surface.hipaa_sec.evaluate_security_rule_compliance(
        _make_assessment(all_pass=False)
    )
    assert not report.is_ready


def test_hipaa_sec_ready_on_passing_assessment(surface: RegulatorySurface) -> None:
    report = surface.hipaa_sec.evaluate_security_rule_compliance(
        _make_assessment(all_pass=True)
    )
    assert report.is_ready


# ---------------------------------------------------------------------------
# HIPAA Disclosure Accounting — engine type check
# ---------------------------------------------------------------------------

def test_hipaa_disc_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.hipaa_disclosure_accounting import HIPAADisclosureAccountingEngine
    assert isinstance(surface.hipaa_disc, HIPAADisclosureAccountingEngine)


# ---------------------------------------------------------------------------
# DORA Third-Party Risk — engine type check
# ---------------------------------------------------------------------------

def test_dora_tp_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.dora._374_third_party import ThirdPartyRiskEngine
    assert isinstance(surface.dora_tp, ThirdPartyRiskEngine)


# ---------------------------------------------------------------------------
# NIS2 Supply Chain — nis2_supply_chain_violation
# ---------------------------------------------------------------------------

def test_nis2_sc_violation_on_incomplete(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    from src.protocols.runtime.compliance.nis2.supply_chain.engine import SupplyChainElement
    incomplete = {e: False for e in SupplyChainElement}
    report = surface.nis2_sc.generate_report(
        system_id="sys-001",
        supplier_assessments=incomplete,
    )
    assert not report.complete
    assert len(event_log.get_events()) >= 1


def test_nis2_sc_compliant_on_complete(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    from src.protocols.runtime.compliance.nis2.supply_chain.engine import SupplyChainElement
    complete_assessments = {e: True for e in SupplyChainElement}
    report = surface.nis2_sc.generate_report(
        system_id="sys-001",
        supplier_assessments=complete_assessments,
    )
    assert report.complete
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# Art 9, Art 72, Art 16-29 — engine type checks
# ---------------------------------------------------------------------------

def test_art9_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management import ART9RiskManagementEngine
    assert isinstance(surface.art9, ART9RiskManagementEngine)


def test_art72_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring import ART72PostMarketMonitoringEngine
    assert isinstance(surface.art72, ART72PostMarketMonitoringEngine)


def test_art16_29_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_generator import Art1629ConformityPackGenerator
    assert isinstance(surface.art16_29, Art1629ConformityPackGenerator)
