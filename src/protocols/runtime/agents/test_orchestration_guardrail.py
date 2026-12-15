"""WQ-200: Loop termination guardrail for agent orchestration."""

from __future__ import annotations

import os
import pytest

from .active_agent_mapper import (
    derive_active_agents_from_delta,
    MAX_ORCHESTRATION_ITERATIONS,
    OrchestrationIterationLimitError,
)


class TestIterationCountIncrements:
    """iteration_count increments on each call."""

    def test_first_call_returns_count_one(self) -> None:
        result = derive_active_agents_from_delta(delta_packet=None, diagnostics_available=True)
        assert result["iteration_count"] == 1

    def test_passed_count_increments(self) -> None:
        result = derive_active_agents_from_delta(
            delta_packet=None,
            diagnostics_available=True,
            iteration_count=5,
        )
        assert result["iteration_count"] == 6

    def test_chain_path_appends_owner(self) -> None:
        result = derive_active_agents_from_delta(
            delta_packet={"owner": "Build Orchestrator"},
            diagnostics_available=True,
            iteration_count=0,
            chain_path=["Router / Dispatcher"],
        )
        assert result["chain_path"] == ["Router / Dispatcher", "Build Orchestrator"]

    def test_no_diagnostics_path_increments(self) -> None:
        result = derive_active_agents_from_delta(
            delta_packet=None,
            diagnostics_available=False,
            iteration_count=3,
        )
        assert result["iteration_count"] == 4
        assert result["chain_path"] == ["Kernel Observer"]


class TestLimitHitSurfacesNamedError:
    """Reaching the limit raises OrchestrationIterationLimitError."""

    def test_at_limit_raises(self) -> None:
        with pytest.raises(OrchestrationIterationLimitError) as exc_info:
            derive_active_agents_from_delta(
                delta_packet=None,
                diagnostics_available=True,
                iteration_count=MAX_ORCHESTRATION_ITERATIONS,
            )
        err = exc_info.value
        assert err.iteration_count == MAX_ORCHESTRATION_ITERATIONS
        assert "ORCHESTRATION_ITERATION_LIMIT" in str(err)

    def test_above_limit_raises(self) -> None:
        with pytest.raises(OrchestrationIterationLimitError):
            derive_active_agents_from_delta(
                delta_packet=None,
                diagnostics_available=True,
                iteration_count=MAX_ORCHESTRATION_ITERATIONS + 5,
            )

    def test_chain_path_preserved_in_error(self) -> None:
        chain = ["A", "B", "C"]
        with pytest.raises(OrchestrationIterationLimitError) as exc_info:
            derive_active_agents_from_delta(
                delta_packet=None,
                diagnostics_available=True,
                iteration_count=MAX_ORCHESTRATION_ITERATIONS,
                chain_path=chain,
            )
        assert exc_info.value.chain_path == chain
        assert "A -> B -> C" in str(exc_info.value)

    def test_env_var_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The limit is configurable via env var (validated at import time)."""
        # We cannot re-import to change the module-level constant, but we can
        # verify the constant matches the current env (or default).
        expected = int(os.environ.get("INNERLIGHT_MAX_ORCHESTRATION_ITERATIONS", "10"))
        assert MAX_ORCHESTRATION_ITERATIONS == expected


class TestSingleStepCallUnaffected:
    """Normal single-step calls work without hitting the guardrail."""

    def test_default_iteration_count_zero(self) -> None:
        # Default call (iteration_count=0) should succeed
        result = derive_active_agents_from_delta(
            delta_packet={"owner": "Build Orchestrator", "status": "blocked", "blocked_stage": "execution_bridge"},
            diagnostics_available=True,
        )
        assert result["iteration_count"] == 1
        assert "Build Orchestrator" in result["active_agents"]

    def test_low_iteration_count_succeeds(self) -> None:
        result = derive_active_agents_from_delta(
            delta_packet=None,
            diagnostics_available=True,
            iteration_count=MAX_ORCHESTRATION_ITERATIONS - 1,
        )
        assert result["iteration_count"] == MAX_ORCHESTRATION_ITERATIONS

    def test_existing_behavior_preserved(self) -> None:
        # No new args = same behavior as before
        result = derive_active_agents_from_delta(delta_packet=None, diagnostics_available=True)
        assert "Router / Dispatcher" in result["active_agents"]
        assert result["activation_state"] in {"idle", "engaged"}
