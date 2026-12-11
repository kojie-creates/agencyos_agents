"""
Provability Score REST API — WQ-UNI-282.

Exposes GET /api/v1/controls/{control_id}/provability.

Thin transport layer — all business logic delegates to ProvabilityScorer.

Endpoints
---------
GET /api/v1/controls/{control_id}/provability
    Returns a ProvabilityReport JSON for the given control_id.
    200 — ProvabilityReport JSON.
    404 — control_id not found in UCL registry.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    ProvabilityInput,
    ProvabilityReport,
    ProvabilityScorer,
)


# ---------------------------------------------------------------------------
# Pydantic response model
# ---------------------------------------------------------------------------


class ProvabilityReportResponse(BaseModel):
    """JSON shape for GET /api/v1/controls/{control_id}/provability response."""

    control_id: str
    composite_score: float
    sub_scores: Dict[str, float]
    computed_at: str
    threshold_breach: bool
    threshold: float

    @classmethod
    def from_report(cls, report: ProvabilityReport) -> "ProvabilityReportResponse":
        return cls(
            control_id=report.control_id,
            composite_score=report.composite_score,
            sub_scores=dict(report.sub_scores),
            computed_at=report.computed_at,
            threshold_breach=report.threshold_breach,
            threshold=report.threshold,
        )


# ---------------------------------------------------------------------------
# App factory — allows callers to inject a custom scorer for testing
# ---------------------------------------------------------------------------


def create_provability_app(
    scorer: Optional[ProvabilityScorer] = None,
) -> FastAPI:
    """
    Create and return a FastAPI application for the provability endpoint.

    Parameters
    ----------
    scorer:
        Optional ProvabilityScorer to use. If None, a default scorer is
        constructed using the environment-configured threshold.
    """
    app = FastAPI(
        title="OBEXGATE Provability API",
        description="Posture provability score per UCL control (WQ-UNI-282).",
        version="1.0.0",
    )

    _scorer: ProvabilityScorer = scorer or ProvabilityScorer()

    @app.get(
        "/api/v1/controls/{control_id}/provability",
        response_model=ProvabilityReportResponse,
        summary="Get provability score for a UCL control",
        responses={
            200: {"description": "ProvabilityReport for the requested control"},
            404: {"description": "Control not found in UCL registry"},
        },
    )
    def get_provability(control_id: str) -> ProvabilityReportResponse:
        """
        Return the composite provability score and sub-scores for a control.

        - **control_id**: UCL control identifier (e.g. ``UCL-001``).
        """
        try:
            report = _scorer.get_provability_score(
                control_id=control_id,
                inputs=ProvabilityInput(),
            )
        except KeyError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Control '{control_id}' not found in UCL registry.",
            )
        return ProvabilityReportResponse.from_report(report)

    return app
