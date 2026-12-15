"""WQ-UNI-3197: Witness REST API surface (Arbiter caller surface).

Exposes ``GET /v1/witness/chain/{chain_id}`` for super-admin-gated chain
verification. Body schema is byte-identical to the CLI ``--json`` output
(see ``tools/witness/verify_evf.py``); both surfaces compose their
responses through ``_build_response`` defined here, so a divergence is
impossible by construction.

Auth: requires ``app.state.witness_super_admin_check(request) -> bool``.
The default check rejects all requests; production wires the dashboard's
super-admin gate. Empty chain → 404. Non-super-admin → 403.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from src.protocols.runtime.decision_artifact.rationale import derive_rationale


_log = logging.getLogger("runtime.witness.rest_api")


ERR_WITNESS_NOT_AUTHORIZED = "ERR_WITNESS_NOT_AUTHORIZED"
ERR_WITNESS_CHAIN_NOT_FOUND = "ERR_WITNESS_CHAIN_NOT_FOUND"
ERR_WITNESS_PERSISTENCE_UNAVAILABLE = "ERR_WITNESS_PERSISTENCE_UNAVAILABLE"
ERR_RECEIPT_NOT_FOUND = "ERR_RECEIPT_NOT_FOUND"


def _receipt_to_row(r) -> dict[str, Any]:
    """Map a TrustReceipt dataclass to the frontend TrustReceiptRow shape."""
    boundary_state = r.boundary_state.value if hasattr(r.boundary_state, "value") else str(r.boundary_state)
    rule_version = getattr(r, "rule_version", "v1.0.0")
    return {
        "receipt_id": r.receipt_id,
        "decision_trace_id": r.trace_id,
        "rule_version": rule_version,
        "evidence_hash": [],  # historical receipts may not carry individual hashes
        "witness_attestation": getattr(r, "witness_attestation", ""),
        "ed25519_signature": getattr(r, "ed25519_signature", ""),
        "verification_status": "pending",
        "timestamp": r.generated_at,
        "decision_outcome": r.decision_outcome,
        "boundary_state": boundary_state,
        "receipt_hash": getattr(r, "receipt_hash", None),
        # WQ-UNI-3561 REQ-3561-003: derived at list-serialization time only —
        # never stored on the receipt (storing would break hash verification).
        "rationale": derive_rationale(
            state=boundary_state,
            reason_code=r.reason_code,
            rule_ref=rule_version,
            decision_outcome=r.decision_outcome,
        ),
        # Extended fields
        "decision_id": r.decision_id,
        "action_id": r.action_id,
        "production_event": r.production_event,
        "simulated": r.simulated,
        "action_type": r.action_type,
        "reason_code": r.reason_code,
        "artifact_content_hash": r.artifact_content_hash,
        "sovereignty_status": getattr(r, "sovereignty_status", "unknown"),
        "resource_pressure_status": getattr(r, "resource_pressure_status", "unknown"),
        "contestation_status": getattr(r, "contestation_status", "unknown"),
        "remedy_status": getattr(r, "remedy_status", "unknown"),
    }


def _super_admin_check(request: Request) -> bool:
    check: Callable[[Request], bool] = getattr(
        request.app.state, "witness_super_admin_check", _default_super_admin_check
    )
    return check(request)


def _default_super_admin_check(_request: Request) -> bool:
    """Fail-closed default. Production wires a real check via app.state."""
    return False


def _build_response(
    *, chain_id: str, records: list[dict[str, Any]], result, since: str | None
) -> dict[str, Any]:
    """Compose the §4 JSON schema. Shared by CLI and REST."""
    return {
        "chain_id": chain_id,
        "verified_count": result.verified_count,
        "first_break_index": result.first_break_index,
        "break_reason": result.break_reason,
        "since": since,
        "records": records,
    }


def _emit_break_audit_event(payload: dict[str, Any]) -> None:
    _log.warning(
        "witness.evf.chain.break_detected",
        extra={
            "event_kind": "witness.evf.chain.break_detected",
            "chain_id": payload["chain_id"],
            "first_break_index": payload["first_break_index"],
            "break_reason": payload["break_reason"],
            "verified_count_before_break": payload["verified_count"],
            "detected_via": "rest",
            "detected_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        },
    )


def register_witness_routes(app: FastAPI) -> None:
    """Mount the Witness Arbiter REST surface on ``app``.

    Idempotent in practice — FastAPI rejects duplicate routes at startup,
    so the caller is responsible for invoking once per ``create_app``.
    """

    @app.get("/v1/witness/chain/{chain_id}", summary="Verify a Witness chain")
    async def get_witness_chain(chain_id: str, request: Request) -> JSONResponse:
        check: Callable[[Request], bool] = getattr(
            app.state, "witness_super_admin_check", _default_super_admin_check
        )
        if not check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_WITNESS_NOT_AUTHORIZED},
            )
        persistence = getattr(app.state, "witness_persistence", None)
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_WITNESS_PERSISTENCE_UNAVAILABLE},
            )
        since = request.query_params.get("since")
        try:
            records = persistence.get_chain_records(chain_id, since=since)
            result = persistence.verify_chain(chain_id, since=since)
        except Exception as exc:  # noqa: BLE001
            _log.exception(
                "witness.rest.verify_failed",
                extra={"chain_id": chain_id, "exception_class": type(exc).__name__},
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Witness backend error: {type(exc).__name__}",
            )
        if not records and result.verified_count == 0 and result.first_break_index is None:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"error": ERR_WITNESS_CHAIN_NOT_FOUND},
            )
        payload = _build_response(
            chain_id=chain_id, records=records, result=result, since=since
        )
        if result.first_break_index is not None:
            _emit_break_audit_event(payload)

        # reflect() — governance observation (WQ-UNI-3428 REQ-3428-009 through 013)
        from datetime import datetime as _dt, timezone as _tz
        from src.protocols.runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode
        from src.protocols.runtime.governance.reflection_gate import (
            ReflectionVerdict, RuleDef, observe_drift, reflect,
        )
        monitor_registry = getattr(request.app.state, "monitor_registry", None)
        is_broken = result.first_break_index is not None

        boundary_result = BoundaryResult(
            state=ExecutionBoundaryState.hold if is_broken else ExecutionBoundaryState.approve,
            reason_code="witness_chain_broken" if is_broken else "witness_chain_verified",
            reason=result.break_reason if is_broken else f"chain {chain_id} verified ({result.verified_count} receipts)",
            next_action=None,
            source_rule_refs=("witness.chain_integrity",),
            decision_id=chain_id,
            mode=SimulationMode.production,
            created_at=_dt.now(_tz.utc),
        )

        rules = {
            "witness.chain_integrity": RuleDef(
                rule_id="witness.chain_integrity",
                expected_state=ExecutionBoundaryState.approve,
            ),
        }

        rfl_result = reflect(boundary_result, rules, monitor_registry=monitor_registry)

        if rfl_result.verdict == ReflectionVerdict.DRIFTED:
            observe_drift(rfl_result)
            _log.info("witness.reflection.chain_drifted", extra=rfl_result.to_dict())
        elif rfl_result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE:
            observe_drift(rfl_result)
            _log.warning("witness.reflection.chain_unreliable", extra=rfl_result.to_dict())

        return JSONResponse(status_code=status.HTTP_200_OK, content=payload)

    # ── WQ-UI-111b: receipt list endpoint ───────────────────────────────────

    @app.get("/v1/witness/receipts", summary="List trust receipts")
    async def list_witness_receipts(
        org: str | None = None,
        time_window: str | None = None,
        verification_status: str | None = None,
        request: Request = None,
    ) -> JSONResponse:
        """List trust receipts with optional filters.

        Filters:
          org — optional org_id filter (caller_org_id on receipt)
          time_window — lower-bound on generated_at (e.g. 24h, 7d, 30d)
          verification_status — 'verified' | 'pending' | 'failed'

        Returns 503 with ERR_WITNESS_PERSISTENCE_UNAVAILABLE if persistence
        is unavailable. Returns 403 if caller is not super-admin.
        """
        if not _super_admin_check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_WITNESS_NOT_AUTHORIZED},
            )
        store = getattr(request.app.state, "decision_artifact_store", None)
        if store is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_WITNESS_PERSISTENCE_UNAVAILABLE},
            )
        try:
            receipts = store.list_trust_receipts()
        except Exception as exc:  # noqa: BLE001
            _log.exception("witness.rest.receipts_list_failed", exc_info=True)
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_WITNESS_PERSISTENCE_UNAVAILABLE},
            )

        rows = [_receipt_to_row(r) for r in receipts]

        if org:
            rows = [r for r in rows if r.get("caller_org_id") == org]
        if time_window:
            try:
                delta_map = {"h": 1, "d": 24, "w": 168}
                unit = time_window[-1]
                magnitude = int(time_window[:-1])
                hours = magnitude * delta_map.get(unit, 24)
                cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
                cutoff_iso = cutoff.isoformat().replace("+00:00", "Z")
                rows = [r for r in rows if r.get("timestamp", "") >= cutoff_iso]
            except (ValueError, KeyError):
                pass  # Invalid time_window format — skip filter
        if verification_status in ("verified", "pending", "failed"):
            rows = [r for r in rows if r.get("verification_status") == verification_status]

        return JSONResponse(status_code=status.HTTP_200_OK, content={"receipts": rows})

    # ── WQ-UI-111b: per-receipt verify endpoint ──────────────────────────────

    @app.post("/v1/witness/receipts/{receipt_id}/verify", summary="Verify receipt hash integrity")
    async def verify_witness_receipt(receipt_id: str, request: Request) -> JSONResponse:
        """Verify receipt hash integrity by recomputing SHA-256 from stored dict
        and comparing to the stored receipt_hash value.

        Returns:
          200 — {receipt_id, status, reason, verified_at}
          404 — receipt not found
          403 — not super-admin
          503 — persistence unavailable
        """
        if not _super_admin_check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_WITNESS_NOT_AUTHORIZED},
            )
        store = getattr(request.app.state, "decision_artifact_store", None)
        if store is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_WITNESS_PERSISTENCE_UNAVAILABLE},
            )
        try:
            receipt = store.get_trust_receipt(receipt_id)
        except Exception as exc:  # noqa: BLE001
            _log.exception("witness.rest.receipt_verify_failed", exc_info=True)
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_WITNESS_PERSISTENCE_UNAVAILABLE},
            )

        if receipt is None:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"error": ERR_RECEIPT_NOT_FOUND},
            )

        from src.protocols.runtime.decision_artifact.trust_receipt import compute_receipt_hash

        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        stored_hash = getattr(receipt, "receipt_hash", None) or ""
        try:
            computed = compute_receipt_hash(receipt.to_dict())
        except Exception:  # noqa: BLE001
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={
                    "receipt_id": receipt_id,
                    "status": "failed",
                    "reason": "Receipt hash integrity check failed — could not recompute hash",
                    "verified_at": now_iso,
                },
            )

        if stored_hash and stored_hash == computed:
            status_val = "verified"
            reason = None
        else:
            status_val = "failed"
            reason = "Receipt hash mismatch — stored hash does not match recomputed value"

        # reflect() — governance observation (WQ-UNI-3428 REQ-3428-014 through 017)
        from datetime import datetime as _dt, timezone as _tz
        from src.protocols.runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode
        from src.protocols.runtime.governance.reflection_gate import (
            ReflectionVerdict, RuleDef, observe_drift, reflect,
        )
        monitor_registry = getattr(request.app.state, "monitor_registry", None)

        boundary_result = BoundaryResult(
            state=ExecutionBoundaryState.approve if status_val == "verified" else ExecutionBoundaryState.block,
            reason_code="witness_receipt_verified" if status_val == "verified" else "witness_receipt_mismatch",
            reason=reason,
            next_action=None,
            source_rule_refs=("witness.receipt_integrity",),
            decision_id=receipt_id,
            mode=SimulationMode.production,
            created_at=_dt.now(_tz.utc),
        )

        rules = {
            "witness.receipt_integrity": RuleDef(
                rule_id="witness.receipt_integrity",
                expected_state=ExecutionBoundaryState.approve,
            ),
        }

        rfl_result = reflect(boundary_result, rules, monitor_registry=monitor_registry)

        if rfl_result.verdict == ReflectionVerdict.DRIFTED:
            observe_drift(rfl_result)
        elif rfl_result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE:
            observe_drift(rfl_result)

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "receipt_id": receipt_id,
                "status": status_val,
                "reason": reason,
                "verified_at": now_iso,
            },
        )

    # ── WQ-UNI-3548-CHILD-09b: governed-action by-trace lookup ──────────────

    @app.get(
        "/v1/witness/chain/by-trace/{trace_id}",
        summary="Verify governed-action witness chain by decision trace_id",
    )
    async def get_witness_chain_by_trace(
        trace_id: str, request: Request
    ) -> JSONResponse:
        """Locate the governed-action Witness chain containing ``trace_id``
        and return the same verification payload as
        ``/v1/witness/chain/{chain_id}``.

        Persistence: ``app.state.witness_governed_action_persistence``
        (an instance implementing
        ``WitnessGovernedActionPersistenceProtocol``).

        Auth: super-admin (same gate as ``/v1/witness/chain/{chain_id}``).
        """
        check: Callable[[Request], bool] = getattr(
            app.state, "witness_super_admin_check", _default_super_admin_check
        )
        if not check(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": ERR_WITNESS_NOT_AUTHORIZED},
            )
        persistence = getattr(
            app.state, "witness_governed_action_persistence", None
        )
        if persistence is None:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": ERR_WITNESS_PERSISTENCE_UNAVAILABLE},
            )
        try:
            chain_id, records = persistence.find_chain_by_trace(trace_id)
        except Exception as exc:  # noqa: BLE001
            _log.exception(
                "witness.by_trace.lookup_failed",
                extra={
                    "trace_id": trace_id,
                    "exception_class": type(exc).__name__,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Witness backend error: {type(exc).__name__}",
            )
        if chain_id is None:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"error": ERR_WITNESS_CHAIN_NOT_FOUND},
            )
        try:
            result = persistence.verify_chain(chain_id)
        except Exception as exc:  # noqa: BLE001
            _log.exception(
                "witness.by_trace.verify_failed",
                extra={
                    "chain_id": chain_id,
                    "exception_class": type(exc).__name__,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Witness backend error: {type(exc).__name__}",
            )
        payload = _build_response(
            chain_id=chain_id, records=records, result=result, since=None
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=payload)
