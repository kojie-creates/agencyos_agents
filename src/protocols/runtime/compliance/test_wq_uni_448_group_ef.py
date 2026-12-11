"""
WQ-UNI-448 Groups E & F — Tests for regulatory_surface_factory Group E/F engines.

Group E: US NIST AI RMF (Govern / Map / Measure / Manage)
Group F: Canada PIPEDA / AIDA
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from typing import Optional

import pytest

from src.protocols.runtime.compliance.regulatory_surface_factory import (
    build_regulatory_surface,
    RegulatorySurface,
    _AIDA_ACTIVE,
)

_aida_skip = pytest.mark.skipif(not _AIDA_ACTIVE, reason="AIDA is dead legislation (_AIDA_ACTIVE=False)")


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
# Structural: all Group E + F engines present
# ---------------------------------------------------------------------------

def test_group_ef_engines_all_present(surface: RegulatorySurface) -> None:
    # Group E
    assert surface.nist_govern is not None
    assert surface.nist_map is not None
    assert surface.nist_measure is not None
    assert surface.nist_manage is not None
    # Group F
    assert surface.pipeda is not None
    if _AIDA_ACTIVE:
        assert surface.aida_accuracy is not None
        assert surface.aida_transparency is not None


# ---------------------------------------------------------------------------
# Group E — NIST AI RMF
# ---------------------------------------------------------------------------

def test_nist_govern_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.nist.ai_rmf_govern import AIRMFSGovernEngine
    assert isinstance(surface.nist_govern, AIRMFSGovernEngine)


def test_nist_govern_incomplete_on_fresh_engine(surface: RegulatorySurface) -> None:
    assert not surface.nist_govern.check_completeness()
    assert len(surface.nist_govern.missing_elements()) > 0


def test_nist_govern_complete_when_all_elements_added(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.nist.ai_rmf_govern import GovernRecord, GovernElement
    for element in GovernElement:
        surface.nist_govern.add_record(
            GovernRecord(
                element=element,
                description=f"Policy for {element.value}",
                provided=True,
                article_ref=f"NIST AI RMF Govern {element.value}",
            )
        )
    assert surface.nist_govern.check_completeness()


def test_nist_map_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.nist.ai_rmf_map import AIRMFSMapEngine
    assert isinstance(surface.nist_map, AIRMFSMapEngine)


def test_nist_map_incomplete_on_fresh_engine(surface: RegulatorySurface) -> None:
    assert not surface.nist_map.check_completeness()


def test_nist_measure_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.nist.ai_rmf_measure import AIRMFSMeasureEngine
    assert isinstance(surface.nist_measure, AIRMFSMeasureEngine)


def test_nist_measure_incomplete_on_fresh_engine(surface: RegulatorySurface) -> None:
    assert not surface.nist_measure.check_completeness()


def test_nist_manage_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.nist.ai_rmf_manage import AIRMFSManageEngine
    assert isinstance(surface.nist_manage, AIRMFSManageEngine)


def test_nist_manage_incomplete_on_fresh_engine(surface: RegulatorySurface) -> None:
    assert not surface.nist_manage.check_completeness()


# ---------------------------------------------------------------------------
# Group F — PIPEDA
# ---------------------------------------------------------------------------

def test_pipeda_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.canada.pipeda.consent_framework import PIPEDAConsentFramework
    assert isinstance(surface.pipeda, PIPEDAConsentFramework)


def test_pipeda_no_consent_record_initially(surface: RegulatorySurface) -> None:
    record = surface.pipeda.get_consent_record("ds-unknown")
    assert record is None


# ---------------------------------------------------------------------------
# Group F — AIDA Accuracy
# ---------------------------------------------------------------------------

@_aida_skip
def test_aida_accuracy_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.canada.aida.accuracy_obligation import AIDAAccuracyObligationEngine
    assert isinstance(surface.aida_accuracy, AIDAAccuracyObligationEngine)


@_aida_skip
def test_aida_accuracy_assess_bias_returns_result(surface: RegulatorySurface) -> None:
    result = surface.aida_accuracy.assess_bias(
        system_id="sys-001",
        system_context={"impact_level": "standard", "domain": "hiring"},
    )
    assert result is not None


# ---------------------------------------------------------------------------
# Group F — AIDA Transparency
# ---------------------------------------------------------------------------

@_aida_skip
def test_aida_transparency_engine_type(surface: RegulatorySurface) -> None:
    from src.protocols.runtime.compliance.canada.aida.transparency_obligations import AIDATransparencyObligationsEngine
    assert isinstance(surface.aida_transparency, AIDATransparencyObligationsEngine)


@_aida_skip
def test_aida_transparency_evaluate_disclosure(surface: RegulatorySurface) -> None:
    obligation = surface.aida_transparency.evaluate_disclosure_requirement(
        system_id="sys-001",
        system_context={"impact_level": "high_impact", "domain": "credit_scoring"},
    )
    assert obligation is not None
