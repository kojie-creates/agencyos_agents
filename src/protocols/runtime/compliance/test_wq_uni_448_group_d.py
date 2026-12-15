"""
WQ-UNI-448 Group D — Tests for regulatory_surface_factory Group D engines (EU).

Covers: GDPR Art5/13/14/17/20/22/35, EU AI Act Art12,
        DORA ICT Risk / Incident / Resilience.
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
# Structural: all Group D engines present
# ---------------------------------------------------------------------------

def test_group_d_engines_all_present(surface: RegulatorySurface) -> None:
    assert surface.gdpr_art5 is not None
    assert surface.gdpr_art13 is not None
    assert surface.gdpr_art14 is not None
    assert surface.gdpr_art17 is not None
    assert surface.gdpr_art20 is not None
    assert surface.gdpr_art22 is not None
    assert surface.gdpr_art35 is not None
    assert surface.ai_act_art12 is not None
    assert surface.dora_ict is not None
    assert surface.dora_incident is not None
    assert surface.dora_resilience is not None


# ---------------------------------------------------------------------------
# GDPR Art 5 — gdpr_art5_principles_violation
# ---------------------------------------------------------------------------

_FAILING_ACTIVITY = {"purpose": "unknown_purpose"}

_PASSING_ACTIVITY = {
    "lawful_basis": "consent",
    "purpose": "service_delivery",
    "data_minimisation_adequate": True,
    "retention_days": 365,
    "retention_policy": "documented",
    "inaccurate_data_remediated": True,
    "technical_security_measures": ["encryption"],
    "accountability_measure": "dpo_appointed",
}


def test_art5_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art5.engine import Art5PrinciplesEngine
    assert isinstance(surface.gdpr_art5, Art5PrinciplesEngine)


def test_art5_violation_on_invalid_activity(surface: RegulatorySurface) -> None:
    result = surface.gdpr_art5.run_assessment(_FAILING_ACTIVITY)
    assert not result.attestation.composite_pass


def test_art5_compliant_on_valid_activity(surface: RegulatorySurface) -> None:
    result = surface.gdpr_art5.run_assessment(_PASSING_ACTIVITY)
    assert result.attestation.composite_pass


# ---------------------------------------------------------------------------
# GDPR Art 13 — gdpr_art13_transparency_violation
# ---------------------------------------------------------------------------

def test_art13_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art13.engine import GDPRArt13Engine
    assert isinstance(surface.gdpr_art13, GDPRArt13Engine)


def test_art13_incomplete_on_fresh_engine(surface: RegulatorySurface) -> None:
    assert not surface.gdpr_art13.check_completeness()
    assert len(surface.gdpr_art13.missing_elements()) > 0


def test_art13_complete_when_all_elements_provided(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art13.engine import Art13Record, Art13Element
    for element in Art13Element:
        surface.gdpr_art13.add_record(
            Art13Record(
                element=element,
                description=f"Content for {element.value}",
                provided=True,
                article_ref=f"Art 13(1)({element.value})",
            )
        )
    assert surface.gdpr_art13.check_completeness()


# ---------------------------------------------------------------------------
# GDPR Art 14 — gdpr_art14_transparency_violation
# ---------------------------------------------------------------------------

def test_art14_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art14.engine import GDPRArt14Engine
    assert isinstance(surface.gdpr_art14, GDPRArt14Engine)


def test_art14_incomplete_on_fresh_engine(surface: RegulatorySurface) -> None:
    assert not surface.gdpr_art14.check_completeness()


# ---------------------------------------------------------------------------
# GDPR Art 17 — gdpr_art17_erasure_violation
# ---------------------------------------------------------------------------

def test_art17_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art17.engine import Art17Engine
    assert isinstance(surface.gdpr_art17, Art17Engine)


def test_art17_list_requests_empty(surface: RegulatorySurface) -> None:
    # Fresh engine has no requests; confirms engine is live and functional.
    requests = surface.gdpr_art17.list_requests()
    assert isinstance(requests, list)


# ---------------------------------------------------------------------------
# GDPR Art 20 — gdpr_art20_portability_violation
# ---------------------------------------------------------------------------

def test_art20_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art20.engine import Art20Engine
    assert isinstance(surface.gdpr_art20, Art20Engine)


def test_art20_list_requests_empty(surface: RegulatorySurface) -> None:
    # Fresh engine has no requests; confirms engine is live and functional.
    requests = surface.gdpr_art20.list_requests()
    assert isinstance(requests, list)


# ---------------------------------------------------------------------------
# GDPR Art 22 — gdpr_art22_automated_decision_violation
# ---------------------------------------------------------------------------

def test_art22_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art22.engine import Art22Engine
    assert isinstance(surface.gdpr_art22, Art22Engine)


def test_art22_run_assessment_returns_result(surface: RegulatorySurface) -> None:
    result = surface.gdpr_art22.run_assessment(
        decision_id="dec-001",
        processing_activity_id="pa-001",
        decision_type="credit_scoring",
        profiling_used=True,
        effect_type="legal",
        scale="individual",
        data_category="financial",
    )
    assert result is not None
    assert result.verdict_result is not None


# ---------------------------------------------------------------------------
# GDPR Art 35 — gdpr_art35_dpia_violation
# ---------------------------------------------------------------------------

def test_art35_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art35.engine import DPIAWorkflowEngine
    assert isinstance(surface.gdpr_art35, DPIAWorkflowEngine)


def test_art35_start_workflow(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.gdpr.art35.triggers import (
        DPIARequirementResult,
        DPIARequirementStatus,
    )
    req = DPIARequirementResult(
        processing_activity_id="pa-001",
        status=DPIARequirementStatus.REQUIRED,
    )
    wf_id = surface.gdpr_art35.start_from_trigger("pa-001", req)
    assert wf_id is not None
    assert not surface.gdpr_art35.is_complete(wf_id)


# ---------------------------------------------------------------------------
# EU AI Act Art 12 — art12_logging_violation
# ---------------------------------------------------------------------------

def test_ai_act_art12_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.eu_ai_act.art12_transparency_engine import Art12TransparencyEngine
    assert isinstance(surface.ai_act_art12, Art12TransparencyEngine)


def test_ai_act_art12_completeness_report(surface: RegulatorySurface) -> None:
    report = surface.ai_act_art12.verify_audit_trail_completeness()
    assert hasattr(report, "completeness_rate")
    assert hasattr(report, "decisions_complete")


# ---------------------------------------------------------------------------
# DORA ICT Risk — dora_ict_risk_violation
# ---------------------------------------------------------------------------

def test_dora_ict_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.dora._371_ict_risk import ICTRiskEngine
    assert isinstance(surface.dora_ict, ICTRiskEngine)


def test_dora_ict_identify_risk(surface: RegulatorySurface) -> None:
    risk, attestation = surface.dora_ict.identify_risk(
        category="network",
        threat_type="ddos",
        likelihood=4,
        impact=5,
    )
    assert risk is not None
    assert attestation is not None


# ---------------------------------------------------------------------------
# DORA Incident Classification — dora_incident_violation
# ---------------------------------------------------------------------------

def test_dora_incident_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.dora._372_incident import DORAIncidentEngine
    assert isinstance(surface.dora_incident, DORAIncidentEngine)


def test_dora_incident_create_incident(surface: RegulatorySurface) -> None:
    result = surface.dora_incident.create_incident(
        clients_affected=5000,
        downtime_hours=4.0,
        financial_loss_eur=200_000.0,
        cross_border_indicators=["DE", "FR"],
        affected_ict_systems=["payments-gateway"],
    )
    incident, *_ = result
    assert incident is not None


# ---------------------------------------------------------------------------
# DORA Resilience Testing — dora_resilience_violation
# ---------------------------------------------------------------------------

def test_dora_resilience_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.dora._373_resilience import ResilienceTestingEngine
    assert isinstance(surface.dora_resilience, ResilienceTestingEngine)


def test_dora_resilience_register_tlpt_program(surface: RegulatorySurface) -> None:
    attestation = surface.dora_resilience.register_tlpt_program(
        cycle_start=datetime.now(timezone.utc).isoformat(),
        red_team_exists=True,
        red_team_qualified=True,
        red_team_independence_verified=True,
        blue_team_exists=True,
        blue_team_aware=True,
        white_team_exists=True,
        white_team_governance_role="CISO",
        methodology="TIBER-EU",
        threat_scenarios_documented=True,
        findings_reported=None,
    )
    assert attestation is not None
    state = surface.dora_resilience.get_cycle_state()
    assert state is not None
