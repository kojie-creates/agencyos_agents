"""WQ-UI-110c: Evidence hashes by trace_id REST endpoint.

Exposes ``GET /v1/audit/evidence-by-trace/{trace_id}`` for super-admin-gated
evidence hash retrieval.

Resolution path:
    trace_id -> decision_id (via chain_store.find_by_trace_id)
    decision_id -> TruthRecord (via decision_artifact_store.get_truth)
    TruthRecord -> evidence_hashes

Auth: requires ``app.state.witness_super_admin_check(request) -> bool``.
The default check rejects all requests; production wires the dashboard's
super-admin gate.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


_log = logging.getLogger("runtime.audit.evidence_rest")


ERR_EVIDENCE_NOT_AUTHORIZED = "ERR_EVIDENCE_NOT_AUTHORIZED"
ERR_EVIDENCE_PERSISTENCE_UNAVAILABLE = "ERR_EVIDENCE_PERSISTENCE_UNAVAILABLE"


def _super_admin_check(request: Request) -> bool:
    """Check super-admin status via app.state, same pattern as witness rest_api."""
    check: Callable[[Request], bool] = getattr(
        request.app.state, "witness_super_admin_check", _default_super_admin_check
    )
    return check(request)


def _default_super_admin_check(_request: Request) -> bool:
    """Fail-closed default. Production wires a real check via app.state."""
    return False


def _build_evidence_response(
    trace_id: str,
    decision_id: str | None,
    evidence_hashes: list[str],
) -> dict[str, Any]:
    """Compose the evidence-by-trace response schema."""
    return {
        "trace_id": trace_id,
        "decision_id": decision_id,
        "evidence_hashes": evidence_hashes,
    }


def register_evidence_routes(app: FastAPI) -> None:
    """Mount the evidence REST surface on ``app``.

    Idempotent in practice — FastAPI rejects duplicate routes at startup,
    so the caller is responsible for invoking once per ``create_app``.
    """

    @app.get(
        "/v1/audit/evidence-by-trace/{trace_id}",
        summary="Get evidence hashes by trace_id",
    )
    async def get_evidence_by_trace(
        trace_id: str, request: Request
    ) -> JSONResponse:
        """Resolve trace_id to evidence hashes.

        Resolution path:
            trace_id -> decision_id (via chain_store)
            decision_id -> TruthRecord (via decision_artifact_store)
            TruthRecord -> evidence_hashes

        Returns:
            200 — {trace_id, decision_id, evidence_hashes}
            403 — not super-admin
            503 — persistence unavailable
        """
        if not _super_admin_check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_EVIDENCE_NOT_AUTHORIZED},
            )

        artifact_store = getattr(
            request.app.state, "decision_artifact_store", None
        )
        chain_store = getattr(request.app.state, "chain_store", None)

        if artifact_store is None or chain_store is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "error": ERR_EVIDENCE_PERSISTENCE_UNAVAILABLE,
                },
            )

        try:
            chain = chain_store.find_by_trace_id(trace_id)
            decision_id = (
                getattr(chain, "decision_id", None) if chain else None
            )

            hashes: list[str] = []
            if decision_id:
                truth = artifact_store.get_truth(decision_id)
                if truth is not None:
                    hashes = list(truth.evidence_hashes)

            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content=_build_evidence_response(
                    trace_id=trace_id,
                    decision_id=decision_id,
                    evidence_hashes=hashes,
                ),
            )
        except Exception as exc:  # noqa: BLE001
            _log.exception(
                "audit.evidence.by_trace_failed",
                extra={
                    "trace_id": trace_id,
                    "exception_class": type(exc).__name__,
                },
            )
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_EVIDENCE_PERSISTENCE_UNAVAILABLE},
            )
