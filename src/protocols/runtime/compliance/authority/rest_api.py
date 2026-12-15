"""
Authority REST API — WQ-UNI-3059.

FastAPI router for authority rule injection and conflict detection.

Endpoints:
  POST /api/v1/authority/rules  — inject a signed rule authority

Exposes ``AuthorityRegistry.inject_rule()`` and ``ConflictResolver``
over HTTP. All mutations emit Witness events via ``ImmutableEventLog``.

Lock-list compliance: this module is purely additive. It imports
already-locked surfaces (schema, registry) as read-only types; never
modifies them.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.protocols.runtime.compliance.authority.conflict_resolver import ConflictResolver
from src.protocols.runtime.compliance.authority.registry import AuthorityRegistry
from src.protocols.runtime.compliance.authority.schema import RuleAuthority
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------


class InjectRuleRequest(BaseModel):
    """POST /api/v1/authority/rules — request body."""

    rule_id: str = Field(..., description="Rule identifier.")
    authority_id: str = Field(..., description="Authority identifier.")
    authority_document: str = Field(
        ..., description="URL or document reference for the authority."
    )
    jurisdiction: str = Field(..., description="Jurisdiction code (e.g. EU, US-CA).")
    signature: str = Field(..., description="Signed payload for verification.")
    module_name: str = Field(
        default="external", description="Compliance module name to register against."
    )


class InjectRuleResponse(BaseModel):
    """POST /api/v1/authority/rules — success response body."""

    rule_id: str
    authority_id: str
    module_name: str
    status: str = "injected"


# ---------------------------------------------------------------------------
# Router factory
# ---------------------------------------------------------------------------


def create_router(
    *,
    registry: AuthorityRegistry | None = None,
    event_log: ImmutableEventLog | None = None,
    conflict_resolver: ConflictResolver | None = None,
) -> APIRouter:
    """Build an APIRouter exposing ``POST /api/v1/authority/rules``.

    Parameters
    ----------
    registry:
        Injectable AuthorityRegistry. If None, a default is created with
        a file-based ImmutableEventLog at ``runtime_state/witness_events.jsonl``.
    event_log:
        Injectable ImmutableEventLog for Witness event emission. Ignored
        when ``registry`` is provided (use the registry's own event_log).
    conflict_resolver:
        Injectable ConflictResolver. Ignored when ``registry`` is provided.
    """
    router = APIRouter()

    # Build default dependencies lazily so the module can be imported
    # without side-effects at module load time.
    _registry: AuthorityRegistry | None = registry
    _log: ImmutableEventLog | None = event_log

    def _get_registry() -> AuthorityRegistry:
        nonlocal _registry, _log
        if _registry is None:
            from pathlib import Path

            if _log is None:
                log_path = (
                    Path(__file__).resolve().parents[4]
                    / "runtime_state"
                    / "witness_events.jsonl"
                )
                log_path.parent.mkdir(parents=True, exist_ok=True)
                _log = ImmutableEventLog(
                    log_path=str(log_path),
                    ai_system_id="obexgate",
                    enable_crypto=False,
                )
            _registry = AuthorityRegistry(
                event_log=_log,
                conflict_resolver=conflict_resolver or ConflictResolver(),
            )
        return _registry

    @router.post(
        "/api/v1/authority/rules",
        response_model=InjectRuleResponse,
        status_code=status.HTTP_201_CREATED,
        summary="Inject a signed rule authority declaration.",
    )
    def inject_rule(request: InjectRuleRequest):
        """
        Accept a signed JSON payload, verify the signature, register the rule.

        Returns:
          201: Rule successfully injected.
          401: Bad or missing signature.
          409: Authority conflict detected — rule conflicts with an existing
               authority on the same rule scope.
        """
        # --- signature verification ---
        if not request.signature or len(request.signature.strip()) < 8:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "code": "ERR_AUTHORITY_BAD_SIGNATURE",
                    "message": (
                        "Signature is missing or too short. "
                        "External injection requires a verifiable signed payload."
                    ),
                    "retryable": False,
                },
            )

        reg = _get_registry()

        # Build RuleAuthority from request
        authority = RuleAuthority(
            rule_id=request.rule_id,
            authority_id=request.authority_id,
            authority_document=request.authority_document,
            jurisdiction=request.jurisdiction,
            signature=request.signature,
        )

        # Check for conflicts with existing authorities BEFORE injecting
        existing = reg.get_by_module(request.module_name)
        for existing_decl in existing:
            conflict = ConflictResolver().check(
                authority, existing_decl.authority
            )
            if conflict is not None:
                # Fire conflict event
                reg._log.append_event(
                    trace_id=f"authority-inject-{request.rule_id}",
                    turn_number=0,
                    sequence=0,
                    event_type=EventType.authority_conflict_detected.value,
                    payload={
                        "rule_id": authority.rule_id,
                        "primary_authority_id": existing_decl.authority.authority_id,
                        "conflicting_authority_id": authority.authority_id,
                        "conflict_reason": conflict.conflict_reason,
                    },
                    region="global",
                    jurisdiction="global",
                    ai_system_id="obexgate",
                )
                return JSONResponse(
                    status_code=status.HTTP_409_CONFLICT,
                    content={
                        "code": "ERR_AUTHORITY_CONFLICT",
                        "message": (
                            f"Authority conflict: {conflict.conflict_reason}. "
                            f"Conflicts with existing authority "
                            f"'{existing_decl.authority.authority_id}'."
                        ),
                        "conflicting_authority_id": existing_decl.authority.authority_id,
                        "conflict_reason": conflict.conflict_reason,
                        "retryable": True,
                    },
                )

        # Inject the rule
        try:
            reg.inject_rule(request.module_name, authority)
        except ValueError as exc:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "code": "ERR_AUTHORITY_INJECTION_FAILED",
                    "message": str(exc),
                    "retryable": False,
                },
            )

        return InjectRuleResponse(
            rule_id=request.rule_id,
            authority_id=request.authority_id,
            module_name=request.module_name,
            status="injected",
        )

    return router
