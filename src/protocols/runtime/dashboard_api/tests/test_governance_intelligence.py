"""WQ-INTEL-B1: read-only governance-intelligence API (builder + pipeline + route).

Covers curation (anomalies/conflicts/pending proposals, tenant-filtered), the pipeline
delegation, the FastAPI route, and the NON-NEGOTIABLE invariant: the read path writes
nothing and never advances a pending proposal's state (never auto-approves/applies).
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.protocols.runtime.dashboard_api.governance_intelligence import build_governance_intelligence
from src.protocols.runtime.dashboard_api.pipeline import DashboardPipeline
from src.protocols.runtime.governance.intelligence.envelope import GovernedActionAssessment
from src.protocols.runtime.governance.intelligence.store import AssessmentStore
from src.protocols.runtime.governance.resilience.learning_lifecycle import (
    LearningReceiptLedger, submit_observation, promote_to_recommendation, promote_to_proposal,
)
from src.protocols.runtime.governance.resilience.learning_receipt import LearningState
from src.protocols.runtime.governance.resilience.store import ResilienceStore


def _assessment(action_id, *, org_id=None, anomaly=None, conflict=None, severity="none"):
    return GovernedActionAssessment(
        action_id=action_id, assessed_at="2026-06-03T00:00:00Z",
        situation={}, consequence={}, uncertainty={},
        conflict=conflict, anomaly=anomaly, summary_severity=severity, org_id=org_id,
    )


def _seed_pending_proposal(rstore, pid="P1"):
    obs, _ = submit_observation(proposal_id=pid, observation_author="miner",
                                pattern_source="governance-stream",
                                proposed_policy_delta={"rule": "tighten-X"},
                                reason="recurring", store=rstore)
    rec, _ = promote_to_recommendation(obs, actor_id="analyst", reason="worth it", store=rstore)
    prop, _ = promote_to_proposal(rec, actor_id="reviewer", reason="propose", store=rstore)
    return prop


@pytest.fixture
def stores(tmp_path):
    astore = AssessmentStore(tmp_path / "assessments.jsonl")
    rstore = ResilienceStore(tmp_path / "resilience")
    astore.append(_assessment("a1", org_id="org-A", anomaly={"kind": "spike"}, severity="elevated"))
    astore.append(_assessment("a2", org_id="org-A", conflict={"kind": "policy"}))
    astore.append(_assessment("b1", org_id="org-B"))
    _seed_pending_proposal(rstore)
    return astore, rstore


class TestBuilder:
    def test_curates_tenant_scoped_view(self, stores):
        astore, rstore = stores
        out = build_governance_intelligence(astore, rstore, org_id="org-A")
        assert out["org_id"] == "org-A"
        assert out["counts"] == {"assessments": 2, "anomalies": 1, "conflicts": 1, "pending_proposals": 1}
        assert out["anomalies"][0]["action_id"] == "a1"
        assert out["conflicts"][0]["action_id"] == "a2"
        assert out["pending_proposals"][0]["proposal_id"] == "P1"
        assert out["pending_proposals"][0]["current_state"] == "proposal"
        assert out["severity_histogram"]["elevated"] == 1

    def test_other_tenant_isolated(self, stores):
        astore, rstore = stores
        out = build_governance_intelligence(astore, rstore, org_id="org-B")
        assert out["counts"]["assessments"] == 1 and out["counts"]["anomalies"] == 0


class TestInvariantNeverMutatesFloorOrProposal:
    """The read path writes nothing and never advances a proposal (never auto-applies)."""

    def test_read_is_side_effect_free(self, stores):
        astore, rstore = stores
        learning_bytes_before = rstore.learning_path.read_bytes()
        state_before = LearningReceiptLedger(rstore).replay("P1").current_state

        build_governance_intelligence(astore, rstore, org_id="org-A")

        assert rstore.learning_path.read_bytes() == learning_bytes_before  # nothing written
        state_after = LearningReceiptLedger(rstore).replay("P1").current_state
        assert state_before == state_after == LearningState.proposal  # not auto-approved/applied


class TestPipelineMethod:
    def test_delegates_with_injected_stores(self, stores):
        astore, rstore = stores
        pipe = DashboardPipeline(None, None, None)  # method uses only injected stores
        out = pipe.get_governance_intelligence("org-A", assessment_store=astore, resilience_store=rstore)
        assert out["counts"]["pending_proposals"] == 1


class TestRoute:
    @pytest.fixture
    def client(self):
        pipe = MagicMock(spec=DashboardPipeline)
        pipe.get_governance_intelligence.return_value = {"org_id": "org-A", "counts": {"pending_proposals": 1}}
        with patch("runtime.dashboard_api.router.get_pipeline", return_value=pipe):
            from src.protocols.runtime.dashboard_api.router import router
            app = FastAPI()
            app.include_router(router)
            yield TestClient(app), pipe

    def test_returns_200(self, client):
        c, _ = client
        r = c.get("/api/v1/dashboard/governance-intelligence?org_id=org-A")
        assert r.status_code == 200
        assert r.json()["counts"]["pending_proposals"] == 1

    def test_returns_500_on_error(self, client):
        c, pipe = client
        pipe.get_governance_intelligence.side_effect = RuntimeError("boom")
        r = c.get("/api/v1/dashboard/governance-intelligence")
        assert r.status_code == 500 and "boom" in r.json()["detail"]

    def test_returns_400_on_value_error(self, client):
        c, pipe = client
        pipe.get_governance_intelligence.side_effect = ValueError("bad org")
        r = c.get("/api/v1/dashboard/governance-intelligence")
        assert r.status_code == 400 and "bad org" in r.json()["detail"]


# --------------------------------------------------------------------------- B2: ratification
from src.protocols.runtime.dashboard_api.governance_intelligence import ratify_proposal as _ratify_proposal
from src.protocols.runtime.governance.resilience.learning_receipt import AuthorityConflictError


class TestRatify:
    def test_approve_transitions_to_approved_not_applied(self, stores):
        _, rstore = stores
        out = _ratify_proposal(rstore, "P1", decision="approve", actor_id="authority", reason="ok", proposed_policy_delta={"rule": "tighten-X"})
        assert out["current_state"] == "approved"
        assert LearningReceiptLedger(rstore).replay("P1").current_state == LearningState.approved

    def test_reject_transitions_to_rejected(self, stores):
        _, rstore = stores
        out = _ratify_proposal(rstore, "P1", decision="reject", actor_id="authority", reason="no", proposed_policy_delta={"rule": "tighten-X"})
        assert out["current_state"] == "rejected"

    def test_approver_must_differ_from_author(self, stores):
        _, rstore = stores
        with pytest.raises(AuthorityConflictError):
            _ratify_proposal(rstore, "P1", decision="approve", actor_id="miner", reason="self", proposed_policy_delta={"rule": "tighten-X"})

    def test_invalid_decision_raises(self, stores):
        _, rstore = stores
        with pytest.raises(ValueError):
            _ratify_proposal(rstore, "P1", decision="maybe", actor_id="x", reason="", proposed_policy_delta={"rule": "tighten-X"})

    def test_floor_invariant_approve_never_applies(self, stores):
        _, rstore = stores
        _ratify_proposal(rstore, "P1", decision="approve", actor_id="authority", reason="ok", proposed_policy_delta={"rule": "tighten-X"})
        # approved is NOT applied; apply_approved (sole path to 'applied') is never called here
        assert LearningReceiptLedger(rstore).replay("P1").current_state != LearningState.applied


class TestRatifyRoutes:
    @pytest.fixture
    def client(self):
        pipe = MagicMock(spec=DashboardPipeline)
        with patch("runtime.dashboard_api.router.get_pipeline", return_value=pipe):
            from src.protocols.runtime.dashboard_api.router import router
            app = FastAPI()
            app.include_router(router)
            yield TestClient(app), pipe

    def test_approve_200(self, client):
        c, pipe = client
        pipe.ratify_proposal.return_value = {"proposal_id": "P1", "current_state": "approved"}
        r = c.post("/api/v1/dashboard/governance-intelligence/proposals/P1/approve",
                   json={"approver_id": "authority", "reason": "ok"})
        assert r.status_code == 200 and r.json()["current_state"] == "approved"

    def test_approve_author_conflict_409(self, client):
        c, pipe = client
        pipe.ratify_proposal.side_effect = AuthorityConflictError("approver must differ")
        r = c.post("/api/v1/dashboard/governance-intelligence/proposals/P1/approve",
                   json={"approver_id": "miner", "reason": "x"})
        assert r.status_code == 409

    def test_reject_200(self, client):
        c, pipe = client
        pipe.ratify_proposal.return_value = {"proposal_id": "P1", "current_state": "rejected"}
        r = c.post("/api/v1/dashboard/governance-intelligence/proposals/P1/reject",
                   json={"actor_id": "authority", "reason": "no"})
        assert r.status_code == 200 and r.json()["current_state"] == "rejected"
