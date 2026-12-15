"""WQ-UNI-3148 — wiring tests."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.regulatory_engagement import (
    EngagementStatus,
    EngagementType,
    EngagementWorkflowService,
    default_engagement_service,
    _reset_default_engagement_service,
)
from src.protocols.runtime.regulatory_engagement.audited_workflow import (
    AuditedEngagementWorkflowService,
    WITNESS_LOG_RELPATH,
)


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------


def test_default_engagement_service_singleton():
    _reset_default_engagement_service()
    a = default_engagement_service()
    b = default_engagement_service()
    assert a is b
    assert isinstance(a, EngagementWorkflowService)


def test_reset_default_engagement_service():
    _reset_default_engagement_service()
    a = default_engagement_service()
    _reset_default_engagement_service()
    b = default_engagement_service()
    assert a is not b


# ---------------------------------------------------------------------------
# Audited workflow wrapper — emits Witness JSONL
# ---------------------------------------------------------------------------


def _read_events(witness_path: Path) -> list[dict]:
    if not witness_path.exists():
        return []
    return [json.loads(line) for line in witness_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_audited_open_advance_link_resolve_emit_events(tmp_path):
    from src.protocols.runtime.regulatory_engagement.store import (
        EngagementStore,
        EngagementArtifactLinkStore,
        EngagementStatusEventStore,
    )

    svc = AuditedEngagementWorkflowService(
        engagement_store=EngagementStore(),
        link_store=EngagementArtifactLinkStore(),
        event_store=EngagementStatusEventStore(),
        project_root=tmp_path,
    )
    eng = svc.open_engagement(
        engagement_type=EngagementType.inquiry,
        regulator="EU-AI-OFFICE",
        subject="Q on Art 9",
        description="d",
        received_by="actor1",
    )
    svc.advance_status(
        engagement_id=eng.engagement_id,
        to_status=EngagementStatus.in_progress,
        actor="actor1",
    )
    svc.link_artifact(
        engagement_id=eng.engagement_id,
        artifact_id="EV-1",
        artifact_type="evidence",
        description="x",
        linked_by="actor1",
    )
    svc.resolve_engagement(
        engagement_id=eng.engagement_id,
        actor="actor1",
        outcome_summary="resolved ok",
    )

    events = _read_events(tmp_path / WITNESS_LOG_RELPATH)
    types = [e["event_type"] for e in events]
    assert "regulatory_engagement.opened" in types
    assert "regulatory_engagement.status_changed" in types
    assert "regulatory_engagement.artifact_linked" in types
    # resolve produces a status_changed
    assert types.count("regulatory_engagement.status_changed") >= 2
    for e in events:
        assert e["ticket_ref"] == "WQ-UNI-3148"
        assert "event_id" in e and "emitted_at" in e


# ---------------------------------------------------------------------------
# PRISM engagement-state block
# ---------------------------------------------------------------------------


def test_prism_engagement_state_block_empty():
    _reset_default_engagement_service()
    from src.protocols.runtime.prism.api.engagement_state import build_engagement_state_block

    block = build_engagement_state_block()
    assert block["total"] == 0
    assert block["open_engagements"] == []
    assert block["by_status"] == {}
    assert block["filter_regulator"] is None


def test_prism_engagement_state_block_with_records():
    _reset_default_engagement_service()
    svc = default_engagement_service()
    svc.open_engagement(
        engagement_type=EngagementType.inquiry,
        regulator="EU-AI-OFFICE",
        subject="s1",
        description="d",
        received_by="a",
    )
    e2 = svc.open_engagement(
        engagement_type=EngagementType.audit_challenge,
        regulator="FCA-UK",
        subject="s2",
        description="d",
        received_by="a",
    )
    svc.advance_status(
        engagement_id=e2.engagement_id,
        to_status=EngagementStatus.in_progress,
        actor="a",
    )
    from src.protocols.runtime.prism.api.engagement_state import build_engagement_state_block

    block = build_engagement_state_block()
    assert block["total"] == 2
    # filter
    block_f = build_engagement_state_block(regulator="FCA-UK")
    assert block_f["total"] == 1
    assert block_f["filter_regulator"] == "FCA-UK"
    assert block_f["open_engagements"][0]["regulator"] == "FCA-UK"
    # by_status counts
    assert block["by_status"]["open"] >= 1
    assert block["by_status"]["in_progress"] >= 1


def test_prism_engagement_state_block_explicit_service():
    from src.protocols.runtime.regulatory_engagement.store import (
        EngagementStore,
        EngagementArtifactLinkStore,
        EngagementStatusEventStore,
    )
    from src.protocols.runtime.prism.api.engagement_state import build_engagement_state_block

    svc = EngagementWorkflowService(
        engagement_store=EngagementStore(),
        link_store=EngagementArtifactLinkStore(),
        event_store=EngagementStatusEventStore(),
    )
    svc.open_engagement(
        engagement_type=EngagementType.inquiry,
        regulator="X",
        subject="s",
        description="d",
        received_by="a",
    )
    block = build_engagement_state_block(svc)
    assert block["total"] == 1


# ---------------------------------------------------------------------------
# Compliance orchestrator hook
# ---------------------------------------------------------------------------


def _make_orchestrator(engagement_service=None, regulator=None):
    from src.protocols.runtime.compliance.orchestrator.compliance_orchestrator import ComplianceOrchestrator

    event_log = MagicMock()
    return ComplianceOrchestrator(
        descriptors=[],
        event_log=event_log,
        engagement_service=engagement_service,
        engagement_regulator=regulator,
    ), event_log


def test_orchestrator_no_engagement_service_no_open():
    orch, _ = _make_orchestrator()
    aggregated = MagicMock()
    aggregated.overall_state = "blocked_hard"
    aggregated.blocked_by = ()
    ctx = MagicMock(trace_id="T")
    tcfg = MagicMock(tenant_id="org-1")
    assert orch._maybe_open_engagement(aggregated, context=ctx, tenant_config=tcfg) is None


def test_orchestrator_no_regulator_no_open():
    _reset_default_engagement_service()
    svc = default_engagement_service()
    orch, _ = _make_orchestrator(engagement_service=svc, regulator=None)
    aggregated = MagicMock()
    aggregated.overall_state = "blocked_hard"
    aggregated.blocked_by = ()
    ctx = MagicMock(trace_id="T")
    tcfg = MagicMock(tenant_id="org-1")
    assert orch._maybe_open_engagement(aggregated, context=ctx, tenant_config=tcfg) is None


def test_orchestrator_allowed_no_open():
    _reset_default_engagement_service()
    svc = default_engagement_service()
    orch, _ = _make_orchestrator(engagement_service=svc, regulator="EU-AI-OFFICE")
    aggregated = MagicMock()
    aggregated.overall_state = "allowed"
    aggregated.blocked_by = ()
    ctx = MagicMock(trace_id="T")
    tcfg = MagicMock(tenant_id="org-1")
    assert orch._maybe_open_engagement(aggregated, context=ctx, tenant_config=tcfg) is None


def test_orchestrator_blocked_with_path_opens_engagement():
    _reset_default_engagement_service()
    svc = default_engagement_service()
    orch, _ = _make_orchestrator(engagement_service=svc, regulator="EU-AI-OFFICE")
    aggregated = MagicMock()
    aggregated.overall_state = "blocked_with_path"
    aggregated.blocked_by = ("eu_ai_act",)
    ctx = MagicMock(trace_id="T-1")
    tcfg = MagicMock(tenant_id="org-1")
    eng_id = orch._maybe_open_engagement(aggregated, context=ctx, tenant_config=tcfg)
    assert eng_id is not None
    eng = svc.get_engagement(eng_id)
    assert eng is not None
    assert eng.engagement_type == EngagementType.audit_challenge
    assert eng.regulator == "EU-AI-OFFICE"
    assert "eu_ai_act" in eng.subject


def test_orchestrator_blocked_hard_engine_error_opens_with_engine_error_label():
    _reset_default_engagement_service()
    svc = default_engagement_service()
    orch, _ = _make_orchestrator(engagement_service=svc, regulator="EU-AI-OFFICE")
    aggregated = MagicMock()
    aggregated.overall_state = "blocked_hard"
    aggregated.blocked_by = ()
    ctx = MagicMock(trace_id="T-2")
    tcfg = MagicMock(tenant_id="org-2")
    eng_id = orch._maybe_open_engagement(aggregated, context=ctx, tenant_config=tcfg)
    assert eng_id is not None
    eng = svc.get_engagement(eng_id)
    assert "engine_error" in eng.subject
