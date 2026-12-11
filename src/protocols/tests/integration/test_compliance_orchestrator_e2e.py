"""WQ-UNI-3110 — end-to-end integration test against ImmutableEventLog.

Implements Scenarios 1-5 from the architect handoff §7 wired together:
  S1: happy path emits one event into the real event log
  S2: blocking engine downgrades to BLOCKED_WITH_PATH
  S3: jurisdiction filter excludes non-applicable engines
  S4: engine error → BLOCKED_HARD with quarantine + UCL-050
  S5: dashboard read-back returns scenarios via list_decisions / get_decision
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.orchestrator import (
    ComplianceOrchestrator,
    EngineDescriptor,
    FrameworkDecision,
    FrameworkVerdict,
    TenantComplianceConfig,
    load_tenant_config,
)
from src.protocols.runtime.compliance.orchestrator.dashboard_queries import (
    get_decision,
    list_decisions,
    list_frameworks,
)
from src.protocols.runtime.compliance.orchestrator.decision_context import (
    ComplianceDecisionContext,
)
from src.protocols.runtime.compliance.orchestrator.orchestration_event import (
    ORCHESTRATION_EVENT_TYPE,
    UCL_050_CONTROL_ID,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def _ctx(jurisdiction, tenant_id="ida-nz", trace_id="trace-1",
         ucl_state="allowed"):
    return ComplianceDecisionContext(
        trace_id=trace_id, turn_number=1, sequence=1,
        tenant_id=tenant_id, system_id="ida-sys", provider_name="IDA",
        region=jurisdiction, jurisdiction=jurisdiction,
        decision_payload={"action": "automated_decision"},
        ucl_control_id="UCL-001", ucl_state=ucl_state,
    )


def _passing(framework_id):
    def evaluate(ctx):
        return FrameworkDecision(
            framework_id=framework_id, engine_class=f"Eng_{framework_id}",
            verdict=FrameworkVerdict.PASS,
        )
    return EngineDescriptor(framework_id=framework_id,
                            engine_class=f"Eng_{framework_id}",
                            evaluate=evaluate)


def _blocking(framework_id):
    def evaluate(ctx):
        return FrameworkDecision(
            framework_id=framework_id, engine_class=f"Eng_{framework_id}",
            verdict=FrameworkVerdict.BLOCK, cvr_emitted=True,
            details={"reason": "violation"},
        )
    return EngineDescriptor(framework_id=framework_id,
                            engine_class=f"Eng_{framework_id}",
                            evaluate=evaluate)


def _erroring(framework_id):
    def evaluate(ctx):
        raise RuntimeError("synthetic engine fault")
    return EngineDescriptor(framework_id=framework_id,
                            engine_class=f"Eng_{framework_id}",
                            evaluate=evaluate)


@pytest.fixture
def event_log(tmp_path: Path) -> ImmutableEventLog:
    log_path = tmp_path / "event_log.jsonl"
    return ImmutableEventLog(log_path=str(log_path), enable_crypto=False)


def test_scenario_1_happy_path(event_log):
    orch = ComplianceOrchestrator([_passing("eu_ai_act_art9")],
                                  event_log=event_log)
    cfg = TenantComplianceConfig(
        tenant_id="eu-only", jurisdiction="EU",
        enabled_frameworks=frozenset({"eu_ai_act_art9"}),
    )
    result = orch.evaluate(context=_ctx("EU", tenant_id="eu-only"),
                           tenant_config=cfg)
    assert result.overall_state == "allowed"
    events = [r for r in event_log.get_events()
              if r.event_type == ORCHESTRATION_EVENT_TYPE]
    assert len(events) == 1
    assert events[0].payload["aggregated"]["overall_state"] == "allowed"


def test_scenario_2_blocking_engine_downgrades(event_log):
    orch = ComplianceOrchestrator([_blocking("gdpr_art22")],
                                  event_log=event_log)
    cfg = TenantComplianceConfig(
        tenant_id="eu-uk", jurisdiction="EU",
        enabled_frameworks=frozenset({"gdpr_art22"}),
    )
    result = orch.evaluate(context=_ctx("EU", tenant_id="eu-uk",
                                        trace_id="trace-2"),
                           tenant_config=cfg)
    assert result.overall_state == "blocked_with_path"
    assert result.blocked_by == ("gdpr_art22",)


def test_scenario_3_jurisdiction_filtering(event_log):
    orch = ComplianceOrchestrator(
        [_passing("gdpr_art22"), _passing("sg_pdpa")],
        event_log=event_log,
    )
    cfg = TenantComplianceConfig(
        tenant_id="sg-tenant", jurisdiction="SG",
        enabled_frameworks=frozenset({"gdpr_art22", "sg_pdpa"}),
    )
    result = orch.evaluate(context=_ctx("EU", tenant_id="sg-tenant",
                                        trace_id="trace-3"),
                           tenant_config=cfg)
    # gdpr_art22 covers EU+UK so it selects on EU jurisdiction; sg_pdpa
    # does not.
    framework_ids = {d.framework_id for d in result.contributing_decisions}
    assert "sg_pdpa" not in framework_ids


def test_scenario_4_engine_error_fail_closed(event_log):
    orch = ComplianceOrchestrator([_erroring("hipaa")], event_log=event_log)
    cfg = TenantComplianceConfig(
        tenant_id="us", jurisdiction="US",
        enabled_frameworks=frozenset({"hipaa"}),
        block_on_engine_error=True,
    )
    result = orch.evaluate(context=_ctx("US", tenant_id="us",
                                        trace_id="trace-4"),
                           tenant_config=cfg)
    assert result.overall_state == "blocked_hard"
    assert result.quarantined == ("hipaa",)
    last = [r for r in event_log.get_events()
            if r.event_type == ORCHESTRATION_EVENT_TYPE][-1]
    assert last.payload["control_id"] == UCL_050_CONTROL_ID


def test_scenario_5_dashboard_readback(event_log):
    # Re-run S1 + S2 to populate, then read back via dashboard_queries.
    test_scenario_1_happy_path(event_log)
    test_scenario_2_blocking_engine_downgrades(event_log)

    s1 = list_decisions(event_log=event_log, tenant_id="eu-only",
                        framework_id="eu_ai_act_art9")
    assert len(s1) == 1
    assert s1[0]["aggregated"]["overall_state"] == "allowed"

    s2 = list_decisions(event_log=event_log, tenant_id="eu-uk",
                        framework_id="gdpr_art22")
    assert len(s2) == 1
    assert s2[0]["aggregated"]["blocked_by"] == ["gdpr_art22"]

    # Single-decision read-back
    detail = get_decision(event_log=event_log, decision_id=s2[0]["decision_id"])
    assert detail is not None
    assert detail["aggregated"]["overall_state"] == "blocked_with_path"


def test_load_tenant_config_from_fixture():
    fixture_dir = (Path(__file__).resolve().parents[1]
                   / "fixtures" / "tenant_compliance_config")
    cfg = load_tenant_config("ida-nz", config_dir=fixture_dir)
    assert cfg.tenant_id == "ida-nz"
    assert cfg.jurisdiction == "NZ"
    assert "nz_ipps" in cfg.enabled_frameworks


def test_list_frameworks_returns_tenant_enabled(event_log):
    cfg = TenantComplianceConfig(
        tenant_id="t", jurisdiction="EU",
        enabled_frameworks=frozenset({"gdpr_art22"}),
    )
    out = list_frameworks(event_log=event_log, tenant_id="t",
                          tenant_config=cfg)
    assert out[0]["framework_id"] == "gdpr_art22"
