"""WQ-UNI-3149 — DisputeEngagementBridge wiring tests."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.protocols.runtime.regulatory_engagement import (
    EngagementStatus,
    EngagementStore,
    EngagementArtifactLinkStore,
    EngagementStatusEventStore,
    EngagementWorkflowService,
    _reset_default_engagement_service,
)
from src.protocols.runtime.regulatory_interpretation import (
    DisputeEngagementBridge,
    DisputeStatus,
    DisputeStore,
    InterpretationDispute,
    InterpretationStatus,
    InterpretationStore,
    RegulatoryInterpretation,
    _reset_default_dispute_bridge,
    default_dispute_bridge,
    default_dispute_store,
)
from src.protocols.runtime.prism.api.engagement_state import build_dispute_state_block


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _mk_dispute(dispute_id="d-1", interp_id="i-1", status=DisputeStatus.open):
    return InterpretationDispute(
        dispute_id=dispute_id,
        interpretation_id=interp_id,
        status=status,
        raised_by="regulator-x",
        raised_at="2026-05-01T00:00:00+00:00",
        dispute_reason="Article 9 interpretation contested",
    )


def _mk_interp(interp_id="i-1", framework="EU-AI-ACT"):
    return RegulatoryInterpretation(
        interpretation_id=interp_id,
        framework=framework,
        policy_id="POL-001",
        rule_id="GOV-R001",
        control_id="C-001",
        status=InterpretationStatus.approved,
        version="1.0.0",
        previous_interpretation_id=None,
        interpretation_text="…",
        interpreted_by="legal-1",
        interpreted_at="2026-05-01T00:00:00+00:00",
    )


def _fresh_engagement_service():
    return EngagementWorkflowService(
        engagement_store=EngagementStore(),
        link_store=EngagementArtifactLinkStore(),
        event_store=EngagementStatusEventStore(),
    )


@pytest.fixture(autouse=True)
def _reset_singletons():
    _reset_default_dispute_bridge()
    _reset_default_engagement_service()
    yield
    _reset_default_dispute_bridge()
    _reset_default_engagement_service()


# --------------------------------------------------------------------------- #
# Bridge — open / resolve happy paths
# --------------------------------------------------------------------------- #


def test_on_dispute_opened_creates_compliance_dispute_engagement_and_link(tmp_path):
    ds, istore = DisputeStore(), InterpretationStore()
    ds.add(_mk_dispute())
    istore.add(_mk_interp())
    eng = _fresh_engagement_service()
    bridge = DisputeEngagementBridge(
        dispute_store=ds, interp_store=istore,
        engagement_service=eng, project_root=tmp_path,
    )

    eng_id = bridge.on_dispute_opened(
        "d-1", regulator="EU-AI-OFFICE", received_by="compliance-1",
    )

    rec = eng.get_engagement(eng_id)
    assert rec.engagement_type.value == "compliance_dispute"
    assert rec.status == EngagementStatus.open
    links = eng.get_artifact_links(eng_id)
    assert len(links) == 1
    assert links[0].artifact_type == "interpretation_dispute"
    assert links[0].artifact_id == "d-1"
    assert bridge.get_engagement_for_dispute("d-1") == eng_id


def test_on_dispute_opened_with_framework_triggers_revalidation(tmp_path):
    ds, istore = DisputeStore(), InterpretationStore()
    ds.add(_mk_dispute())
    istore.add(_mk_interp())
    framework_store = object()  # placeholder; revalidation_service is injected
    triggered = {}

    class FakeReval:
        def handle_dispute_opened(self, *, dispute_id, framework_id):
            triggered["dispute_id"] = dispute_id
            triggered["framework_id"] = framework_id
            return object()

    bridge = DisputeEngagementBridge(
        dispute_store=ds, interp_store=istore,
        framework_store=framework_store,
        engagement_service=_fresh_engagement_service(),
        revalidation_service=FakeReval(),
        project_root=tmp_path,
    )

    bridge.on_dispute_opened(
        "d-1", regulator="EU-AI-OFFICE",
        received_by="compliance-1", framework_id="fw-1", subject="custom",
    )
    assert triggered == {"dispute_id": "d-1", "framework_id": "fw-1"}


def test_on_dispute_opened_unknown_dispute_raises(tmp_path):
    bridge = DisputeEngagementBridge(
        dispute_store=DisputeStore(), interp_store=InterpretationStore(),
        engagement_service=_fresh_engagement_service(),
        project_root=tmp_path,
    )
    with pytest.raises(ValueError):
        bridge.on_dispute_opened("missing", regulator="r", received_by="u")


def test_on_dispute_resolved_advances_engagement(tmp_path):
    ds = DisputeStore()
    ds.add(_mk_dispute())
    eng = _fresh_engagement_service()
    bridge = DisputeEngagementBridge(
        dispute_store=ds, interp_store=InterpretationStore(),
        engagement_service=eng, project_root=tmp_path,
    )
    eng_id = bridge.on_dispute_opened(
        "d-1", regulator="EU-AI-OFFICE", received_by="c",
    )
    bridge.on_dispute_resolved("d-1", actor="c", outcome_summary="done")
    assert eng.get_engagement(eng_id).status == EngagementStatus.resolved


def test_on_dispute_resolved_unknown_dispute_raises(tmp_path):
    bridge = DisputeEngagementBridge(
        dispute_store=DisputeStore(), interp_store=InterpretationStore(),
        engagement_service=_fresh_engagement_service(),
        project_root=tmp_path,
    )
    with pytest.raises(KeyError):
        bridge.on_dispute_resolved("nope", actor="u", outcome_summary="x")


def test_get_engagement_for_dispute_returns_none_when_not_opened(tmp_path):
    bridge = DisputeEngagementBridge(
        dispute_store=DisputeStore(), interp_store=InterpretationStore(),
        engagement_service=_fresh_engagement_service(),
        project_root=tmp_path,
    )
    assert bridge.get_engagement_for_dispute("anything") is None


def test_list_open_disputes_snapshot(tmp_path):
    ds = DisputeStore()
    ds.add(_mk_dispute("d-1"))
    ds.add(_mk_dispute("d-2"))
    bridge = DisputeEngagementBridge(
        dispute_store=ds, interp_store=InterpretationStore(),
        engagement_service=_fresh_engagement_service(),
        project_root=tmp_path,
    )
    bridge.on_dispute_opened("d-1", regulator="r", received_by="u")
    bridge.on_dispute_opened("d-2", regulator="r", received_by="u")
    snap = bridge.list_open_disputes()
    assert set(snap.keys()) == {"d-1", "d-2"}


def test_constructor_auto_builds_revalidation_service_when_framework_store_given():
    ds, istore = DisputeStore(), InterpretationStore()
    bridge = DisputeEngagementBridge(
        dispute_store=ds, interp_store=istore,
        framework_store=object(),
        engagement_service=_fresh_engagement_service(),
    )
    # Internal: revalidation_service should be auto-constructed.
    assert bridge._reval is not None  # noqa: SLF001


# --------------------------------------------------------------------------- #
# Witness emission
# --------------------------------------------------------------------------- #


def _read_witness(tmp_path: Path):
    fp = tmp_path / "runtime_state" / "witness_events.jsonl"
    if not fp.exists():
        return []
    return [json.loads(line) for line in fp.read_text(encoding="utf-8").splitlines() if line]


def test_witness_emits_opened_and_resolved(tmp_path):
    ds = DisputeStore()
    ds.add(_mk_dispute())
    eng = _fresh_engagement_service()
    bridge = DisputeEngagementBridge(
        dispute_store=ds, interp_store=InterpretationStore(),
        engagement_service=eng, project_root=tmp_path,
    )
    bridge.on_dispute_opened("d-1", regulator="r", received_by="u")
    bridge.on_dispute_resolved("d-1", actor="u", outcome_summary="done")
    events = _read_witness(tmp_path)
    types = [e["event_type"] for e in events]
    assert "regulatory_dispute.opened" in types
    assert "regulatory_dispute.resolved" in types
    opened = next(e for e in events if e["event_type"] == "regulatory_dispute.opened")
    assert opened["dispute_id"] == "d-1"
    assert opened["ticket_ref"] == "WQ-UNI-3149"


def test_emit_dispute_event_soft_fails_on_write_error(tmp_path):
    from src.protocols.runtime.witness import emitter

    with patch("runtime.witness.emitter.open", side_effect=OSError("boom")):
        eid = emitter.emit_dispute_event(
            event_type="regulatory_dispute.opened",
            dispute_id="d", engagement_id="e",
            framework_id=None, interpretation_id=None,
            status="open", revalidation_triggered=False,
            project_root=tmp_path,
        )
    assert isinstance(eid, str) and len(eid) > 0


# --------------------------------------------------------------------------- #
# Singletons
# --------------------------------------------------------------------------- #


def test_default_dispute_bridge_is_singleton():
    a = default_dispute_bridge()
    b = default_dispute_bridge()
    assert a is b
    assert default_dispute_store() is default_dispute_store()


def test_reset_default_dispute_bridge_creates_new():
    a = default_dispute_bridge()
    _reset_default_dispute_bridge()
    b = default_dispute_bridge()
    assert a is not b


# --------------------------------------------------------------------------- #
# PRISM dispute_state block
# --------------------------------------------------------------------------- #


def test_build_dispute_state_block_empty_uses_singletons():
    block = build_dispute_state_block()
    assert block == {
        "open_disputes": [],
        "by_status": {},
        "total": 0,
        "filter_framework": None,
    }


def test_build_dispute_state_block_populated(tmp_path):
    ds = DisputeStore()
    istore = InterpretationStore()
    istore.add(_mk_interp("i-1", "EU-AI-ACT"))
    istore.add(_mk_interp("i-2", "UK-FCA"))
    ds.add(_mk_dispute("d-1", "i-1", DisputeStatus.open))
    ds.add(_mk_dispute("d-2", "i-2", DisputeStatus.under_review))
    ds.add(_mk_dispute("d-3", "i-1", DisputeStatus.resolved))
    eng = _fresh_engagement_service()
    bridge = DisputeEngagementBridge(
        dispute_store=ds, interp_store=istore,
        engagement_service=eng, project_root=tmp_path,
    )
    bridge.on_dispute_opened("d-1", regulator="EU-AI-OFFICE", received_by="u")

    block = build_dispute_state_block(
        bridge=bridge, dispute_store=ds, interpretation_store=istore,
    )
    assert block["total"] == 3
    assert block["by_status"] == {"open": 1, "under_review": 1, "resolved": 1}
    ids = {d["dispute_id"] for d in block["open_disputes"]}
    assert ids == {"d-1", "d-2"}
    d1 = next(d for d in block["open_disputes"] if d["dispute_id"] == "d-1")
    assert d1["engagement_id"] is not None
    assert d1["framework"] == "EU-AI-ACT"


def test_build_dispute_state_block_framework_filter(tmp_path):
    ds = DisputeStore()
    istore = InterpretationStore()
    istore.add(_mk_interp("i-1", "EU-AI-ACT"))
    istore.add(_mk_interp("i-2", "UK-FCA"))
    ds.add(_mk_dispute("d-1", "i-1", DisputeStatus.open))
    ds.add(_mk_dispute("d-2", "i-2", DisputeStatus.open))
    bridge = DisputeEngagementBridge(
        dispute_store=ds, interp_store=istore,
        engagement_service=_fresh_engagement_service(),
        project_root=tmp_path,
    )
    block = build_dispute_state_block(
        bridge=bridge, dispute_store=ds,
        framework="EU-AI-ACT", interpretation_store=istore,
    )
    ids = {d["dispute_id"] for d in block["open_disputes"]}
    assert ids == {"d-1"}
    assert block["filter_framework"] == "EU-AI-ACT"
