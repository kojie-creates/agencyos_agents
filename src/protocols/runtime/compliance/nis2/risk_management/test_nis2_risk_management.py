"""
Tests for NIS2 Art 21 Risk Management Engine.

Coverage targets: 100% — all 10 measures pass/fail, aggregate all-pass,
aggregate partial-fail, aggregate all-fail, CVW emit/no-emit,
frozen record, ISO8601 timestamp, invalid measure_id.
"""

from __future__ import annotations

import re
import pytest
from unittest.mock import MagicMock, call

from src.protocols.runtime.compliance.nis2.risk_management.engine import (
    ComplianceResult,
    NIS2RiskMgmtRecord,
    NIS2RiskManagementEngine,
    VALID_MEASURE_IDS,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ALL_PASS_KWARGS = dict(
    risk_policy=True,
    incident_handling=True,
    business_continuity=True,
    supply_chain=True,
    secure_development=True,
    effectiveness_assessment=True,
    cyber_hygiene=True,
    cryptography_policy=True,
    hr_access_control=True,
    mfa_deployed=True,
)

MEASURE_ID_TO_KWARG = {
    "a": "risk_policy",
    "b": "incident_handling",
    "c": "business_continuity",
    "d": "supply_chain",
    "e": "secure_development",
    "f": "effectiveness_assessment",
    "g": "cyber_hygiene",
    "h": "cryptography_policy",
    "i": "hr_access_control",
    "j": "mfa_deployed",
}


def make_engine(writer=None) -> NIS2RiskManagementEngine:
    return NIS2RiskManagementEngine(control_writer=writer)


# ---------------------------------------------------------------------------
# CONTROL_ID constant
# ---------------------------------------------------------------------------

def test_control_id():
    assert NIS2RiskManagementEngine.CONTROL_ID == "NIS2-ART21"


# ---------------------------------------------------------------------------
# evaluate_measure — each measure passes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("measure_id", sorted(VALID_MEASURE_IDS))
def test_evaluate_measure_pass(measure_id):
    engine = make_engine()
    result = engine.evaluate_measure("ent-1", measure_id, True)
    assert isinstance(result, ComplianceResult)
    assert result.compliant is True
    assert result.reason == ""


# ---------------------------------------------------------------------------
# evaluate_measure — each measure fails (no writer)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("measure_id", sorted(VALID_MEASURE_IDS))
def test_evaluate_measure_fail_no_writer(measure_id):
    engine = make_engine()
    result = engine.evaluate_measure("ent-1", measure_id, False)
    assert result.compliant is False
    assert f"({measure_id})" in result.reason


# ---------------------------------------------------------------------------
# evaluate_measure — violation emitted via CVW
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("measure_id", sorted(VALID_MEASURE_IDS))
def test_evaluate_measure_emits_violation(measure_id):
    writer = MagicMock()
    engine = make_engine(writer=writer)
    result = engine.evaluate_measure("ent-cvw", measure_id, False)
    assert result.compliant is False
    writer.write.assert_called_once()
    kwargs = writer.write.call_args.kwargs
    assert kwargs["violation"].control_id == "NIS2-ART21"
    assert kwargs["violation"].violation_type == "nis2_art21_risk_mgmt_violation"
    assert kwargs["violation"].actor_id == "ent-cvw"


# ---------------------------------------------------------------------------
# evaluate_measure — no writer, no emit (pass case)
# ---------------------------------------------------------------------------

def test_evaluate_measure_pass_no_emit():
    writer = MagicMock()
    engine = make_engine(writer=writer)
    engine.evaluate_measure("ent-1", "a", True)
    writer.write.assert_not_called()


# ---------------------------------------------------------------------------
# evaluate_measure — invalid measure_id
# ---------------------------------------------------------------------------

def test_evaluate_measure_invalid_id():
    engine = make_engine()
    with pytest.raises(ValueError, match="Invalid measure_id"):
        engine.evaluate_measure("ent-1", "z", False)


def test_evaluate_measure_invalid_id_empty():
    engine = make_engine()
    with pytest.raises(ValueError, match="Invalid measure_id"):
        engine.evaluate_measure("ent-1", "", False)


# ---------------------------------------------------------------------------
# evaluate — all-pass
# ---------------------------------------------------------------------------

def test_evaluate_all_pass():
    engine = make_engine()
    record = engine.evaluate("ent-all-pass", **ALL_PASS_KWARGS)
    assert isinstance(record, NIS2RiskMgmtRecord)
    assert record.entity_id == "ent-all-pass"
    assert record.overall_compliant is True
    assert record.violations == ()
    assert all(record.measures_present[m] is True for m in VALID_MEASURE_IDS)


# ---------------------------------------------------------------------------
# evaluate — partial-fail (single measure off)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("measure_id", sorted(VALID_MEASURE_IDS))
def test_evaluate_single_measure_fail(measure_id):
    engine = make_engine()
    kwargs = dict(ALL_PASS_KWARGS)
    kwargs[MEASURE_ID_TO_KWARG[measure_id]] = False
    record = engine.evaluate("ent-partial", **kwargs)
    assert record.overall_compliant is False
    assert len(record.violations) == 1
    assert f"({measure_id})" in record.violations[0]
    assert record.measures_present[measure_id] is False


# ---------------------------------------------------------------------------
# evaluate — all-fail
# ---------------------------------------------------------------------------

def test_evaluate_all_fail():
    engine = make_engine()
    all_false_kwargs = {k: False for k in ALL_PASS_KWARGS}
    record = engine.evaluate("ent-all-fail", **all_false_kwargs)
    assert record.overall_compliant is False
    assert len(record.violations) == 10
    assert all(v is False for v in record.measures_present.values())


# ---------------------------------------------------------------------------
# evaluate — CVW emits once per failing measure
# ---------------------------------------------------------------------------

def test_evaluate_cvw_emit_count_partial():
    writer = MagicMock()
    engine = make_engine(writer=writer)
    kwargs = dict(ALL_PASS_KWARGS)
    kwargs["risk_policy"] = False
    kwargs["mfa_deployed"] = False
    engine.evaluate("ent-cvw-partial", **kwargs)
    assert writer.write.call_count == 2


def test_evaluate_cvw_no_emit_on_all_pass():
    writer = MagicMock()
    engine = make_engine(writer=writer)
    engine.evaluate("ent-cvw-pass", **ALL_PASS_KWARGS)
    writer.write.assert_not_called()


# ---------------------------------------------------------------------------
# Frozen record — immutability
# ---------------------------------------------------------------------------

def test_record_is_frozen():
    engine = make_engine()
    record = engine.evaluate("ent-frozen", **ALL_PASS_KWARGS)
    with pytest.raises((TypeError, AttributeError)):
        record.overall_compliant = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ISO8601 timestamp
# ---------------------------------------------------------------------------

_ISO8601_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+00:00$"
)


def test_record_evaluated_at_iso8601():
    engine = make_engine()
    record = engine.evaluate("ent-ts", **ALL_PASS_KWARGS)
    assert _ISO8601_RE.match(record.evaluated_at), (
        f"evaluated_at {record.evaluated_at!r} is not ISO8601 UTC"
    )
