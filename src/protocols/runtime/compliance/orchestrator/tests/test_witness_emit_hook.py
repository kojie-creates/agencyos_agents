"""WQ-UNI-3548-CHILD-09b — orchestrator Witness emit hook tests.

Covers REQ-3548-CHILD-09b-008 (failure isolation — orchestrator decision
succeeds when emitter raises) and -009 (opt-in via constructor).
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.orchestrator.compliance_orchestrator import (
    ComplianceOrchestrator,
)
from src.protocols.runtime.compliance.orchestrator.decision_context import (
    ComplianceDecisionContext,
    FrameworkDecision,
    FrameworkVerdict,
    TenantComplianceConfig,
)
from src.protocols.runtime.compliance.orchestrator.engine_selector import EngineDescriptor
from src.protocols.runtime.witness.governed_action_emitter import (
    GovernedActionEmitter,
    InMemoryWitnessGovernedActionPersistence,
)


class FakeEventLog:
    def __init__(self):
        self.events: list[dict] = []

    def append_event(self, **kwargs):
        self.events.append(kwargs)
        return f"evt-{len(self.events)}"


def _passing(framework_id):
    def evaluate(ctx):
        return FrameworkDecision(
            framework_id=framework_id,
            engine_class="Eng",
            verdict=FrameworkVerdict.PASS,
            cvr_emitted=False,
        )
    return EngineDescriptor(
        framework_id=framework_id,
        engine_class="Eng",
        evaluate=evaluate,
    )


def _ctx():
    return ComplianceDecisionContext(
        trace_id="trace_orch_1",
        turn_number=1,
        sequence=2,
        tenant_id="tenant_orch",
        system_id="sys",
        provider_name="prov",
        region="EU",
        jurisdiction="EU",
        decision_payload={},
        ucl_control_id="UCL-001",
        ucl_state="allowed",
    )


def _cfg():
    return TenantComplianceConfig(
        tenant_id="tenant_orch",
        jurisdiction="EU",
        enabled_frameworks=frozenset(["eu_ai_act"]),
        block_on_engine_error=True,
        per_engine_timeout_ms=500,
    )


class TestWitnessEmitHook:
    def test_no_emitter_works_unchanged(self):
        """REQ-3548-CHILD-09b-009 — default = None = no-op."""
        log = FakeEventLog()
        orch = ComplianceOrchestrator(
            [_passing("eu_ai_act")],
            event_log=log,
        )
        result = orch.evaluate(context=_ctx(), tenant_config=_cfg())
        # Decision proceeds normally
        assert result is not None
        assert len(log.events) == 1  # orchestration event emitted

    def test_emitter_writes_testimony_when_injected(self):
        """REQ-3548-CHILD-09b-009 — opt-in path produces a chain record."""
        log = FakeEventLog()
        persistence = InMemoryWitnessGovernedActionPersistence()
        emitter = GovernedActionEmitter(persistence)
        orch = ComplianceOrchestrator(
            [_passing("eu_ai_act")],
            event_log=log,
            witness_governed_action_emitter=emitter,
        )
        orch.evaluate(context=_ctx(), tenant_config=_cfg())
        chain_id, records = persistence.find_chain_by_trace("trace_orch_1")
        assert chain_id == "governed_action:tenant_orch"
        assert len(records) == 1
        assert records[0]["trace_id"] == "trace_orch_1"
        assert records[0]["tenant_id"] == "tenant_orch"

    def test_decision_succeeds_when_emitter_raises(self):
        """REQ-3548-CHILD-09b-008 — failure isolation."""

        class _Boom:
            def emit(self, **_):
                raise RuntimeError("emitter exploded")

        log = FakeEventLog()
        orch = ComplianceOrchestrator(
            [_passing("eu_ai_act")],
            event_log=log,
            witness_governed_action_emitter=_Boom(),
        )
        # MUST NOT raise
        result = orch.evaluate(context=_ctx(), tenant_config=_cfg())
        assert result is not None
        assert len(log.events) == 1  # orchestration event still emitted
