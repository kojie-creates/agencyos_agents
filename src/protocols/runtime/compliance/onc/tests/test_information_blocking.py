"""Tests for ONC Information Blocking engine (45 CFR Part 171).

Covers ONCInformationBlockingEngine.evaluate_practice:
- compliant non-interference path
- empty-description violation
- invalid-actor violation
- interference-without-exception violation
- invalid-exception-name violation
- valid-exception-not-documented violation
- all 8 recognized exceptions: compliant when documented
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.onc.information_blocking import (
    ComplianceResult,
    ONCInformationBlockingEngine,
)


VALID_ACTORS = (
    "health_it_developer",
    "health_information_network",
    "health_information_exchange",
)

RECOGNIZED_EXCEPTIONS = (
    "preventing_harm",
    "privacy",
    "security",
    "infeasibility",
    "health_it_performance",
    "content_and_manner",
    "fees",
    "licensing",
)


@pytest.fixture
def engine() -> ONCInformationBlockingEngine:
    return ONCInformationBlockingEngine()


def test_non_interfering_practice_is_compliant(engine):
    result = engine.evaluate_practice(
        actor_id="actor-1",
        actor_type="health_it_developer",
        practice_description="exports EHI on request within 24h",
        interferes_with_ehi_access=False,
    )
    assert isinstance(result, ComplianceResult)
    assert result.compliant is True
    assert result.reason == ""


def test_empty_description_is_violation(engine):
    result = engine.evaluate_practice(
        actor_id="actor-1",
        actor_type="health_it_developer",
        practice_description="   ",
        interferes_with_ehi_access=False,
    )
    assert result.compliant is False
    assert "practice_description" in result.reason


def test_invalid_actor_type_is_violation(engine):
    result = engine.evaluate_practice(
        actor_id="actor-1",
        actor_type="random_vendor",
        practice_description="restricts data export",
        interferes_with_ehi_access=False,
    )
    assert result.compliant is False
    assert "not a recognized covered actor" in result.reason


def test_interference_without_exception_is_violation(engine):
    result = engine.evaluate_practice(
        actor_id="actor-1",
        actor_type="health_information_exchange",
        practice_description="blocks EHI export pending review",
        interferes_with_ehi_access=True,
        exception_claimed=None,
    )
    assert result.compliant is False
    assert "no exception is claimed" in result.reason


def test_invalid_exception_name_is_violation(engine):
    result = engine.evaluate_practice(
        actor_id="actor-1",
        actor_type="health_information_network",
        practice_description="blocks EHI export pending review",
        interferes_with_ehi_access=True,
        exception_claimed="convenience",
        exception_documented=True,
    )
    assert result.compliant is False
    assert "not one of the" in result.reason


def test_valid_exception_not_documented_is_violation(engine):
    result = engine.evaluate_practice(
        actor_id="actor-1",
        actor_type="health_it_developer",
        practice_description="restricts EHI release pending privacy review",
        interferes_with_ehi_access=True,
        exception_claimed="privacy",
        exception_documented=False,
    )
    assert result.compliant is False
    assert "not documented" in result.reason


@pytest.mark.parametrize("exception_name", RECOGNIZED_EXCEPTIONS)
def test_all_eight_recognized_exceptions_compliant_when_documented(engine, exception_name):
    result = engine.evaluate_practice(
        actor_id=f"actor-{exception_name}",
        actor_type="health_it_developer",
        practice_description=f"interference justified under {exception_name}",
        interferes_with_ehi_access=True,
        exception_claimed=exception_name,
        exception_documented=True,
    )
    assert result.compliant is True
    assert result.reason == ""


@pytest.mark.parametrize("actor_type", VALID_ACTORS)
def test_all_three_covered_actor_types_accepted(engine, actor_type):
    result = engine.evaluate_practice(
        actor_id="actor-1",
        actor_type=actor_type,
        practice_description="provides EHI access via API",
        interferes_with_ehi_access=False,
    )
    assert result.compliant is True
