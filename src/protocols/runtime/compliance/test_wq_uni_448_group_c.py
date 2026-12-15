"""
WQ-UNI-448 Group C — Tests for regulatory_surface_factory Group C engines.

Covers: Brazil PL-2338/2023, HIPAA NPP, LGPD Art 48, LGPD DPO.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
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
# Structural: all Group C engines present
# ---------------------------------------------------------------------------

def test_group_c_engines_all_present(surface: RegulatorySurface) -> None:
    assert surface.pl2338 is not None
    assert surface.hipaa_npp is not None
    assert surface.lgpd_art48 is not None
    assert surface.lgpd_dpo is not None


# ---------------------------------------------------------------------------
# PL-2338/2023 — brazil_pl2338_ai_violation
# ---------------------------------------------------------------------------

def test_pl2338_violation_on_unclassified_system(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    permitted = surface.pl2338.enforce_operation("unregistered-sys")
    assert not permitted
    assert len(event_log.get_events()) >= 1


def test_pl2338_compliant_on_registered_system(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    from src.protocols.runtime.compliance.brazil.pl_2338_2023 import BrazilRiskLevel
    surface.pl2338.register_classification(
        system_id="sys-001",
        risk_level=BrazilRiskLevel.STANDARD,
        classification_ref="cbom-ref-001",
    )
    permitted = surface.pl2338.enforce_operation("sys-001")
    assert permitted
    assert len(event_log.get_events()) == 0


def test_pl2338_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.brazil.pl_2338_2023 import PL2338EnforcementEngine
    assert isinstance(surface.pl2338, PL2338EnforcementEngine)


# ---------------------------------------------------------------------------
# HIPAA NPP — engine type check + basic generate
# ---------------------------------------------------------------------------

def test_hipaa_npp_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.hipaa_npp import NPPEngine
    assert isinstance(surface.hipaa_npp, NPPEngine)


def test_hipaa_npp_generate_returns_document(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.hipaa_npp import NPPElement, NPPRequiredElement
    elements = [
        NPPElement(element=e, content=f"Content for {e.value}", citation=f"45 CFR §164.520({e.value})")
        for e in NPPRequiredElement
    ]
    doc = surface.hipaa_npp.generate_npp(
        covered_entity_name="TestCoveredEntity",
        version="1.0",
        effective_date="2026-01-01",
        elements=tuple(elements),
    )
    assert doc is not None


# ---------------------------------------------------------------------------
# LGPD Art 48 — lgpd_art48_breach_notification_violation
# ---------------------------------------------------------------------------

def test_lgpd_art48_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.lgpd.breach_notification import LGPDArt48BreachEngine
    assert isinstance(surface.lgpd_art48, LGPDArt48BreachEngine)


def test_lgpd_art48_violation_on_overdue_deadline(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    # reported_at 100 hours ago → 72-hour window has elapsed; returns False = violated
    reported_at = (datetime.now(timezone.utc) - timedelta(hours=100)).isoformat()
    within_window = surface.lgpd_art48.check_deadline(
        incident_id="inc-001",
        system_id="sys-001",
        reported_at=reported_at,
        anpd_filed_at=None,
        anpd_notification_required=True,
        trace_id="trace-001",
    )
    assert not within_window  # False → deadline breached, violation emitted
    assert len(event_log.get_events()) >= 1


def test_lgpd_art48_compliant_when_filed(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    reported_at = (datetime.now(timezone.utc) - timedelta(hours=100)).isoformat()
    anpd_filed_at = (datetime.now(timezone.utc) - timedelta(hours=50)).isoformat()
    within_window = surface.lgpd_art48.check_deadline(
        incident_id="inc-002",
        system_id="sys-001",
        reported_at=reported_at,
        anpd_filed_at=anpd_filed_at,
        anpd_notification_required=True,
        trace_id="trace-002",
    )
    assert within_window  # True → compliant (filed)
    assert len(event_log.get_events()) == 0


def test_lgpd_art48_no_violation_when_not_required(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    reported_at = (datetime.now(timezone.utc) - timedelta(hours=100)).isoformat()
    within_window = surface.lgpd_art48.check_deadline(
        incident_id="inc-003",
        system_id="sys-001",
        reported_at=reported_at,
        anpd_filed_at=None,
        anpd_notification_required=False,
        trace_id="trace-003",
    )
    assert within_window  # True → no violation (not required)
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# LGPD DPO — lgpd_dpo_registration_violation
# ---------------------------------------------------------------------------

def test_lgpd_dpo_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.lgpd.dpo_contact import LGPDDPOEngine
    assert isinstance(surface.lgpd_dpo, LGPDDPOEngine)


def test_lgpd_dpo_violation_emitted_on_unregistered(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    detected_at = datetime.now(timezone.utc).isoformat()
    emitted = surface.lgpd_dpo.check_registration(
        actor_id="system-001",
        violation_ref="lgpd-art41-dpo-missing",
        detected_at=detected_at,
    )
    assert emitted
    assert len(event_log.get_events()) >= 1
