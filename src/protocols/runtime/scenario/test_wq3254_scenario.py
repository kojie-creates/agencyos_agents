"""
Tests for WQ-UNI-3254: Scenario simulator primitives.

Covers:
- ScenarioDef construction, validation, defaults
- ScenarioResult construction, validation, defaults, auto-timestamp
- ScenarioCatalog register/get/list/record_result/clear
- All 7 MVP scenarios register and produce results
- Simulation/production separation enforcement
- Serialization via to_dict()
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.protocols.runtime.boundary.state import ExecutionBoundaryState, SimulationMode
from src.protocols.runtime.scenario.catalog import ScenarioCatalog
from src.protocols.runtime.scenario.mvp_scenarios import MVP_SCENARIOS, seed_mvp_scenarios
from src.protocols.runtime.scenario.schema import ScenarioDef, ScenarioResult


# ---------------------------------------------------------------------------
# ScenarioDef tests
# ---------------------------------------------------------------------------

def test_scenario_def_minimal():
    scenario = ScenarioDef(
        scenario_id="test-1",
        name="Test Scenario",
        description="A test",
        expected_state=ExecutionBoundaryState.block,
    )
    assert scenario.scenario_id == "test-1"
    assert scenario.name == "Test Scenario"
    assert scenario.description == "A test"
    assert scenario.expected_state == ExecutionBoundaryState.block
    assert scenario.simulated is True
    assert scenario.production_event is False
    assert scenario.industry_pack_id is None


def test_scenario_def_custom_industry_pack():
    scenario = ScenarioDef(
        scenario_id="test-2",
        name="Industry Scenario",
        description="With pack",
        expected_state=ExecutionBoundaryState.approve,
        industry_pack_id="healthcare-1",
    )
    assert scenario.industry_pack_id == "healthcare-1"


def test_scenario_def_empty_id_raises():
    with pytest.raises(ValueError, match="scenario_id must be non-empty"):
        ScenarioDef(
            scenario_id="",
            name="Bad",
            description="x",
            expected_state=ExecutionBoundaryState.observe,
        )


def test_scenario_def_empty_name_raises():
    with pytest.raises(ValueError, match="name must be non-empty"):
        ScenarioDef(
            scenario_id="bad",
            name="",
            description="x",
            expected_state=ExecutionBoundaryState.observe,
        )


def test_scenario_def_rejects_simulated_false():
    with pytest.raises(ValueError, match="scenario must have simulated=True"):
        ScenarioDef(
            scenario_id="s1",
            name="Bad Sim",
            description="x",
            expected_state=ExecutionBoundaryState.observe,
            simulated=False,
        )


def test_scenario_def_rejects_production_true():
    with pytest.raises(
        ValueError, match="scenario must have production_event=False"
    ):
        ScenarioDef(
            scenario_id="s2",
            name="Bad Prod",
            description="x",
            expected_state=ExecutionBoundaryState.observe,
            production_event=True,
        )


def test_scenario_def_is_frozen():
    scenario = ScenarioDef(
        scenario_id="frozen",
        name="Frozen Test",
        description="x",
        expected_state=ExecutionBoundaryState.deny,
    )
    with pytest.raises((AttributeError, TypeError)):
        scenario.scenario_id = "other"  # type: ignore[misc]


def test_scenario_def_to_dict():
    scenario = ScenarioDef(
        scenario_id="test-dict",
        name="Dict Test",
        description="Serialize check",
        expected_state=ExecutionBoundaryState.deny,
    )
    d = scenario.to_dict()
    assert d["scenario_id"] == "test-dict"
    assert d["expected_state"] == "deny"
    assert d["simulated"] is True
    assert d["production_event"] is False


# ---------------------------------------------------------------------------
# ScenarioResult tests
# ---------------------------------------------------------------------------

def test_scenario_result_minimal():
    result = ScenarioResult(
        result_id="r1",
        scenario_id="s1",
        expected_state=ExecutionBoundaryState.block,
        actual_state=ExecutionBoundaryState.block,
        passed=True,
    )
    assert result.result_id == "r1"
    assert result.scenario_id == "s1"
    assert result.expected_state == ExecutionBoundaryState.block
    assert result.actual_state == ExecutionBoundaryState.block
    assert result.passed is True
    assert result.simulated is True
    assert result.production_event is False
    assert result.mode == SimulationMode.simulated


def test_scenario_result_fail():
    result = ScenarioResult(
        result_id="r2",
        scenario_id="s1",
        expected_state=ExecutionBoundaryState.block,
        actual_state=ExecutionBoundaryState.approve,
        passed=False,
    )
    assert result.passed is False


def test_scenario_result_empty_id_raises():
    with pytest.raises(ValueError, match="result_id must be non-empty"):
        ScenarioResult(
            result_id="",
            scenario_id="s1",
            expected_state=ExecutionBoundaryState.block,
            actual_state=ExecutionBoundaryState.block,
            passed=True,
        )


def test_scenario_result_empty_scenario_id_raises():
    with pytest.raises(ValueError, match="scenario_id must be non-empty"):
        ScenarioResult(
            result_id="r1",
            scenario_id="",
            expected_state=ExecutionBoundaryState.block,
            actual_state=ExecutionBoundaryState.block,
            passed=True,
        )


def test_scenario_result_rejects_simulated_false():
    with pytest.raises(
        ValueError, match="scenario result must have simulated=True"
    ):
        ScenarioResult(
            result_id="r1",
            scenario_id="s1",
            expected_state=ExecutionBoundaryState.block,
            actual_state=ExecutionBoundaryState.block,
            passed=True,
            simulated=False,
        )


def test_scenario_result_rejects_production_true():
    with pytest.raises(
        ValueError,
        match="scenario result must have production_event=False",
    ):
        ScenarioResult(
            result_id="r2",
            scenario_id="s1",
            expected_state=ExecutionBoundaryState.block,
            actual_state=ExecutionBoundaryState.block,
            passed=True,
            production_event=True,
        )


def test_scenario_result_is_frozen():
    result = ScenarioResult(
        result_id="r-frozen",
        scenario_id="s-frozen",
        expected_state=ExecutionBoundaryState.block,
        actual_state=ExecutionBoundaryState.block,
        passed=True,
    )
    with pytest.raises((AttributeError, TypeError)):
        result.result_id = "other"  # type: ignore[misc]


def test_scenario_result_to_dict():
    result = ScenarioResult(
        result_id="r-dict",
        scenario_id="s-dict",
        expected_state=ExecutionBoundaryState.escalate,
        actual_state=ExecutionBoundaryState.hold,
        passed=False,
    )
    d = result.to_dict()
    assert d["result_id"] == "r-dict"
    assert d["expected_state"] == "escalate"
    assert d["actual_state"] == "hold"
    assert d["passed"] is False
    assert d["simulated"] is True
    assert d["production_event"] is False
    assert d["mode"] == "simulated"
    assert isinstance(d["created_at"], str)


def test_scenario_result_created_at_defaults():
    before = datetime.now(timezone.utc)
    result = ScenarioResult(
        result_id="r-ts",
        scenario_id="s-ts",
        expected_state=ExecutionBoundaryState.block,
        actual_state=ExecutionBoundaryState.block,
        passed=True,
    )
    after = datetime.now(timezone.utc)
    assert before <= result.created_at <= after


# ---------------------------------------------------------------------------
# ScenarioCatalog tests
# ---------------------------------------------------------------------------

def test_catalog_register_and_get():
    catalog = ScenarioCatalog()
    scenario = ScenarioDef(
        scenario_id="cat-1",
        name="Catalog Test",
        description="x",
        expected_state=ExecutionBoundaryState.approve,
    )
    catalog.register(scenario)
    retrieved = catalog.get("cat-1")
    assert retrieved is not None
    assert retrieved.scenario_id == "cat-1"


def test_catalog_get_missing_returns_none():
    catalog = ScenarioCatalog()
    assert catalog.get("nonexistent") is None


def test_catalog_register_duplicate_raises():
    catalog = ScenarioCatalog()
    scenario = ScenarioDef(
        scenario_id="dup",
        name="Duplicate",
        description="x",
        expected_state=ExecutionBoundaryState.block,
    )
    catalog.register(scenario)
    with pytest.raises(KeyError, match="already registered"):
        catalog.register(scenario)


def test_catalog_list_scenarios():
    catalog = ScenarioCatalog()
    s1 = ScenarioDef("s1", "One", "x", ExecutionBoundaryState.block)
    s2 = ScenarioDef("s2", "Two", "x", ExecutionBoundaryState.approve)
    catalog.register(s1)
    catalog.register(s2)
    scenarios = catalog.list_scenarios()
    assert len(scenarios) == 2


def test_catalog_record_and_get_result():
    catalog = ScenarioCatalog()
    result = ScenarioResult(
        result_id="res-1",
        scenario_id="s1",
        expected_state=ExecutionBoundaryState.block,
        actual_state=ExecutionBoundaryState.block,
        passed=True,
    )
    catalog.record_result(result)
    retrieved = catalog.get_result("res-1")
    assert retrieved is not None
    assert retrieved.result_id == "res-1"


def test_catalog_get_result_missing_returns_none():
    catalog = ScenarioCatalog()
    assert catalog.get_result("nonexistent") is None


def test_catalog_record_result_empty_results_list():
    """Prove empty result list returns [] (schema catches invalid before catalog)."""
    catalog = ScenarioCatalog()
    assert catalog.list_results() == []


def test_catalog_list_results():
    catalog = ScenarioCatalog()
    r1 = ScenarioResult(
        "r1", "s1", ExecutionBoundaryState.block, ExecutionBoundaryState.block, True
    )
    r2 = ScenarioResult(
        "r2", "s1", ExecutionBoundaryState.block, ExecutionBoundaryState.approve, False
    )
    catalog.record_result(r1)
    catalog.record_result(r2)
    assert len(catalog.list_results()) == 2


def test_catalog_list_results_by_scenario():
    catalog = ScenarioCatalog()
    r1 = ScenarioResult(
        "r1", "s1", ExecutionBoundaryState.block, ExecutionBoundaryState.block, True
    )
    r2 = ScenarioResult(
        "r2", "s2", ExecutionBoundaryState.approve, ExecutionBoundaryState.approve, True
    )
    r3 = ScenarioResult(
        "r3", "s1", ExecutionBoundaryState.block, ExecutionBoundaryState.deny, False
    )
    catalog.record_result(r1)
    catalog.record_result(r2)
    catalog.record_result(r3)
    results = catalog.list_results_by_scenario("s1")
    assert len(results) == 2
    # Order depends on insertion order
    result_ids = {r.result_id for r in results}
    assert result_ids == {"r1", "r3"}


def test_catalog_clear():
    catalog = ScenarioCatalog()
    s1 = ScenarioDef("s1", "One", "x", ExecutionBoundaryState.block)
    catalog.register(s1)
    catalog.record_result(
        ScenarioResult(
            "r1", "s1", ExecutionBoundaryState.block, ExecutionBoundaryState.block, True
        )
    )
    catalog.clear()
    assert catalog.list_scenarios() == []
    assert catalog.list_results() == []


# ---------------------------------------------------------------------------
# MVP scenario tests
# ---------------------------------------------------------------------------

def test_seven_mvp_scenarios():
    assert len(MVP_SCENARIOS) == 7


@pytest.mark.parametrize(
    "scenario",
    MVP_SCENARIOS,
    ids=[s.scenario_id for s in MVP_SCENARIOS],
)
def test_each_mvp_scenario_can_register(scenario):
    catalog = ScenarioCatalog()
    catalog.register(scenario)
    retrieved = catalog.get(scenario.scenario_id)
    assert retrieved is not None
    assert retrieved.expected_state in ExecutionBoundaryState


@pytest.mark.parametrize(
    "scenario",
    MVP_SCENARIOS,
    ids=[s.scenario_id for s in MVP_SCENARIOS],
)
def test_each_mvp_scenario_can_produce_result(scenario):
    catalog = ScenarioCatalog()
    catalog.register(scenario)
    result = ScenarioResult(
        result_id=f"res-{scenario.scenario_id}",
        scenario_id=scenario.scenario_id,
        expected_state=scenario.expected_state,
        actual_state=scenario.expected_state,
        passed=True,
    )
    catalog.record_result(result)
    retrieved = catalog.get_result(result.result_id)
    assert retrieved is not None
    assert retrieved.passed is True
    assert retrieved.simulated is True
    assert retrieved.production_event is False


def test_seed_mvp_scenarios():
    catalog = ScenarioCatalog()
    seed_mvp_scenarios(catalog)
    assert len(catalog.list_scenarios()) == 7


def test_seed_mvp_scenarios_duplicate_raises():
    catalog = ScenarioCatalog()
    seed_mvp_scenarios(catalog)
    with pytest.raises(KeyError):
        seed_mvp_scenarios(catalog)


def test_simulated_result_is_not_production_evidence():
    """Prove simulated results cannot satisfy production evidence by default."""
    catalog = ScenarioCatalog()
    result = ScenarioResult(
        result_id="res-proof",
        scenario_id="missing_evidence",
        expected_state=ExecutionBoundaryState.block,
        actual_state=ExecutionBoundaryState.block,
        passed=True,
    )
    catalog.record_result(result)
    assert result.simulated is True
    assert result.production_event is False
    assert result.mode == SimulationMode.simulated
    d = result.to_dict()
    assert d["simulated"] is True
    assert d["production_event"] is False
    assert d["mode"] == "simulated"
