"""WQ-UNI-3206: Reflect REST API surface.

Exposes Reflect artefacts (drift signals, trust scores, etc.) as read-only
REST endpoints for dashboard consumption. Follows the same mount pattern as
``runtime/witness/rest_api.py``.

Auth: requires ``app.state.reflect_super_admin_check(request) -> bool``.
The default check rejects all requests; production wires the dashboard's
super-admin gate.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

_log = logging.getLogger("runtime.reflect.rest_api")

ERR_REFLECT_NOT_AUTHORIZED = "ERR_REFLECT_NOT_AUTHORIZED"
ERR_REFLECT_PERSISTENCE_UNAVAILABLE = "ERR_REFLECT_PERSISTENCE_UNAVAILABLE"


def _default_super_admin_check(_request: Request) -> bool:
    """Fail-closed default. Production wires a real check via app.state."""
    return False


def register_reflect_routes(app: FastAPI) -> None:
    """Mount the Reflect REST surface on ``app``.

    Idempotent in practice — FastAPI rejects duplicate routes at startup.
    """

    def _check(request: Request) -> bool:
        check: Callable[[Request], bool] = getattr(
            app.state, "reflect_super_admin_check", _default_super_admin_check
        )
        return check(request)

    def _get_persistence(request: Request) -> Any:
        persistence = getattr(app.state, "reflect_persistence", None)
        if persistence is None:
            return None
        return persistence

    # -- endpoints ------------------------------------------------------------

    @app.get("/v1/reflect/drift", summary="Recent drift signals")
    async def get_drift_signals(request: Request) -> JSONResponse:
        if not _check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_REFLECT_NOT_AUTHORIZED},
            )
        persistence = _get_persistence(request)
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_REFLECT_PERSISTENCE_UNAVAILABLE},
            )
        agent = request.query_params.get("agent_id")
        records = persistence.query_artefacts(
            artefact_type="drift_signal",
            agent_id=agent,
            limit=int(request.query_params.get("limit", "100")),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=records)

    @app.get("/v1/reflect/trust", summary="Recent trust scores")
    async def get_trust_scores(request: Request) -> JSONResponse:
        if not _check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_REFLECT_NOT_AUTHORIZED},
            )
        persistence = _get_persistence(request)
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_REFLECT_PERSISTENCE_UNAVAILABLE},
            )
        agent = request.query_params.get("agent_id")
        records = persistence.query_artefacts(
            artefact_type="trust_score",
            agent_id=agent,
            limit=int(request.query_params.get("limit", "100")),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=records)

    @app.get("/v1/reflect/incidents", summary="Recent incident retrospectives")
    async def get_incidents(request: Request) -> JSONResponse:
        if not _check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_REFLECT_NOT_AUTHORIZED},
            )
        persistence = _get_persistence(request)
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_REFLECT_PERSISTENCE_UNAVAILABLE},
            )
        records = persistence.query_artefacts(
            artefact_type="incident_retrospective",
            limit=int(request.query_params.get("limit", "100")),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=records)

    @app.get("/v1/reflect/patterns", summary="Recent intelligence patterns")
    async def get_patterns(request: Request) -> JSONResponse:
        if not _check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_REFLECT_NOT_AUTHORIZED},
            )
        persistence = _get_persistence(request)
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_REFLECT_PERSISTENCE_UNAVAILABLE},
            )
        records = persistence.query_artefacts(
            artefact_type="intelligence_pattern",
            limit=int(request.query_params.get("limit", "100")),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=records)

    @app.get("/v1/reflect/feedback", summary="Recent policy feedback")
    async def get_feedback(request: Request) -> JSONResponse:
        if not _check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_REFLECT_NOT_AUTHORIZED},
            )
        persistence = _get_persistence(request)
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_REFLECT_PERSISTENCE_UNAVAILABLE},
            )
        records = persistence.query_artefacts(
            artefact_type="policy_feedback",
            limit=int(request.query_params.get("limit", "100")),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=records)

    @app.get("/v1/reflect/model-refresh", summary="Recent model refresh events")
    async def get_model_refresh(request: Request) -> JSONResponse:
        if not _check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_REFLECT_NOT_AUTHORIZED},
            )
        persistence = _get_persistence(request)
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_REFLECT_PERSISTENCE_UNAVAILABLE},
            )
        records = persistence.query_artefacts(
            artefact_type="model_refresh_event",
            limit=int(request.query_params.get("limit", "100")),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=records)

    @app.get("/v1/reflect/reviewer-drift", summary="Recent reviewer drift signals")
    async def get_reviewer_drift(request: Request) -> JSONResponse:
        if not _check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_REFLECT_NOT_AUTHORIZED},
            )
        persistence = _get_persistence(request)
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_REFLECT_PERSISTENCE_UNAVAILABLE},
            )
        reviewer = request.query_params.get("reviewer_id")
        records = persistence.query_artefacts(
            artefact_type="reviewer_drift",
            agent_id=reviewer,
            limit=int(request.query_params.get("limit", "100")),
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=records)
