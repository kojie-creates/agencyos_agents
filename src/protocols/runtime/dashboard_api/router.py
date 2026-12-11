"""Dashboard API router — MOCK-BR-003.

FastAPI REST endpoints for board-governance dashboard data.

Endpoints:
  GET /api/v1/dashboard/overview          — Executive summary
  GET /api/v1/dashboard/coverage          — Per-framework coverage map
  GET /api/v1/dashboard/coverage/{fw}     — Per-framework detail
  GET /api/v1/dashboard/gaps              — Gap analysis
  GET /api/v1/dashboard/alerts            — Drift detection alerts
  GET /api/v1/dashboard/evidence-summary  — Aggregated evidence summary
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.protocols.runtime.dashboard_api.pipeline import get_pipeline

router = APIRouter(prefix="/api/v1/dashboard")


# WQ-INTEL-B2: human-ratification request bodies.
class _ApproveBody(BaseModel):
    approver_id: str
    reason: str = ""
    proposed_policy_delta: dict = {}


class _RejectBody(BaseModel):
    actor_id: str
    reason: str = ""
    proposed_policy_delta: dict = {}


@router.get("/overview")
def get_overview():
    """Return the executive compliance summary."""
    try:
        return get_pipeline().get_overview()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/coverage")
def get_coverage():
    """Return the per-framework coverage map."""
    try:
        return get_pipeline().get_coverage()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/coverage/{framework_id}")
def get_coverage_detail(framework_id: str):
    """Return per-framework coverage detail with requirement breakdown."""
    try:
        return get_pipeline().get_coverage_detail(framework_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/gaps")
def get_gaps():
    """Return enriched gap analysis (frameworks with no active controls)."""
    try:
        return get_pipeline().get_gaps()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/alerts")
def get_alerts():
    """Return drift-detection alerts (new/resolved gaps since last check)."""
    try:
        return get_pipeline().get_alerts()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/evidence-summary")
def get_evidence_summary():
    """Return aggregated evidence summary across all frameworks."""
    try:
        return get_pipeline().get_evidence_summary()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Risk endpoints (MOCK-BR-004)
# ---------------------------------------------------------------------------

@router.get("/risk/overview")
def get_risk_overview():
    """Return aggregate risk posture by framework."""
    try:
        return get_pipeline().get_risk_overview()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/risk/drift-alerts")
def get_drift_alerts():
    """Return recent drift detection alerts."""
    try:
        return get_pipeline().get_drift_alerts()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/risk/regulatory-changes")
def get_regulatory_changes():
    """Return recent regulatory landscape changes."""
    try:
        return get_pipeline().get_regulatory_changes()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/risk/{framework_id}")
def get_risk_detail(framework_id: str):
    """Return per-control risk scores for a framework."""
    try:
        return get_pipeline().get_risk_detail(framework_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/governance-intelligence")
def get_governance_intelligence(org_id: str | None = None):
    """WQ-INTEL-B1: curated read-only governance-intelligence view (anomalies, conflicts,
    pending policy-refinement proposals) for a human authority, optionally per tenant."""
    try:
        return get_pipeline().get_governance_intelligence(org_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def _ratify(proposal_id: str, *, decision: str, actor_id: str, reason: str, delta: dict):
    """WQ-INTEL-B2: shared ratification call. Author/transition conflicts → 409."""
    from src.protocols.runtime.governance.resilience.learning_receipt import (
        AuthorityConflictError, IllegalTransitionError, ProposalNotFoundError, PayloadMutationError,
    )
    try:
        return get_pipeline().ratify_proposal(
            proposal_id, decision=decision, actor_id=actor_id, reason=reason,
            proposed_policy_delta=delta)
    except (AuthorityConflictError, IllegalTransitionError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ValueError, ProposalNotFoundError, PayloadMutationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/governance-intelligence/proposals/{proposal_id}/approve")
def approve_proposal_route(proposal_id: str, body: _ApproveBody):
    """WQ-INTEL-B2: human approves a pending policy-refinement proposal (ledger only)."""
    return _ratify(proposal_id, decision="approve", actor_id=body.approver_id,
                   reason=body.reason, delta=body.proposed_policy_delta)


@router.post("/governance-intelligence/proposals/{proposal_id}/reject")
def reject_proposal_route(proposal_id: str, body: _RejectBody):
    """WQ-INTEL-B2: human rejects a pending policy-refinement proposal (ledger only)."""
    return _ratify(proposal_id, decision="reject", actor_id=body.actor_id,
                   reason=body.reason, delta=body.proposed_policy_delta)
