from __future__ import annotations

"""
InnerLight ingress server.

This is the real first-touch boundary for all user input.
Every turn passes through runtime_entrypoint_wired.handle_user_turn()
before any model interaction occurs.

Endpoints:
  GET  /                   — minimal chat UI (served inline)
  POST /chat               — route a user turn through InnerLight ingress
  GET  /healthz            — confirm host liveness
  GET  /agents             — list revealed agents
  PATCH /agents/{agent_id} — update agent tone / language / emphasis
  DELETE /agents/{agent_id}— delete an agent
  GET  /sessions           — list resolved sessions (signal + resolution pairs)

Run:
  cd innerlight_v_next
  pip install fastapi uvicorn[standard]
  python -m server.main
  # or:
  uvicorn server.main:app --reload --port 8010
"""

import csv
import hashlib
import hmac
import io
import json
import logging
import os
import sys
import threading
import time
import uuid
import zipfile
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    StreamingResponse,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as _StarletteRequest
from starlette.responses import Response as _StarletteResponse

# Wire the runtime package root so imports resolve correctly.
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.secret_loader import get_secret as _get_secret  # noqa: E402

# WQ-UNI-3558 REQ-3558-010: DEMO_MODE view of the :8000 process, stamped into
# audit-bundle manifests. Parse expression matches dashboard/seed_data.py:12
# exactly to prevent drift between the :7070 and :8000 processes. Runbook
# constraint: DEMO_MODE must be set consistently for both processes.
_DEMO_MODE = os.environ.get("DEMO_MODE", "0") in ("1", "true", "yes")

from src.protocols.runtime.persistence import Filter  # noqa: E402

from src.protocols.runtime.entry.runtime_entrypoint_wired import (
    handle_user_turn,
    router as _runtime_router,
)

# Key verification path (WQ-293)
_VERIFICATION_KEY_PATH = (
    REPO_ROOT / "context" / "keys" / "orin-decision-artifact-verification.pub"
)
from src.protocols.runtime.providers.factory import ProviderFactory, build_host_registry
from src.protocols.runtime.signal.signal_engine import SignalEngine
from src.protocols.runtime.decommission.orchestrator import execute_ceremony as _execute_ceremony
from src.protocols.runtime.decommission.ceremony_store import CeremonyStore as _CeremonyStore
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.state.causal_trace_log import (
    get_trace_events as _get_causal_trace_events,
    get_first_failure as _get_causal_first_failure,
)
from src.protocols.runtime.governance.override_store import OverrideStore as _OverrideStore
from src.protocols.runtime.governance.override_service import OverrideService as _OverrideService
from src.protocols.runtime.audit.compliance_report import (
    generate_compliance_report as _generate_compliance_report,
    ComplianceReportInput,
)
from src.protocols.runtime.audit.access_log import (
    AccessLog as _AccessLog,
    AccessLogEntry as _AccessLogEntry,
)
from src.protocols.runtime.attribution import AttributionWriter as _AttributionWriter
from src.protocols.runtime.decision_graph.builder import DecisionGraphBuilder as _DecisionGraphBuilder
from src.protocols.runtime.decision_graph.query import DecisionGraphQuery as _DecisionGraphQuery
from src.protocols.runtime.decision_graph.chain_store import InMemoryChainStore as _InMemoryChainStore
from src.protocols.runtime.decision_graph.causal_trace_adapter import (
    CausalTraceLogAdapter as _CausalTraceLogAdapter,
)
from src.protocols.runtime.rule_engine.version_store import RuleVersionStore as _RuleVersionStore
from src.protocols.runtime.policy_binding.registry import (
    PolicyBindingRegistry as _PolicyBindingRegistry,
)
from src.protocols.runtime.policy_binding.trace_enricher import TraceEnricher as _TraceEnricher
from src.protocols.runtime.scope.registry import ScopeRegistry as _ScopeRegistry
from src.protocols.runtime.scope.gap_detector import ScopeGapDetector as _ScopeGapDetector
from src.protocols.runtime.boundary.reporter import BoundaryReporter as _BoundaryReporter
from src.protocols.runtime.evidence import (
    EvidenceIngester as _EvidenceIngester,
    ExternalEventKind as _ExternalEventKind,
    NormalizedEvent as _NormalizedEvent,
    NormalizedEventStore as _NormalizedEventStore,
    NORMALIZATION_VERSION as _NORMALIZATION_VERSION,
)
from src.protocols.runtime.snapshot import (
    InMemorySnapshotStore as _InMemorySnapshotStore,
    SnapshotCapturer as _SnapshotCapturer,
    SnapshotReconstructor as _SnapshotReconstructor,
)
from src.protocols.runtime.governance_change import (
    InMemoryChangeStore as _InMemoryChangeStore,
    ChangeApprovalWorkflow as _ChangeApprovalWorkflow,
    ChangeKind as _ChangeKind,
)
from src.protocols.runtime.retention import (
    LegalHoldRegistry as _LegalHoldRegistry,
    DataCategory as _DataCategory,
)
from src.protocols.runtime.decision_artifact import (
    InMemoryDecisionArtifactStore as _InMemoryDecisionArtifactStore,
    AccountabilityLevel as _AccountabilityLevel,
    ArtifactReplayEngine as _ArtifactReplayEngine,
)
from src.protocols.runtime.decision_artifact.accountability import (
    generate_binding as _generate_binding,
)
from src.protocols.runtime.regulator_proof import (
    RegulatorProofGenerator as _RegulatorProofGenerator,
)
from src.protocols.runtime.regulator_proof.exporter import (
    export_proof_to_json as _export_proof_to_json,
    export_proof_to_pdf as _export_proof_to_pdf,
    export_proof_to_pdf_text as _export_proof_to_pdf_text,
)
from src.protocols.runtime.metrics.collector import get_metrics_summary as _get_metrics_summary
from src.protocols.runtime.metrics.event_logger import (
    CriticalEventLogger as _CriticalEventLogger,
    CriticalEventKind as _CriticalEventKind,
)

# ── Config validation — WQ-354 ───────────────────────────────────────────────
# Fail fast: raises ConfigurationError immediately if any required env var is
# missing or holds an invalid value. Must run before any service state is built.
from src.protocols.runtime.config import (
    load_config as _load_config,
    ConfigurationError as _ConfigurationError,
)

try:
    _RUNTIME_CONFIG = _load_config()
except _ConfigurationError as _cfg_err:
    import sys as _sys

    print(f"FATAL: InnerLight startup aborted — {_cfg_err}", file=_sys.stderr)
    raise SystemExit(1) from _cfg_err

# ── System observability — WQ-336 ────────────────────────────────────────────
_CRITICAL_EVENTS_PATH = REPO_ROOT / "runtime_state" / "system_events.jsonl"
_CRITICAL_EVENT_LOGGER: _CriticalEventLogger = _CriticalEventLogger(
    log_path=_CRITICAL_EVENTS_PATH,
    service_id="innerlight_ingress",
)

# ── API token for /api/events/export ─────────────────────────────────────────
# Set INNERLIGHT_API_TOKEN env var. If absent the endpoint is disabled (401).
#
# WQ-UNI-2990 — DEPRECATED. This env-var-based bearer token is the Release N
# legacy-compat path and will be removed in Release N+1. It maps to a synthetic
# (org_id="system", key_id="legacy-env", scope_granted="admin") principal and
# is ONLY accepted where the required scope is `admin`. All other scopes MUST
# migrate to a per-org key minted via the dashboard Keys tab (see Docs.tsx).
_INNERLIGHT_API_TOKEN: str = os.environ.get("INNERLIGHT_API_TOKEN", "").strip()

# ── WQ-UNI-2990 unified auth — audit logger + deprecation warning ───────────
_AUTH_AUDIT_LOGGER = logging.getLogger("innerlight.auth.audit")
if not _AUTH_AUDIT_LOGGER.handlers:
    # Plain-stream handler so downstream log consumers see one JSON line per
    # event. The formatter passes `%(message)s` through verbatim — callers
    # always pass a pre-serialised JSON string.
    _auth_h = logging.StreamHandler(sys.stderr)
    _auth_h.setFormatter(logging.Formatter("%(message)s"))
    _AUTH_AUDIT_LOGGER.addHandler(_auth_h)
    _AUTH_AUDIT_LOGGER.setLevel(logging.INFO)
    _AUTH_AUDIT_LOGGER.propagate = False

_LEGACY_ENV_TOKEN_DEPRECATION_WARNED = False

# ── WQ-UNI-3039 service-trust HMAC verify (layered with mTLS) ───────────────
# Per-process nonce LRU; production must run single-worker uvicorn until a
# shared store is added (architect design §6 #6).
from src.protocols.runtime.auth.service_trust import (  # noqa: E402
    NonceCache as _ServiceTrustNonceCache,
    parse_secrets as _service_trust_parse_secrets,
    verify_trust_token as _service_trust_verify,
    VerifyFailure as _ServiceTrustFailure,
)

_SERVICE_TRUST_NONCE_CACHE = _ServiceTrustNonceCache()

import asyncio as _asyncio
from queue import Empty as _Empty
from src.protocols.runtime.events.event_bus import EventBus as _EventBus

# ── Real-time event bus ──────────────────────────────────────────────
# In-memory pub/sub for WebSocket push. Subscribers receive events for
# blocked actions, override lifecycle changes, and demo operations.
_EVENT_BUS: _EventBus = _EventBus()

# WQ-ARCH-02: route live enforcement decision events (all 5 states) from the
# enforcement gate onto this bus, so the existing subscriber->SSE loop carries
# the full allow/escalate/hold/block flow. Additive telemetry: the gate's
# ImmutableEventLog remains authoritative and the publish is fail-soft, so this
# registration never affects enforcement behavior.
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    set_decision_event_publisher as _set_decision_event_publisher,
)

_set_decision_event_publisher(_EVENT_BUS.publish)


def _load_service_trust_secrets() -> list[bytes]:
    """Read event_UPLOAD_TRUST_SECRET on every request (allows hot-rotation
    via env reload without process restart). Empty list disables the
    trust-token branch (phase-1 fallback to legacy X-API-Key path)."""
    return _service_trust_parse_secrets(os.environ.get("event_UPLOAD_TRUST_SECRET", ""))


def _emit_legacy_env_deprecation_once() -> None:
    """Emit exactly one deprecation warning per process boot when the legacy
    INNERLIGHT_API_TOKEN env-var path accepts a request."""
    global _LEGACY_ENV_TOKEN_DEPRECATION_WARNED
    if _LEGACY_ENV_TOKEN_DEPRECATION_WARNED:
        return
    _LEGACY_ENV_TOKEN_DEPRECATION_WARNED = True
    _AUTH_AUDIT_LOGGER.warning(
        json.dumps(
            {
                "event": "auth_deprecation_warning",
                "ts": datetime.now(timezone.utc).isoformat(),
                "deprecated": "INNERLIGHT_API_TOKEN",
                "message": "INNERLIGHT_API_TOKEN deprecated; migrate to per-org key with admin scope before release N+1",
            }
        )
    )


def _auth_audit(
    *,
    route: str,
    method: str,
    org_id: Optional[str],
    key_id: Optional[str],
    scope_required: str,
    scope_granted: str,
    header_used: str,
    status: int,
) -> None:
    """Emit a single JSON line per auth event. 10 fields, fixed order."""
    _AUTH_AUDIT_LOGGER.info(
        json.dumps(
            {
                "event": "auth",
                "ts": datetime.now(timezone.utc).isoformat(),
                "route": route,
                "method": method,
                "org_id": org_id,
                "key_id": key_id,
                "scope_required": scope_required,
                "scope_granted": scope_granted,
                "header_used": header_used,
                "status": status,
            }
        )
    )


class _Principal:
    """Result of a successful `require_scope` dependency resolution."""

    __slots__ = ("org", "key_record", "header_used", "scope_required", "is_legacy_env")

    def __init__(
        self,
        org,
        key_record,
        header_used: str,
        scope_required: str,
        is_legacy_env: bool = False,
    ):
        self.org = org
        self.key_record = key_record
        self.header_used = header_used
        self.scope_required = scope_required
        self.is_legacy_env = is_legacy_env


def _principal_actor_id(principal) -> str:
    """WQ-UNI-2993 Layer 4 — derive canonical actor_id from a _Principal.

    Shapes:
        legacy env  -> "system:legacy-env"
        session     -> "user:<user_id>"
        API key     -> "key:<key_id>@<org_id>"
        None        -> "anonymous"
    """
    if principal is None:
        return "anonymous"
    if getattr(principal, "is_legacy_env", False):
        return "system:legacy-env"
    # Session-auth callers don't populate key_record/org; the auth boundary
    # puts the user_id on request.state.session_user_id. This helper is
    # principal-only and cannot reach that; callers wanting session
    # attribution should check request.state.session_user_id first.
    key_rec = getattr(principal, "key_record", None)
    org = getattr(principal, "org", None)
    if key_rec is not None and org is not None:
        return f"key:{key_rec.key_id}@{org.org_id}"
    return "anonymous"


def _principal_org_id(principal) -> Optional[str]:
    """WQ-UNI-2993 Layer 4 — derive canonical org_id from a _Principal."""
    if principal is None:
        return None
    if getattr(principal, "is_legacy_env", False):
        return "system"
    org = getattr(principal, "org", None)
    return org.org_id if org is not None else None


def _extract_token(x_api_key: str, authorization: Optional[str]) -> tuple[str, str]:
    """Return (token, header_used). header_used ∈ {x-api-key, bearer, both, none}.
    `both` is reported when both headers carry material — the caller decides
    whether to accept (same value) or reject (different values)."""
    x = (x_api_key or "").strip()
    bearer = ""
    if authorization and authorization.startswith("Bearer "):
        bearer = authorization[len("Bearer ") :].strip()
    if x and bearer:
        return (x if x == bearer else "", "both" if x == bearer else "both")
    if x:
        return (x, "x-api-key")
    if bearer:
        return (bearer, "bearer")
    return ("", "none")


def require_scope(scope: str):
    """
    WQ-UNI-2990 — FastAPI dependency factory.

    Returns a callable that accepts BOTH `X-API-Key` and `Authorization:
    Bearer <token>` headers. Either header resolves through the unified
    per-org key store with scope enforcement.

    Credential-confusion guard:
      - same raw key in both headers → 401 ambiguous_credential
      - different raw keys in both headers → 401 ambiguous_credential

    Legacy env-token path (Release N only):
      - token == INNERLIGHT_API_TOKEN → synthetic principal
        (org_id="system", key_id="legacy-env", scope_granted="admin").
      - Accepted ONLY when the required scope is `admin`. Rejected with 403
        scope_denied for `evaluate` / `submit` / `export`.
      - Emits one process-level deprecation warning + `Warning:` response
        header on every accepting call.
    """
    from monitor.org import resolve_credential as _resolve_credential

    def _dep(
        request: Request,
        response: Response,
        x_api_key: str = Header(default="", alias="X-API-Key"),
        authorization: Optional[str] = Header(default=None),
        x_service_trust: str = Header(default="", alias="X-Service-Trust"),
        x_original_org_id: str = Header(default="", alias="X-Original-Org-Id"),
    ) -> _Principal:
        route = request.url.path
        method = request.method

        # Ambiguous credential — both headers populated with DIFFERENT values
        x = (x_api_key or "").strip()
        bearer = ""
        if authorization and authorization.startswith("Bearer "):
            bearer = authorization[len("Bearer ") :].strip()

        # ── WQ-UNI-3039 — service-trust HMAC branch ─────────────────────────
        # Evaluated AFTER ambiguous-credential rejection of (X-API-Key + Bearer)
        # below, but co-presence of trust-token with either X-API-Key or Bearer
        # is itself ambiguous_credential (handled here before any other check).
        trust_token = (x_service_trust or "").strip()
        if trust_token:
            if x or bearer:
                _auth_audit(
                    route=route,
                    method=method,
                    org_id=None,
                    key_id=None,
                    scope_required=scope,
                    scope_granted="ambiguous_credential",
                    header_used="trust+other",
                    status=401,
                )
                raise HTTPException(status_code=401, detail="ambiguous_credential")

            secrets_list = _load_service_trust_secrets()
            result = _service_trust_verify(
                token=trust_token,
                secrets_list=secrets_list,
                required_scope=scope,
                expected_org_id=(x_original_org_id or "").strip(),
                nonce_cache=_SERVICE_TRUST_NONCE_CACHE,
            )
            if not result.ok:
                fail = result.failure_reason or _ServiceTrustFailure.INVALID_TRUST_TOKEN
                # Map distinct failure reasons to HTTP status codes.
                if fail == _ServiceTrustFailure.SCOPE_DENIED:
                    status_code = 403
                else:
                    status_code = 401
                _auth_audit(
                    route=route,
                    method=method,
                    org_id=result.asserted_org_id,
                    key_id=None,
                    scope_required=scope,
                    scope_granted=fail,
                    header_used="service_trust",
                    status=status_code,
                )
                if fail == _ServiceTrustFailure.SCOPE_DENIED:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "scope_denied",
                            "required": scope,
                            "granted": [],
                        },
                    )
                raise HTTPException(status_code=status_code, detail=fail)

            # Token verified — resolve real Organization for downstream
            # isolation logic (R2 prefix, Witness audit attribution).
            from monitor.org import get_org as _get_org

            org_obj = _get_org(result.asserted_org_id or "")
            if org_obj is None:
                _auth_audit(
                    route=route,
                    method=method,
                    org_id=result.asserted_org_id,
                    key_id=None,
                    scope_required=scope,
                    scope_granted=_ServiceTrustFailure.UNKNOWN_ORG,
                    header_used="service_trust",
                    status=401,
                )
                raise HTTPException(
                    status_code=401, detail=_ServiceTrustFailure.UNKNOWN_ORG
                )

            _auth_audit(
                route=route,
                method=method,
                org_id=org_obj.org_id,
                key_id=None,
                scope_required=scope,
                scope_granted="service_trust",
                header_used="service_trust",
                status=200,
            )
            _trust_principal = _Principal(
                org=org_obj,
                key_record=None,
                header_used="service_trust",
                scope_required=scope,
                is_legacy_env=False,
            )
            request.state.principal = _trust_principal
            return _trust_principal
        # ── End WQ-UNI-3039 service-trust branch ────────────────────────────

        if x and bearer and x != bearer:
            _auth_audit(
                route=route,
                method=method,
                org_id=None,
                key_id=None,
                scope_required=scope,
                scope_granted="ambiguous_credential",
                header_used="both",
                status=401,
            )
            raise HTTPException(status_code=401, detail="ambiguous_credential")
        # Same-value both-headers also rejected per credential-confusion guard.
        if x and bearer and x == bearer:
            _auth_audit(
                route=route,
                method=method,
                org_id=None,
                key_id=None,
                scope_required=scope,
                scope_granted="ambiguous_credential",
                header_used="both",
                status=401,
            )
            raise HTTPException(status_code=401, detail="ambiguous_credential")

        token, header_used = _extract_token(x_api_key, authorization)

        if not token:
            _auth_audit(
                route=route,
                method=method,
                org_id=None,
                key_id=None,
                scope_required=scope,
                scope_granted="missing_credential",
                header_used=header_used,
                status=401,
            )
            raise HTTPException(status_code=401, detail="missing_credential")

        # Legacy env-token path
        if _INNERLIGHT_API_TOKEN and token == _INNERLIGHT_API_TOKEN:
            _emit_legacy_env_deprecation_once()
            response.headers["Warning"] = (
                '299 - "INNERLIGHT_API_TOKEN deprecated; migrate to per-org '
                'key with admin scope before release N+1"'
            )
            # Flag on request state so an outer middleware can re-attach the
            # Warning header if the route raises HTTPException (the dependency-
            # level `response.headers` mutation is lost on exception paths).
            try:
                request.state.legacy_env_warning = True
            except Exception:
                pass
            if scope != "admin":
                _auth_audit(
                    route=route,
                    method=method,
                    org_id="system",
                    key_id="legacy-env",
                    scope_required=scope,
                    scope_granted="denied",
                    header_used=header_used,
                    status=403,
                )
                raise HTTPException(
                    status_code=403,
                    detail={
                        "error": "scope_denied",
                        "required": scope,
                        "granted": ["admin"],
                    },
                )
            _auth_audit(
                route=route,
                method=method,
                org_id="system",
                key_id="legacy-env",
                scope_required=scope,
                scope_granted="legacy_env_admin",
                header_used=header_used,
                status=200,
            )
            _legacy_principal = _Principal(
                org=None,
                key_record=None,
                header_used=header_used,
                scope_required=scope,
                is_legacy_env=True,
            )
            # WQ-UNI-2993 Layer 4: promote principal to request.state for
            # middleware + access log attribution.
            request.state.principal = _legacy_principal
            return _legacy_principal

        hit = _resolve_credential(token)
        if hit is None:
            _auth_audit(
                route=route,
                method=method,
                org_id=None,
                key_id=None,
                scope_required=scope,
                scope_granted="invalid_credential",
                header_used=header_used,
                status=401,
            )
            raise HTTPException(status_code=401, detail="invalid_credential")

        org, rec = hit
        if scope not in rec.scopes:
            _auth_audit(
                route=route,
                method=method,
                org_id=org.org_id,
                key_id=rec.key_id,
                scope_required=scope,
                scope_granted="denied",
                header_used=header_used,
                status=403,
            )
            raise HTTPException(
                status_code=403,
                detail={
                    "error": "scope_denied",
                    "required": scope,
                    "granted": list(rec.scopes),
                },
            )

        # Best-effort last_used_at update — never raise
        try:
            rec.last_used_at = datetime.now(timezone.utc).isoformat()
        except Exception:
            pass

        _auth_audit(
            route=route,
            method=method,
            org_id=org.org_id,
            key_id=rec.key_id,
            scope_required=scope,
            scope_granted="ok",
            header_used=header_used,
            status=200,
        )
        _sdk_principal = _Principal(
            org=org,
            key_record=rec,
            header_used=header_used,
            scope_required=scope,
            is_legacy_env=False,
        )
        # WQ-UNI-2993 Layer 4: promote principal to request.state for
        # middleware + access log attribution.
        request.state.principal = _sdk_principal
        return _sdk_principal

    return _dep


# ── Event log for /api/events/export ─────────────────────────────────────────
_EVENT_LOG_PATH = REPO_ROOT / "runtime_state" / "events.jsonl"
_EVENT_LOG: ImmutableEventLog = ImmutableEventLog(_EVENT_LOG_PATH)

# ── Legal Hold Registry — WQ-303 ─────────────────────────────────────────────
_LEGAL_HOLD_REGISTRY: _LegalHoldRegistry = _LegalHoldRegistry(event_log=_EVENT_LOG)

# ── Attribution writer for WQ-269 ────────────────────────────────────────────
_ATTRIBUTION_LOG_PATH = REPO_ROOT / "runtime_state" / "attribution.jsonl"
_ATTRIBUTION_LOG: ImmutableEventLog = ImmutableEventLog(_ATTRIBUTION_LOG_PATH)
_ATTRIBUTION_WRITER: _AttributionWriter = _AttributionWriter(event_log=_ATTRIBUTION_LOG)

# ── Access audit log for WQ-253 ───────────────────────────────────────────────
_ACCESS_LOG_PATH = REPO_ROOT / "runtime_state" / "access_log.jsonl"
_ACCESS_LOG: _AccessLog = _AccessLog(_ACCESS_LOG_PATH)

# ── Decision Continuity Graph — WQ-264 ───────────────────────────────────────
_DECISION_CHAIN_STORE: _InMemoryChainStore = _InMemoryChainStore()
_DECISION_GRAPH_BUILDER: _DecisionGraphBuilder = _DecisionGraphBuilder(
    event_log=_CausalTraceLogAdapter(),
    version_store=_RuleVersionStore(),
    decision_registry=_DECISION_CHAIN_STORE,
)
_DECISION_GRAPH_QUERY: _DecisionGraphQuery = _DecisionGraphQuery(
    chain_store=_DECISION_CHAIN_STORE,
)

# ── Policy Binding Registry & Trace Enricher — WQ-265 ────────────────────────
_POLICY_BINDING_REGISTRY: _PolicyBindingRegistry = _PolicyBindingRegistry(
    mappings_path=REPO_ROOT / "context" / "governance" / "rule_framework_mappings.json",
)
_TRACE_ENRICHER: _TraceEnricher = _TraceEnricher(registry=_POLICY_BINDING_REGISTRY)

# ── Scope Registry & Gap Detector — WQ-276 ───────────────────────────────────
_SCOPE_REGISTRY: _ScopeRegistry = _ScopeRegistry(
    registry_path=REPO_ROOT / "runtime_state" / "scope_registry.json",
)
_SCOPE_GAP_DETECTOR: _ScopeGapDetector = _ScopeGapDetector(registry=_SCOPE_REGISTRY)

# ── Boundary Enforcement Reporter — WQ-268 ────────────────────────────────────
_BOUNDARY_LOG_PATH = REPO_ROOT / "runtime_state" / "boundary.jsonl"
_BOUNDARY_LOG: ImmutableEventLog = ImmutableEventLog(_BOUNDARY_LOG_PATH)
_BOUNDARY_REPORTER: _BoundaryReporter = _BoundaryReporter(event_log=_BOUNDARY_LOG)

# ── Evidence Ingester — WQ-266 (legacy) ──────────────────────────────────────
_EVIDENCE_INGESTER: _EvidenceIngester = _EvidenceIngester(event_log=_EVENT_LOG)

# ── NormalizedEvent Store — WQ-266 (Architect v2) ────────────────────────────
_NORMALIZED_EVIDENCE_STORE: _NormalizedEventStore = _NormalizedEventStore(
    event_log=_EVENT_LOG,
    causal_trace_resolver=_get_causal_trace_events,
)

# ── Snapshot Store, Capturer, Reconstructor — WQ-267 / WQ-303 ────────────────
_SNAPSHOT_STORE: _InMemorySnapshotStore = _InMemorySnapshotStore(
    hold_registry=_LEGAL_HOLD_REGISTRY,
)
_SNAPSHOT_CAPTURER: _SnapshotCapturer = _SnapshotCapturer(
    version_store=_RuleVersionStore(),
    event_log=_EVENT_LOG,
    snapshot_store=_SNAPSHOT_STORE,
)
_SNAPSHOT_RECONSTRUCTOR: _SnapshotReconstructor = _SnapshotReconstructor(
    snapshot_store=_SNAPSHOT_STORE,
)

# ── Governance Change Workflow — WQ-394 ──────────────────────────────────────
_GOVERNANCE_CHANGE_STORE: _InMemoryChangeStore = _InMemoryChangeStore()
_GOVERNANCE_CHANGE_WORKFLOW: _ChangeApprovalWorkflow = _ChangeApprovalWorkflow(
    event_log=_EVENT_LOG,
    change_store=_GOVERNANCE_CHANGE_STORE,
)

# ── Decision Artifact Store + Accountability — WQ-291 / WQ-295 / WQ-303 ────────
_DECISION_ARTIFACT_STORE: _InMemoryDecisionArtifactStore = (
    _InMemoryDecisionArtifactStore(hold_registry=_LEGAL_HOLD_REGISTRY)
)

# ── Regulator Proof Generator — WQ-290 ───────────────────────────────────────
_REGULATOR_PROOF_GENERATOR: _RegulatorProofGenerator | None = None


def _get_regulator_proof_generator() -> _RegulatorProofGenerator:
    """Lazily build the RegulatorProofGenerator singleton."""
    global _REGULATOR_PROOF_GENERATOR
    if _REGULATOR_PROOF_GENERATOR is None:
        from src.protocols.runtime.regulator_proof.generator import RegulatorProofGenerator

        _REGULATOR_PROOF_GENERATOR = RegulatorProofGenerator(
            artifact_store=_DECISION_ARTIFACT_STORE,
            regulatory_framework="EU_AI_ACT",
            submission_metadata={"generator": "WQ-290-regulator-proof"},
        )
    return _REGULATOR_PROOF_GENERATOR


# ── Decision Artifact Replay Engine — WQ-292 ──────────────────────────────────
_ARTIFACT_REPLAY_ENGINE: _ArtifactReplayEngine | None = None


def _get_artifact_replay_engine() -> _ArtifactReplayEngine:
    """Lazily build the ArtifactReplayEngine singleton."""
    global _ARTIFACT_REPLAY_ENGINE
    if _ARTIFACT_REPLAY_ENGINE is None:
        from src.protocols.runtime.decision_artifact import (
            ArtifactReplayEngine,
            InMemoryReplayResultStore,
        )

        _ARTIFACT_REPLAY_ENGINE = ArtifactReplayEngine(
            artifact_store=_DECISION_ARTIFACT_STORE,
            version_store=_RuleVersionStore(),
            event_log=_get_causal_trace_events,
            replay_store=InMemoryReplayResultStore(),
        )
    return _ARTIFACT_REPLAY_ENGINE


# ── RBAC Store — WQ-247 Role & Permissions UI ────────────────────────────────
# In-memory store seeded with sensible defaults. Survives only for the lifetime
# of the server process (consistent with other in-memory stores in this file).
_lock_rbac = threading.Lock()

_ROLES_STORE: dict[str, dict] = {
    "admin": {
        "id": "admin",
        "name": "Admin",
        "description": "Full system access",
        "permissions": ["read", "write", "delete", "manage_users", "manage_roles"],
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-01T00:00:00Z",
    },
    "reviewer": {
        "id": "reviewer",
        "name": "Reviewer",
        "description": "Can review and approve governance changes",
        "permissions": ["read", "approve_override", "approve_change"],
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-01T00:00:00Z",
    },
    "viewer": {
        "id": "viewer",
        "name": "Viewer",
        "description": "Read-only access",
        "permissions": ["read"],
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-01T00:00:00Z",
    },
}

_USERS_STORE: dict[str, dict] = {
    "user-001": {
        "id": "user-001",
        "name": "Alice Chen",
        "email": "alice@example.com",
        "roles": ["admin"],
        "created_at": "2024-01-01T00:00:00Z",
    },
    "user-002": {
        "id": "user-002",
        "name": "Bob Patel",
        "email": "bob@example.com",
        "roles": ["reviewer"],
        "created_at": "2024-01-01T00:00:00Z",
    },
    "user-003": {
        "id": "user-003",
        "name": "Carol Smith",
        "email": "carol@example.com",
        "roles": [],
        "created_at": "2024-01-01T00:00:00Z",
    },
}

# Host identity

# Host identity — configurable per deployment via INNERLIGHT_HOST env var.
# Set this to match the provider this ingress server is routing toward.
# Examples: claude, gpt, grok
# Defaults to "claude" for this UI ingress deployment.
MODEL_HOST: str = (
    os.environ.get("INNERLIGHT_HOST", "claude").strip().lower() or "claude"
)

# Dynamic provider routing by response type (WQ-dynamic-routing).
# INNERLIGHT_RESOLUTION_MODEL   — provider for resolution turns (response_type == "resolve")
# INNERLIGHT_CLARIFICATION_MODEL — provider for all other general_conversation turns
# Both fall back to MODEL_HOST (INNERLIGHT_HOST) when not set.
_RESOLUTION_MODEL: str = (
    os.environ.get("INNERLIGHT_RESOLUTION_MODEL", "").strip().lower() or ""
)
_CLARIFICATION_MODEL: str = (
    os.environ.get("INNERLIGHT_CLARIFICATION_MODEL", "").strip().lower() or ""
)

# ── Model handler wiring ────────────────────────────────────────────────────
# INNERLIGHT_HOST selects which provider is bound at startup.
# Values: "claude" (default) | "gpt"
# Each provider requires its own API key env var.
# No per-turn switching — host is fixed for the lifetime of the process.
#
# To add a provider: implement a handler function and add a branch below.
# Do not add host-specific reasoning forks; InnerLight runtime stays the
# reasoning authority regardless of which generation backend is selected.

_ANTHROPIC_API_KEY: str = _get_secret("ANTHROPIC_API_KEY").strip()
_OPENAI_API_KEY: str = _get_secret("OPENAI_API_KEY").strip()
_CLAUDE_MODEL: str = os.environ.get(
    "INNERLIGHT_CLAUDE_MODEL", "claude-sonnet-4-6"
).strip()
_GPT_MODEL: str = os.environ.get("INNERLIGHT_GPT_MODEL", "gpt-4o").strip()

_log_setup = False
_wiring_errors: dict[str, str] = {}
_active_host: str = "none"
_host_registry: dict = {}

# ── In-memory conversation history ───────────────────────────────────────
# Used by UI-path conversation handlers only. In-memory; not persisted.
# Bounded by INNERLIGHT_HISTORY_LIMIT (default 20 turns = 40 messages).
_TENANT_CONVERSATION_HISTORY: dict[str, list[dict[str, str]]] = {}
_HISTORY_TURN_LIMIT: int = int(os.environ.get("INNERLIGHT_HISTORY_LIMIT", "20"))

# Thread-local store for the current request's user_id.
# Set by the /chat endpoint before invoking handle_user_turn so that
# conversation handlers (which receive only the payload dict) can resolve
# the correct per-tenant history without runtime changes.
_tls = threading.local()


def _user_history(user_id: str) -> list[dict[str, str]]:
    """Return the conversation history list for a tenant, creating if absent."""
    if user_id not in _TENANT_CONVERSATION_HISTORY:
        _TENANT_CONVERSATION_HISTORY[user_id] = []
    return _TENANT_CONVERSATION_HISTORY[user_id]


def _append_to_history(user_id: str, role: str, content: str) -> None:
    """Append a message to the tenant's history, enforcing the turn cap.

    A 'turn' is one user + one assistant exchange (2 messages).
    When the cap is exceeded, the oldest user+assistant pair is dropped.
    """
    history = _user_history(user_id)
    history.append({"role": role, "content": content})
    max_messages = _HISTORY_TURN_LIMIT * 2
    if len(history) > max_messages:
        # Drop the oldest turn pair (user + assistant).
        del history[:2]


# WQ-057: Build per-provider registry — wire every available provider so
# _dispatch() can select per resolved_provider at turn time.
# Startup default (MODEL_HOST) is also wired as conversation_handler for
# backward-compat with callers that read conversation_handler directly.

if _ANTHROPIC_API_KEY:
    try:
        import anthropic as _anthropic

        _anthropic_client = _anthropic.Anthropic(api_key=_ANTHROPIC_API_KEY)

        def _claude_conversation_handler(payload: dict[str, str]) -> str:
            """Send structured payload to Claude using separate channels.

            payload keys:
                system_context — InnerLight runtime instruction material.
                                 Sent via the Anthropic ``system`` parameter
                                 so Claude treats it as authoritative config.
                user_input     — The human's words only.  Sent as the sole
                                 user message.
                _user_id       — Resolved from thread-local set by /chat endpoint.
                                 Not present in payload; not forwarded to model.
            """
            system_ctx = payload.get("system_context") or ""
            user_input = payload.get("user_input") or ""
            user_id: str = getattr(_tls, "current_user_id", None) or "default"

            # Append the incoming user turn to history before the API call.
            _append_to_history(user_id, "user", user_input)

            # Build the messages list from bounded per-user history.
            messages = list(_user_history(user_id))

            kwargs: dict = {
                "model": _CLAUDE_MODEL,
                "max_tokens": 1024,
                "messages": messages,
            }
            if system_ctx:
                kwargs["system"] = system_ctx
            message = _anthropic_client.messages.create(**kwargs)
            response = message.content[0].text

            # Append assistant response to history.
            _append_to_history(user_id, "assistant", response)
            return response

        _host_registry["claude"] = _claude_conversation_handler
    except Exception as _e:
        _wiring_errors["claude"] = repr(_e)
else:
    _wiring_errors["claude"] = "ANTHROPIC_API_KEY not set"

if _OPENAI_API_KEY:
    try:
        import openai as _openai

        _openai_client = _openai.OpenAI(api_key=_OPENAI_API_KEY)

        def _gpt_conversation_handler(payload: dict[str, str]) -> str:
            """Send structured payload to GPT using separate channels.

            payload keys:
                system_context — InnerLight runtime instruction material.
                                 Sent as a ``system`` role message so GPT
                                 treats it as authoritative instruction.
                user_input     — The human's words only.  Sent as user message.
                _user_id       — Resolved from thread-local set by /chat endpoint.
                                 Not present in payload; not forwarded to model.
            """
            system_ctx = payload.get("system_context") or ""
            user_input = payload.get("user_input") or ""
            user_id: str = getattr(_tls, "current_user_id", None) or "default"

            # Append the incoming user turn to history before the API call.
            _append_to_history(user_id, "user", user_input)

            # Build messages: optional system message, then bounded history.
            messages: list[dict[str, str]] = []
            if system_ctx:
                messages.append({"role": "system", "content": system_ctx})
            messages.extend(_user_history(user_id))

            completion = _openai_client.chat.completions.create(
                model=_GPT_MODEL,
                max_tokens=1024,
                messages=messages,
            )
            response = completion.choices[0].message.content or ""

            # Append assistant response to history.
            _append_to_history(user_id, "assistant", response)
            return response

        _host_registry["gpt"] = _gpt_conversation_handler
    except Exception as _e:
        _wiring_errors["gpt"] = repr(_e)
else:
    _wiring_errors["gpt"] = "OPENAI_API_KEY not set"

_factory_registry, _factory_errors = build_host_registry(
    ProviderFactory(),
    {
        "claude": (_ANTHROPIC_API_KEY, _CLAUDE_MODEL),
        "gpt": (_OPENAI_API_KEY, _GPT_MODEL),
    },
    append_to_history=_append_to_history,
    user_history=_user_history,
    tls=_tls,
)
for _provider, _handler in _factory_registry.items():
    if _provider not in _host_registry and _handler is not None:
        _host_registry[_provider] = _handler
if _factory_errors:
    _wiring_errors.update(_factory_errors)

# Assign registry to router (WQ-057).
_runtime_router.host_registry = _host_registry

# Bind startup-selected host as conversation_handler for backward-compat.
if MODEL_HOST in _host_registry:
    _runtime_router.conversation_handler = _host_registry[MODEL_HOST]
    _active_host = MODEL_HOST
    _log_setup = True
elif _host_registry:
    # Fallback: use first available provider if MODEL_HOST failed.
    _fallback_host = next(iter(_host_registry))
    _runtime_router.conversation_handler = _host_registry[_fallback_host]
    _active_host = _fallback_host
    _log_setup = True

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
log = logging.getLogger("innerlight.ingress")

# Log model wiring status now that logger is available.
if _log_setup:
    _model = _GPT_MODEL if _active_host == "gpt" else _CLAUDE_MODEL
    log.info(
        "conversation_handler=%s model=%s registry_providers=%s",
        _active_host,
        _model,
        list(_host_registry.keys()),
    )
else:
    log.warning(
        "conversation_handler_wiring_failed host=%s — falling back to no_handler mode — errors: %s",
        MODEL_HOST,
        _wiring_errors,
    )

app = FastAPI(title="InnerLight Ingress", version="1.0.0")

# WQ-UNI-3037: module-level logger for startup wiring diagnostics.
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def _on_startup() -> None:
    """WQ-336: Emit a critical system event on service startup."""
    _CRITICAL_EVENT_LOGGER.emit(
        _CriticalEventKind.STARTUP,
        detail="innerlight_ingress service started",
    )

    # WQ-UNI-3037: wire production R2 client onto app.state if (a) no
    # injection has already occurred (dev runner injects at module-import
    # time, before this hook fires) and (b) all R2_* env vars are present.
    # Missing env vars must NOT crash startup — the upload endpoint will
    # surface a 503 ERR_R2_NOT_CONFIGURED at request time. Strict-coverage
    # 100% on this block is enforced via the WQ-UNI-3037 wiring tests.
    if getattr(app.state, "event_r2_client", None) is None:
        try:
            from src.protocols.runtime.storage.uploads.client import (
                R2ConfigError as _R2ConfigError,
                r2_client as _r2_client,
            )

            wrapper = _r2_client()
            # Seam: future refactor may prefer passing the R2Client wrapper
            # directly into handle_event_upload (carrying bucket+region+s3 as
            # one value). For now we unwrap to keep the handler signature
            # stable (raw boto3 S3 client + bucket str).
            app.state.event_r2_client = wrapper.s3
            app.state.event_r2_bucket = wrapper.bucket
            logger.info(
                "event_r2_client_wired bucket=%s region=%s",
                wrapper.bucket,
                wrapper.region,
            )
        except _R2ConfigError as exc:
            logger.warning("event_r2_client_unconfigured detail=%s", exc)


@app.on_event("shutdown")
async def _on_shutdown() -> None:
    """WQ-336: Emit a critical system event on service shutdown."""
    _CRITICAL_EVENT_LOGGER.emit(
        _CriticalEventKind.SHUTDOWN,
        detail="innerlight_ingress service stopping",
    )


DIST_DIR = REPO_ROOT / "ui" / "dist"
if DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")

# ---------------------------------------------------------------------------
# WQ-344: CORS — restrict to known local origins only
# ---------------------------------------------------------------------------
_ALLOWED_ORIGINS = [
    "http://localhost:8010",
    "http://localhost:5173",
    "http://localhost:3000",
    "http://localhost:8080",
    "http://127.0.0.1:8010",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8080",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-API-Key",
        "X-User-Id",
        "X-Requested-With",
        "X-CSRF-Token",
    ],
)


# ---------------------------------------------------------------------------
# WQ-344: Security headers middleware
# Injects standard web security headers on every response.
# ---------------------------------------------------------------------------
class _SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add hardened HTTP security headers to every outgoing response."""

    async def dispatch(
        self, request: _StarletteRequest, call_next
    ) -> _StarletteResponse:
        response: _StarletteResponse = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "geolocation=(), microphone=(), camera=()"
        )
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )
        return response


# ---------------------------------------------------------------------------
# WQ-344: CSRF protection middleware (double-submit cookie pattern)
# State-mutating methods (POST, PATCH, DELETE, PUT) require a matching
# X-CSRF-Token header value to match the csrf_token cookie.  Requests from
# non-browser clients (no Cookie header at all) are exempt so CLI / MCP
# tool callers are not broken.
# ---------------------------------------------------------------------------
_CSRF_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_CSRF_COOKIE_NAME = "csrf_token"
_CSRF_HEADER_NAME = "x-csrf-token"
# WQ-UNI-2989: server-issued opaque session anchor cookie. HttpOnly so JS
# cannot read or write it; rides along automatically on browser fetches with
# credentials: 'include'. The csrf_token cookie is HMAC-bound to its value.
_CSRF_ANCHOR_COOKIE_NAME = "session_anchor"


# WQ-UNI-070: CSRF secret loaded from environment; required in non-test environments.
def _get_csrf_secret() -> bytes:
    """Return the CSRF HMAC secret from the environment.

    Raises ValueError if ORIN_CSRF_SECRET is not set and we are not in a
    test environment (detected by PYTEST_CURRENT_TEST being set).
    """
    secret = os.environ.get("ORIN_CSRF_SECRET", "")
    if not secret:
        if os.environ.get("PYTEST_CURRENT_TEST"):
            # Allow a fixed test secret so unit tests don't require env setup.
            return b"test-csrf-secret-do-not-use-in-production"
        raise ValueError(
            "ORIN_CSRF_SECRET environment variable is required but not set. "
            "Set it to a long random string before starting the server."
        )
    return secret.encode()


def _generate_csrf_token(session_id: str) -> str:  # WQ-UNI-070
    """Return an HMAC-SHA256 hex digest bound to *session_id*.

    The token is derived deterministically so it can be re-verified without
    server-side storage.
    """
    secret = _get_csrf_secret()
    return hmac.new(secret, session_id.encode(), digestmod=hashlib.sha256).hexdigest()


def _verify_csrf_token(token: str, session_id: str) -> bool:  # WQ-UNI-070
    """Return True iff *token* is the valid HMAC-bound CSRF token for *session_id*.

    Uses hmac.compare_digest to prevent timing attacks.
    """
    expected = _generate_csrf_token(session_id)
    return hmac.compare_digest(token, expected)


class _CSRFMiddleware(BaseHTTPMiddleware):
    """Enforce double-submit CSRF protection on mutating endpoints."""

    async def dispatch(
        self, request: _StarletteRequest, call_next
    ) -> _StarletteResponse:
        # WQ-UNI-2989: anchor is now read from the HttpOnly session_anchor
        # cookie (server-issued below), not from X-User-Id. Path-based
        # exemptions previously required as a workaround are removed —
        # browser-origin POSTs now produce a valid CSRF token via the
        # cookie pair the server issues on the GET that bootstraps them.
        if request.method.upper() not in _CSRF_SAFE_METHODS:
            cookie_token: str | None = request.cookies.get(_CSRF_COOKIE_NAME)
            # Only enforce when a browser-style Cookie header is present.
            # Programmatic / MCP callers send no cookies and are not CSRF targets.
            # Bearer-token auth is treated as programmatic even when a cookie is
            # also present (tests and API clients may accumulate cookies across
            # calls but remain programmatic by virtue of carrying the token).
            auth_header = (
                request.headers.get("authorization")
                or request.headers.get("Authorization")
                or ""
            )
            is_bearer_auth = auth_header.lower().startswith("bearer ")
            if cookie_token is not None and not is_bearer_auth:
                header_token: str | None = request.headers.get(_CSRF_HEADER_NAME)
                anchor_cookie: str | None = request.cookies.get(
                    _CSRF_ANCHOR_COOKIE_NAME
                )
                if (
                    not header_token
                    or not anchor_cookie
                    or not hmac.compare_digest(header_token, cookie_token)
                    or not _verify_csrf_token(header_token, anchor_cookie)
                ):
                    return JSONResponse(
                        status_code=403,
                        content={"error": "CSRF token missing or invalid"},
                    )
        response: _StarletteResponse = await call_next(request)
        # Issue cookies on the response when either is missing on the inbound
        # request. Idempotent: if both are already present we do nothing
        # (no rotation on every GET).
        inbound_anchor = request.cookies.get(_CSRF_ANCHOR_COOKIE_NAME)
        inbound_csrf = request.cookies.get(_CSRF_COOKIE_NAME)
        if inbound_anchor is None or inbound_csrf is None:
            # Reuse the inbound anchor if present (only csrf cookie went missing);
            # otherwise mint a fresh opaque server-side anchor.
            anchor_value = inbound_anchor or uuid.uuid4().hex
            csrf_value = _generate_csrf_token(anchor_value)
            is_secure = request.url.scheme == "https"
            response.set_cookie(
                _CSRF_ANCHOR_COOKIE_NAME,
                anchor_value,
                samesite="strict",
                httponly=True,
                secure=is_secure,
                path="/",
            )
            response.set_cookie(
                _CSRF_COOKIE_NAME,
                csrf_value,
                samesite="strict",
                httponly=False,
                secure=is_secure,
                path="/",
            )
        return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc: RequestValidationError):
    first_error = exc.errors()[0]
    return JSONResponse(
        status_code=422,
        content={"error": first_error["msg"], "field": first_error["loc"][-1]},
    )


# ---------------------------------------------------------------------------
# WQ-253: Access & API Audit Logging middleware
# Instruments every request/response cycle. Runs after CORS resolution.
# ---------------------------------------------------------------------------


class _AccessAuditMiddleware(BaseHTTPMiddleware):
    """Append an AccessLogEntry for every HTTP request handled by this server."""

    async def dispatch(
        self, request: _StarletteRequest, call_next
    ) -> _StarletteResponse:
        method: str = request.method
        # Use path (not full URL) so we don't log query strings into the endpoint field.
        endpoint: str = request.url.path

        started = time.time()
        response: _StarletteResponse = await call_next(request)
        duration_ms: int = int((time.time() - started) * 1000)

        # WQ-UNI-2993 Layer 4: derive actor_id from the principal that the
        # require_scope dependency stamped on request.state during dispatch.
        # Middleware runs AFTER call_next, so the dependency has already
        # populated it for authenticated routes.
        principal = getattr(request.state, "principal", None)
        actor_id = _principal_actor_id(principal)
        org_id = _principal_org_id(principal)
        # Legacy override for unauthenticated bootstrap paths — healthz /
        # docs / openapi / setup / login all remain anonymous by design.

        status_code: int = response.status_code
        if status_code == 401 or status_code == 403:
            outcome = "unauthorized"
        elif status_code == 404:
            outcome = "not_found"
        elif status_code >= 400:
            outcome = "error"
        else:
            outcome = "success"

        try:
            _ACCESS_LOG.append(
                actor_id=actor_id,
                method=method,
                endpoint=endpoint,
                status_code=status_code,
                outcome=outcome,
                duration_ms=duration_ms,
                org_id=org_id,
            )
        except Exception as _exc:
            # Never let audit logging break the request path.
            log.warning("access_log_append_failed endpoint=%s err=%s", endpoint, _exc)

        return response


class _LegacyEnvWarningMiddleware(BaseHTTPMiddleware):
    """
    WQ-UNI-2990 — re-attach the Warning response header whenever the legacy
    INNERLIGHT_API_TOKEN env path authenticated the request. Necessary because
    HTTPException paths bypass the dependency-level `response.headers` mutation.
    """

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if getattr(request.state, "legacy_env_warning", False):
            response.headers["Warning"] = (
                '299 - "INNERLIGHT_API_TOKEN deprecated; migrate to per-org '
                'key with admin scope before release N+1"'
            )
        return response


app.add_middleware(_AccessAuditMiddleware)
app.add_middleware(_SecurityHeadersMiddleware)
app.add_middleware(_CSRFMiddleware)
app.add_middleware(_LegacyEnvWarningMiddleware)


# ---------------------------------------------------------------------------
# Agent System — in-memory store (spec: max 7, progressive reveal, no preload)
# ---------------------------------------------------------------------------

_signal_engine = SignalEngine()

_MAX_AGENTS = 7

# Human-readable agent names mapped from signal category.
# Archetype labels are never exposed to the user.
_SIGNAL_TO_AGENT_NAME: dict[str, str] = {
    "decision": "Decision Agent",
    "boundary": "Boundary Agent",
    "creation": "Creation Agent",
    "care": "Care Agent",
    "insight": "Insight Agent",
}

_SIGNAL_TO_AGENT_DESC: dict[str, str] = {
    "decision": "Helps you move forward with clarity when facing choices.",
    "boundary": "Supports you in protecting your energy and setting clear limits.",
    "creation": "Brings your ideas and visions into form.",
    "care": "Holds space for connection, healing, and what matters most.",
    "insight": "Surfaces patterns and deeper meaning beneath the surface.",
}

# Per-tenant agent stores — user_id → {agent_id → agent dict}.
# Agents accumulate progressively per user; none are preloaded.
_TENANT_AGENTS: dict[str, dict[str, dict]] = {}

# Per-tenant session stores — user_id → [session entry, ...].
# Each entry contains: session_id, signal, resolution, timestamp, tag.
# Only resolution-type turns are recorded. No transcript is stored.
_TENANT_SESSIONS: dict[str, list] = {}

# Per-tenant prior signal — user_id → last resolved signal.
# Tracks signal context per user for persistence scoring on next turn.
_TENANT_PRIOR_SIGNAL: dict[str, Optional[str]] = {}


def _safe_user_id(user_id: str) -> str:
    """Sanitize user_id for safe use as a filename component."""
    safe = "".join(c for c in user_id if c.isalnum() or c in "-_")[:64]
    return safe or "default"


def _user_agents(user_id: str) -> dict[str, dict]:
    """Return the agent store for a tenant, creating it if absent."""
    if user_id not in _TENANT_AGENTS:
        _TENANT_AGENTS[user_id] = {}
    return _TENANT_AGENTS[user_id]


def _user_sessions(user_id: str) -> list:
    """Return the sessions list for a tenant, creating it if absent."""
    if user_id not in _TENANT_SESSIONS:
        _TENANT_SESSIONS[user_id] = []
    return _TENANT_SESSIONS[user_id]


# ---------------------------------------------------------------------------
# Persistence layer — agents and sessions only
# Signal candidates, evaluation scores, and internal runtime state are
# never persisted. Menu unlock state is derived from whether agents /
# sessions are non-empty after load.
# ---------------------------------------------------------------------------

_PERSISTENCE_DIR = REPO_ROOT / "runtime_state" / "persistence"

# WQ-053: sentinel strings that must never appear in a response returned
# to the product surface. If any of these are present the response is
# considered contaminated and is replaced with a safe fallback before
# it is returned to the caller or written to session history.
_CONTAMINATION_SENTINELS: tuple[str, ...] = (
    "[INNERLIGHT IDENTITY CONTEXT]",
    "[INNERLIGHT SIGNAL CONTEXT]",
    "[INNERLIGHT MEMORY CONTEXT]",
    "[INNERLIGHT PERSISTENT CONTEXT]",
    "[/INNERLIGHT IDENTITY CONTEXT]",
    "[/INNERLIGHT SIGNAL CONTEXT]",
    "[/INNERLIGHT MEMORY CONTEXT]",
    "[/INNERLIGHT PERSISTENT CONTEXT]",
)
_CONTAMINATION_FALLBACK = "I'm here. What's on your mind?"


def _is_contaminated(text: str) -> bool:
    """Return True if text contains internal context block markers."""
    return any(sentinel in text for sentinel in _CONTAMINATION_SENTINELS)


def _load_state() -> None:
    """Load persisted agents and sessions for all tenants from disk at startup."""
    try:
        _PERSISTENCE_DIR.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        log.warning("persistence_dir_create_failed err=%s", exc)
        return

    for agents_file in _PERSISTENCE_DIR.glob("agents_*.json"):
        user_id = agents_file.stem[len("agents_") :]
        try:
            loaded = json.loads(agents_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                _TENANT_AGENTS[user_id] = loaded
                log.info("persistence_loaded user=%s agents=%d", user_id, len(loaded))
        except Exception as exc:
            log.warning("persistence_load_failed user=%s agents err=%s", user_id, exc)

    for sessions_file in _PERSISTENCE_DIR.glob("sessions_*.json"):
        user_id = sessions_file.stem[len("sessions_") :]
        try:
            loaded = json.loads(sessions_file.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                _TENANT_SESSIONS[user_id] = loaded
                log.info("persistence_loaded user=%s sessions=%d", user_id, len(loaded))
        except Exception as exc:
            log.warning("persistence_load_failed user=%s sessions err=%s", user_id, exc)


def _save_agents(user_id: str) -> None:
    """Persist agent store for a tenant to disk. Silent on failure."""
    try:
        safe_id = _safe_user_id(user_id)
        (_PERSISTENCE_DIR / f"agents_{safe_id}.json").write_text(
            json.dumps(_user_agents(user_id), indent=2), encoding="utf-8"
        )
    except Exception as exc:
        log.warning("persistence_save_failed user=%s agents err=%s", user_id, exc)


def _save_sessions(user_id: str) -> None:
    """Persist sessions list for a tenant to disk. Silent on failure."""
    try:
        safe_id = _safe_user_id(user_id)
        (_PERSISTENCE_DIR / f"sessions_{safe_id}.json").write_text(
            json.dumps(_user_sessions(user_id), indent=2), encoding="utf-8"
        )
    except Exception as exc:
        log.warning("persistence_save_failed user=%s sessions err=%s", user_id, exc)


# Load persisted state at startup before any requests are served.
_load_state()


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _get_or_reveal_agent(signal_category: str, user_id: str) -> Optional[dict]:
    """
    Return the existing agent for this signal category, or reveal a new one.

    Rules:
      - One agent per signal category per tenant (idempotent reveal).
      - Max 7 agents total per tenant; if cap is reached and no agent exists
        for this signal, return None (cap enforced, no forced generation).
      - Agents are generated only from signal; no manual creation.
    """
    agents = _user_agents(user_id)
    for agent in agents.values():
        if agent["signal"] == signal_category:
            return agent

    if len(agents) >= _MAX_AGENTS:
        return None

    agent_id = str(uuid.uuid4())
    agent = {
        "id": agent_id,
        "name": _SIGNAL_TO_AGENT_NAME.get(
            signal_category, f"{signal_category.title()} Agent"
        ),
        "signal": signal_category,
        "short_description": _SIGNAL_TO_AGENT_DESC.get(signal_category, ""),
        "tone": "neutral",
        "language": "direct",
        "emphasis": "clear",
        "status": "revealed",
        "revealed_at": _now_iso(),
    }
    agents[agent_id] = agent
    log.info(
        "agent_revealed user=%s agent_id=%s name=%r", user_id, agent_id, agent["name"]
    )
    _save_agents(user_id)
    return agent


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class Turn(BaseModel):
    message: str


class AgentUpdate(BaseModel):
    tone: Optional[str] = None
    language: Optional[str] = None
    emphasis: Optional[str] = None


# ---------------------------------------------------------------------------
# Artifact handoff stub
# ---------------------------------------------------------------------------


def _phase1_artifact_handoff_handler(bundle_path: Path) -> bool:
    """
    Phase 1 stub — conservative and honest.
    Returns False to preserve truth-bound artifact state.
    Replace with real host-native attachment logic when ready.
    """
    return False


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/healthz")
def healthz():
    return {
        "ok": True,
        "service": "innerlight_ingress",
        "version": "1.0.0",
        "model_host": MODEL_HOST,
    }


@app.get("/api/metrics")
def get_metrics():
    """
    WQ-336: System observability — runtime metrics snapshot.

    Returns per-operation latency (p50/p95/p99), error rate, and
    throughput (requests per second over a 60-second rolling window)
    from the module-level RequestMetricsCollector.

    Response shape:
        {
            "collected_at": "<ISO-8601>",
            "operations": [
                {
                    "label": str,
                    "total_calls": int,
                    "error_count": int,
                    "error_rate": float,
                    "throughput_rps": float,
                    "latency_p50_ms": float | null,
                    "latency_p95_ms": float | null,
                    "latency_p99_ms": float | null,
                    "latency_min_ms": float | null,
                    "latency_max_ms": float | null,
                    "sampled_at": str
                },
                ...
            ]
        }
    """
    return _get_metrics_summary()


@app.get("/api/metrics/events")
def get_system_events(limit: int = Query(default=100, ge=1, le=1000)):
    """
    WQ-336: Return the most recent critical system events.

    Query parameters:
        limit  — number of events to return (1–1000, default 100)

    Response shape:
        {
            "events": [
                {
                    "event_id": str,
                    "service_id": str,
                    "kind": str,
                    "timestamp": str,
                    "detail": str | null
                },
                ...
            ]
        }
    """
    events = _CRITICAL_EVENT_LOGGER.read_recent(limit=limit)
    return {"events": events}


@app.get("/api/trust/public-key")
def get_public_key():
    """
    WQ-293: Return the verification public key for artifact verification.

    Returns the Base16-encoded Ed25519 verification public key that third parties
    can use to verify decision artifacts signed by the orin-system authority.

    Response fields:
        key_id:       Identifier of the signing key
        issuer_id:    Identifier of the signing authority
        algorithm:    Signing algorithm ("Ed25519")
        public_key:   Base16-encoded Ed25519 verification public key
    """
    if not _VERIFICATION_KEY_PATH.exists():
        raise HTTPException(
            status_code=503, detail="Verification key not yet bootstrapped"
        )

    key_hex = _VERIFICATION_KEY_PATH.read_text(encoding="utf-8").strip()
    return {
        "key_id": "orin-decision-artifact-key-2026",
        "issuer_id": "orin-system",
        "algorithm": "Ed25519",
        "public_key": key_hex,
    }


@app.get("/debug")
def debug():
    """WQ-057: Surface resolved_provider for last conversation turn and registry state."""
    return {
        "active_host": _active_host,
        "model_host_env": MODEL_HOST,
        "registry_providers": list(_host_registry.keys()),
        "last_resolved_provider": getattr(
            _runtime_router, "_last_resolved_provider", ""
        ),
        "wiring_errors": _wiring_errors,
    }


@app.get("/agents")
def list_agents(
    limit: int = Query(100, ge=1, le=1000, description="Max agents to return"),
    offset: int = Query(0, ge=0, description="Skip first N agents"),
    x_user_id: str = Header(default="default"),
):
    """Return the current agent roster in reveal order."""
    agents_sorted = sorted(
        _user_agents(x_user_id).values(), key=lambda a: a["revealed_at"]
    )
    total = len(agents_sorted)
    page = agents_sorted[offset : offset + limit]
    return {"agents": page, "total": total, "limit": limit, "offset": offset}


@app.patch("/agents/{agent_id}")
def update_agent(
    agent_id: str, update: AgentUpdate, x_user_id: str = Header(default="default")
):
    """Update tone, language, or emphasis for an agent. Spec: allowed CRUD."""
    agents = _user_agents(x_user_id)
    if agent_id not in agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent = agents[agent_id]
    if update.tone is not None:
        agent["tone"] = update.tone.strip()
    if update.language is not None:
        agent["language"] = update.language.strip()
    if update.emphasis is not None:
        agent["emphasis"] = update.emphasis.strip()
    _save_agents(x_user_id)
    log.info("agent_updated user=%s agent_id=%s", x_user_id, agent_id)
    return {"agent": agent}


@app.delete("/agents/{agent_id}")
def delete_agent(agent_id: str, x_user_id: str = Header(default="default")):
    """Delete an agent. Spec: delete is allowed CRUD."""
    agents = _user_agents(x_user_id)
    if agent_id not in agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    del agents[agent_id]
    _save_agents(x_user_id)
    log.info("agent_deleted user=%s agent_id=%s", x_user_id, agent_id)
    return {"deleted": agent_id}


@app.get("/sessions")
def list_sessions(
    limit: int = Query(100, ge=1, le=1000, description="Max sessions to return"),
    offset: int = Query(0, ge=0, description="Skip first N sessions"),
    x_user_id: str = Header(default="default"),
):
    """Return sessions timeline — signal + resolution pairs, newest first."""
    all_sessions = list(reversed(_user_sessions(x_user_id)))
    total = len(all_sessions)
    page = all_sessions[offset : offset + limit]
    return {"sessions": page, "total": total, "limit": limit, "offset": offset}


@app.get("/state")
def get_state(x_user_id: str = Header(default="default")):
    """Return minimal UI unlock state derived from persisted data.
    No internal runtime data is exposed — only whether agents / sessions
    are non-empty, which drives menu unlock on page load."""
    return {
        "agents_unlocked": len(_user_agents(x_user_id)) > 0,
        "sessions_unlocked": len(_user_sessions(x_user_id)) > 0,
    }


_MONITOR_TAXONOMY = {
    "No Provenance": {
        "weight": 0.30,
        "description": "Output cannot be traced to a verifiable source or authority.",
        "prescribed_fix": "Attach a provenance reference to every output: source document, commit, or canonical artifact.",
    },
    "Assumed Authority": {
        "weight": 0.25,
        "description": "A decision or action is taken without confirmed authority to do so.",
        "prescribed_fix": "Require explicit authority declaration before any write or decision step.",
    },
    "Stale Inputs": {
        "weight": 0.20,
        "description": "Workflow consumes inputs that may have changed since they were last verified.",
        "prescribed_fix": "Add an input freshness check at the start of each workflow run.",
    },
    "No Execution Boundary": {
        "weight": 0.15,
        "description": "The workflow has no defined start/stop boundary, making partial runs ambiguous.",
        "prescribed_fix": "Define explicit entry and exit contracts for each workflow.",
    },
    "Manual-Only Verification": {
        "weight": 0.10,
        "description": "Correctness relies entirely on human review with no automated checks.",
        "prescribed_fix": "Add at least one automated assertion or schema validation gate.",
    },
}

_BASELINES_PATH = REPO_ROOT / "runtime_state" / "monitor" / "baselines.json"

# ---------------------------------------------------------------------------
# Override service singleton — WQ-243 / WQ-244
# ---------------------------------------------------------------------------

_OVERRIDE_STORE_PATH = REPO_ROOT / "runtime_state" / "override_store.json"
_USERS_PATH = REPO_ROOT / "runtime_state" / "auth" / "users.json"


def _resolve_rule_id_from_trace(trace_id: str) -> str | None:
    """Look up the rule_id recorded on the RULE_DECISION event for this trace.

    Returns None when the trace is absent or has no RULE_DECISION event.
    """
    try:
        from src.protocols.runtime.state.causal_trace_log import get_trace_events

        for e in get_trace_events(trace_id=trace_id) or []:
            if e.event_type == "RULE_DECISION":
                rid = e.output_state.get("rule_id")
                if rid:
                    return rid
    except Exception:
        pass
    return None


_POLICY_BINDINGS_PATH = (
    REPO_ROOT / "runtime_state" / "governance" / "policy_bindings.json"
)


def _resolve_policy_references_for_rule(rule_id: str | None) -> list[dict]:
    """Return the list of policy_references for the currently-active bindings on rule_id.

    Each reference carries the policy_id, policy_version, and binding_id —
    the three fields an auditor needs to trace a runtime decision back to
    the written policy in force at decision time. Returns [] if the rule
    has no active bindings.
    """
    if not rule_id:
        return []
    try:
        from src.protocols.runtime.governance.policy_binding_store import PolicyBindingStore

        store = PolicyBindingStore(bindings_path=str(_POLICY_BINDINGS_PATH))
        actives = store.get_current_bindings_for_rule(rule_id)
        return [
            {
                "policy_id": b.policy_id,
                "policy_version": b.policy_version,
                "binding_id": b.binding_id,
            }
            for b in actives
        ]
    except Exception:
        return []


def _resolve_user_name(user_id: str | None) -> str | None:
    """Look up a human-readable name for a user_id from the dashboard user store.

    Returns None if the id is falsy or can't be resolved. Best-effort — a
    missing or malformed users.json shouldn't prevent artifact emission.
    """
    if not user_id:
        return None
    try:
        with open(_USERS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        records = (
            data
            if isinstance(data, list)
            else data.get(
                "users", list(data.values()) if isinstance(data, dict) else []
            )
        )
        for u in records:
            uid = u.get("user_id") or u.get("id")
            if uid == user_id:
                return u.get("name") or u.get("email")
    except Exception:
        pass
    return None


_override_store = _OverrideStore(store_path=_OVERRIDE_STORE_PATH)
_override_service = _OverrideService(
    event_log=_EVENT_LOG, override_store=_override_store
)


# ---------------------------------------------------------------------------
# Pydantic models for override API — WQ-243 / WQ-244
# ---------------------------------------------------------------------------


class ApproverAuthorityContextIn(BaseModel):
    """Approver authority context for override approval — matches ApproverAuthorityContext fields."""

    actor_id: str
    state_id: str
    authority_basis: str
    provenance_chain: list[str]
    context_scope: str
    issued_at: str
    expires_at: Optional[str] = None
    continuity_rule: str
    revocation_status: str
    supersession_status: str


class ApproveRequest(BaseModel):
    """Request body for POST /api/overrides/{override_id}/approve."""

    approver_context: ApproverAuthorityContextIn
    turn_number: int
    trace_id: str


class RejectRequest(BaseModel):
    """Request body for POST /api/overrides/{override_id}/reject."""

    turn_number: int
    trace_id: str


class CreateOverrideRequest(BaseModel):
    """Request body for POST /api/overrides."""

    requesting_actor_id: str
    reason: str
    target_trace_id: str
    target_workflow_id: str
    target_state_id: Optional[str] = None
    original_decision_id: Optional[str] = None
    expires_at: Optional[str] = None


def _derive_trace_info(target_trace_id: str) -> tuple[Optional[str], Optional[str]]:
    """
    Derive target_state_id and original_decision_id from a trace.

    Looks up the first RULE_DECISION event in the trace to extract:
      - state_id  → used as target_state_id
      - decision_id → used as original_decision_id

    Returns (target_state_id, original_decision_id), each None if not found.
    """
    events = _get_causal_trace_events(trace_id=target_trace_id)
    for ev in events:
        if ev.event_type == "RULE_DECISION":
            state_id = ev.output_state.get("state_id") if ev.output_state else None
            decision_id = (
                ev.output_state.get("decision_id") if ev.output_state else None
            )
            return state_id, decision_id
    return None, None


# ── Real-time event stream via WebSocket ────────────────────────────
@app.websocket("/api/ws/events")
async def ws_events(websocket: WebSocket):
    """Real-time event stream for governance activity.

    Clients authenticate via ?token=<api-key> query parameter.
    Subscribes to the process-wide EventBus and forwards events
    filtered by org. System-level keys see all events; regular org
    keys see only events matching their org_id. Heartbeat ping every 30s.
    """
    token = websocket.query_params.get("token", "")
    if not token:
        await websocket.close(code=4001)
        return

    # Validate token against per-org keys
    from src.protocols.runtime.auth.api_key_auth import resolve_api_key as _resolve_api_key

    key_record = _resolve_api_key(token)
    if key_record is None:
        await websocket.close(code=4001)
        return

    ws_org_id: str = key_record["org_id"]
    ws_is_system: bool = key_record.get("is_system", False)

    await websocket.accept()
    queue = _EVENT_BUS.subscribe()
    try:
        while True:
            try:
                # Run blocking queue.get in thread pool so event loop stays free
                msg = await _asyncio.get_event_loop().run_in_executor(
                    None, lambda: queue.get(timeout=30)
                )
                # Per-org filtering: system key sees all, regular key sees only own org
                if not ws_is_system:
                    try:
                        parsed = json.loads(msg)
                        event_org_id = parsed.get("data", {}).get("org_id")
                        if event_org_id and event_org_id != ws_org_id:
                            continue
                    except (json.JSONDecodeError, AttributeError):
                        pass  # malformed — let through
                await websocket.send_text(msg)
            except _Empty:
                # Heartbeat ping
                try:
                    await websocket.send_text(
                        json.dumps(
                            {
                                "event": "heartbeat",
                                "ts": datetime.now(timezone.utc).isoformat(),
                            }
                        )
                    )
                except Exception:
                    break
    except Exception:
        pass
    finally:
        _EVENT_BUS.unsubscribe(queue)


@app.post("/api/overrides")
def create_override(
    body: CreateOverrideRequest,
    x_user_id: str = Header(default="default"),
):
    """
    Create a new override request (status PENDING).

    Auth: x_user_id header (internal service-to-service only).

    Request body:
        requesting_actor_id: str — actor creating the override request
        reason: str              — human-readable justification
        target_trace_id: str     — causal trace being overridden
        target_workflow_id: str  — workflow being overridden
        target_state_id: str     — governance state being overridden (optional; derived from trace if not provided)
        original_decision_id: str — the gdec_... that blocked the workflow (optional; derived from trace if not provided)
        expires_at: str          — ISO8601 UTC expiry (optional; defaults to 24h from now)

    Response:
        { "override": OverrideItem }

    Errors:
        400 — missing required field (requesting_actor_id, reason, target_trace_id, target_workflow_id)
        404 — trace not found (no events for target_trace_id)
    """
    # Validate required fields
    if not body.requesting_actor_id:
        raise HTTPException(status_code=400, detail="requesting_actor_id is required")
    if not body.reason:
        raise HTTPException(status_code=400, detail="reason is required")
    if not body.target_trace_id:
        raise HTTPException(status_code=400, detail="target_trace_id is required")
    if not body.target_workflow_id:
        raise HTTPException(status_code=400, detail="target_workflow_id is required")

    # Derive target_state_id and original_decision_id from trace if not provided
    target_state_id = body.target_state_id
    original_decision_id = body.original_decision_id
    if target_state_id is None or original_decision_id is None:
        derived_state, derived_decision = _derive_trace_info(body.target_trace_id)
        if target_state_id is None:
            target_state_id = derived_state
        if original_decision_id is None:
            original_decision_id = derived_decision

    # 404 if trace not found (no events returned and we needed to derive)
    if target_state_id is None or original_decision_id is None:
        raise HTTPException(
            status_code=404,
            detail=f"Trace {body.target_trace_id} not found or missing RULE_DECISION event",
        )

    # Apply default TTL: 24h from now
    if body.expires_at:
        expires_at = body.expires_at
    else:
        from datetime import timedelta

        default_expiry = datetime.now(timezone.utc) + timedelta(hours=24)
        expires_at = default_expiry.isoformat()

    # Create the override request
    request, errors = _override_service.create_request(
        requesting_actor_id=body.requesting_actor_id,
        reason=body.reason,
        target_trace_id=body.target_trace_id,
        target_workflow_id=body.target_workflow_id,
        target_state_id=target_state_id,
        original_decision_id=original_decision_id,
        expires_at=expires_at,
    )

    if errors:
        raise HTTPException(status_code=400, detail=f"Validation errors: {errors}")

    # Build OverrideItem response from the returned OverrideRequest
    override_item = {
        "override_id": request.override_id,
        "requesting_actor_id": request.requesting_actor_id,
        "reason": request.reason,
        "target_trace_id": request.target_trace_id,
        "target_workflow_id": request.target_workflow_id,
        "target_state_id": request.target_state_id,
        "original_decision_id": request.original_decision_id,
        "status": request.status.value,
        "requested_at": request.requested_at,
        "expires_at": request.expires_at,
        "governance_decision_id": request.governance_decision_id,
        "approver_context": (
            request.approver_context.to_authority_legitimacy_packet_dict()
            if request.approver_context
            else None
        ),
        "continuity_rule": (
            request.approver_context.continuity_rule
            if request.approver_context
            else None
        ),
        "revocation_status": (
            request.approver_context.revocation_status
            if request.approver_context
            else None
        ),
        "supersession_status": (
            request.approver_context.supersession_status
            if request.approver_context
            else None
        ),
    }

    return {"override": override_item}


@app.get("/monitor")
def get_monitor():
    """Return workflow baseline data and gap taxonomy for the monitoring dashboard."""
    workflows = []
    if _BASELINES_PATH.exists():
        try:
            raw = json.loads(_BASELINES_PATH.read_text(encoding="utf-8"))
            for entry in raw.values():
                workflows.append(
                    {
                        "workflow_name": entry.get("workflow_name", ""),
                        "gap_labels": entry.get("gap_labels", []),
                        "total_weight": entry.get("total_weight", 0.0),
                        "assessed_at": entry.get("assessed_at", ""),
                        # WQ-252 — Workflow Ownership & Assignment
                        "owner_id": entry.get("owner_id"),
                        "default_approver_ids": entry.get("default_approver_ids", []),
                        "assigned_at": entry.get("assigned_at"),
                        "assigned_by": entry.get("assigned_by"),
                    }
                )
        except Exception:
            workflows = []
    return {"workflows": workflows, "taxonomy": _MONITOR_TAXONOMY}


# ---------------------------------------------------------------------------
# /api/compliance/eu-ai-act — WQ-243
# ---------------------------------------------------------------------------


@app.get("/api/compliance/eu-ai-act")
def get_eu_ai_act_alignment(
    x_user_id: str = Header(default="default"),
    event_log_path: Optional[str] = Query(
        None,
        description="Optional path to WQ-236 event log for window-based report",
    ),
    window_start_iso: Optional[str] = Query(
        None,
        description="ISO8601 inclusive lower bound for report window",
    ),
    window_end_iso: Optional[str] = Query(
        None,
        description="ISO8601 inclusive upper bound for report window",
    ),
):
    """
    Return EU AI Act alignment section from the compliance report.

    If event_log_path and window bounds are provided, generates a full compliance
    report and returns its eu_ai_act_alignment section. Otherwise returns a
    standalone EU AI Act alignment assessment.

    Auth: x_user_id header (internal service-to-service, WQ-244 consumer).
    """
    if event_log_path and window_start_iso is not None and window_end_iso is not None:
        # Full report — generate for the window
        report_input = ComplianceReportInput(
            window_start_iso=window_start_iso,
            window_end_iso=window_end_iso,
            event_log_path=event_log_path,
        )
        report = _generate_compliance_report(report_input)
        if report.eu_ai_act_alignment is None:
            raise HTTPException(
                status_code=500, detail="EU AI Act alignment not available"
            )
        return report.eu_ai_act_alignment

    # Standalone EU AI Act assessment (no window required)
    from src.protocols.runtime.audit.compliance_report import _assess_eu_ai_act_alignment

    alignment = _assess_eu_ai_act_alignment()
    return alignment


@app.get("/api/compliance/eu-ai-act/export")
def export_compliance_report(
    x_user_id: str = Header(default="default"),
    event_log_path: str = Query(
        "runtime_state/wq236_event_log.jsonl",
        description="Path to the WQ-236 JSONL event log",
    ),
    window_start_iso: Optional[str] = Query(
        None,
        description="ISO8601 inclusive lower bound",
    ),
    window_end_iso: Optional[str] = Query(
        None,
        description="ISO8601 inclusive upper bound",
    ),
):
    """
    Generate and return the full compliance report as JSON, including the
    EU AI Act alignment section.

    Auth: x_user_id header (internal service-to-service, WQ-244 consumer).
    """
    report_input = ComplianceReportInput(
        window_start_iso=window_start_iso,
        window_end_iso=window_end_iso,
        event_log_path=event_log_path,
    )
    try:
        report = _generate_compliance_report(report_input)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return report.to_dict()


# ---------------------------------------------------------------------------
# /api/compliance/sla-metrics — WQ-254 Governance SLA & Enforcement Timing
# ---------------------------------------------------------------------------


@app.get("/api/compliance/sla-metrics")
def get_sla_metrics(
    x_user_id: str = Header(default="default"),
    event_log_path: str = Query(
        "runtime_state/wq236_event_log.jsonl",
        description="Path to the WQ-236 JSONL event log",
    ),
    window_start_iso: Optional[str] = Query(
        None,
        description="ISO8601 inclusive lower bound",
    ),
    window_end_iso: Optional[str] = Query(
        None,
        description="ISO8601 inclusive upper bound",
    ),
):
    """
    Return SLA timing metrics for governance enforcement decisions.

    Computes time_to_first_review, time_to_decision, and time_to_enforcement
    from event timestamps in the WQ-236 event log. Returns per-event records
    and aggregate summary (avg/min/max/count) for each metric.

    WQ-254 — Governance SLA & Enforcement Timing Metrics.
    """
    report_input = ComplianceReportInput(
        window_start_iso=window_start_iso,
        window_end_iso=window_end_iso,
        event_log_path=event_log_path,
    )
    try:
        report = _generate_compliance_report(report_input)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return report.sla_metrics or {"per_event": [], "summary": {}}


# ---------------------------------------------------------------------------
# /api/coverage/* — WQ-250 Policy Coverage & Control Status Tracking
# ---------------------------------------------------------------------------

from src.protocols.runtime.audit.control_coverage import (
    sync_with_framework_mappings as _sync_coverage,
    get_current_status as _get_control_status,
    get_control_history as _get_control_history,
    update_control_status as _update_control_status,
    generate_coverage_snapshot as _generate_snapshot,
    load_coverage_snapshot as _load_snapshot,
    export_coverage_report as _export_coverage_report,
    PolicyControl,
    CoverageSnapshot,
    ControlStatusEvent,
)


@app.get("/api/coverage/{framework}")
def get_coverage_snapshot(
    framework: str,
    x_user_id: str = Header(default="default"),
    control_id: Optional[str] = Query(
        None,
        description="Optional specific control_id to filter the snapshot",
    ),
):
    """
    Return current CoverageSnapshot for a framework.

    If control_id is provided, returns only that single PolicyControl record.

    Auth: x_user_id header.
    """
    snapshot = _generate_snapshot(framework)
    if control_id:
        filtered = [c for c in snapshot.controls if c.control_id == control_id]
        if not filtered:
            raise HTTPException(
                status_code=404,
                detail=f"Control {control_id} not found under framework {framework}",
            )
        # Return the single control as a dict
        return filtered[0].to_dict()
    return snapshot.to_dict()


@app.get("/api/coverage/{framework}/{control_id}")
def get_control_details(
    framework: str,
    control_id: str,
    x_user_id: str = Header(default="default"),
):
    """
    Return PolicyControl record + history for a specific control.

    Auth: x_user_id header.
    """
    ctrl = _get_control_status(framework, control_id)
    if ctrl is None:
        raise HTTPException(
            status_code=404,
            detail=f"Control {framework}/{control_id} not found",
        )
    return ctrl.to_dict()


@app.get("/api/coverage/{framework}/{control_id}/history")
def get_control_event_history(
    framework: str,
    control_id: str,
    x_user_id: str = Header(default="default"),
    limit: Optional[int] = Query(0, description="Max events to return (0 = all)"),
    offset: Optional[int] = Query(0, description="Skip first N events"),
):
    """
    Return list of ControlStatusEvent for a specific control.

    Auth: x_user_id header.
    """
    events = _get_control_history(framework, control_id)
    if not events:
        raise HTTPException(
            status_code=404,
            detail=f"No history found for {framework}/{control_id}",
        )
    total = len(events)
    events = events[offset or 0 :]
    if limit and limit > 0:
        events = events[:limit]
    return {
        "control_id": control_id,
        "framework": framework,
        "total_events": total,
        "events": [e.to_dict() for e in events],
    }


class SyncRequest(BaseModel):
    rule_mappings_path: Optional[str] = None


@app.post("/api/coverage/sync")
def sync_coverage(
    body: Optional[SyncRequest] = None,
    x_user_id: str = Header(default="default"),
):
    """
    Trigger sync with rule_framework_mappings.json (WQ-239 integration).

    Creates or updates PolicyControl records for all controls present in
    rule_framework_mappings.json. Controls with a mapping become COVERED;
    controls with no mapping become UNCOVERED.

    Auth: x_user_id header.
    """
    mappings_path = (
        body.rule_mappings_path
        if body and body.rule_mappings_path
        else str(
            (
                Path(__file__).resolve().parents[3]
                / "context"
                / "governance"
                / "rule_framework_mappings.json"
            )
        )
    )
    try:
        updated = _sync_coverage(mappings_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    new_statuses = [c.status for c in updated if c.history]
    return {
        "controls_updated": len(updated),
        "new_statuses": new_statuses,
    }


@app.get("/api/coverage/snapshots/{framework}")
def list_snapshots(
    framework: str,
    x_user_id: str = Header(default="default"),
    limit: int = Query(10, description="Max snapshots to return"),
    offset: int = Query(0, description="Skip first N snapshots"),
):
    """
    List all snapshots for a framework (newest first).

    Auth: x_user_id header.
    """
    from src.protocols.runtime.audit.control_coverage import _SNAPSHOTS_DIR

    safe_fw = framework.replace("/", "_")
    pattern = f"{safe_fw}_*.json"
    files = sorted(
        _SNAPSHOTS_DIR.glob(pattern),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    total = len(files)
    files = files[offset : offset + limit]

    snapshots = []
    for f in files:
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
            snapshots.append(
                {
                    "snapshot_id": raw.get("snapshot_id"),
                    "generated_at": raw.get("generated_at"),
                    "framework": raw.get("framework"),
                    "total_controls": raw.get("total_controls"),
                    "covered_controls": raw.get("covered_controls"),
                    "coverage_pct": raw.get("coverage_pct"),
                }
            )
        except Exception:
            continue

    return {
        "framework": framework,
        "total_snapshots": total,
        "snapshots": snapshots,
    }


@app.get("/api/coverage/export/{framework}")
def export_coverage(
    framework: str,
    x_user_id: str = Header(default="default"),
):
    """
    Return full coverage report as JSON for a framework.

    Generates a snapshot and returns it as the full export.

    Auth: x_user_id header.
    """
    snapshot = _generate_snapshot(framework)
    return snapshot.to_dict()


@app.get("/api/coverage/dashboard")
def get_coverage_dashboard(x_user_id: str = Header(default="default")):
    """
    Return a summary of all frameworks with coverage percentages,
    failed count, and under-review count.

    Aggregates all status files in runtime_state/control_coverage/status/
    and returns per-framework totals.

    Auth: x_user_id header.
    """
    from src.protocols.runtime.audit.control_coverage import (
        _STATUS_DIR,
        _STATUS_COVERED,
        _STATUS_FAIL,
        _STATUS_UNDER_REVIEW,
        _STATUS_UNCOVERED,
    )

    framework_stats: dict[str, dict[str, int]] = {}

    status_dir = Path(_STATUS_DIR)
    if status_dir.exists():
        for status_file in status_dir.glob("*.json"):
            name = status_file.stem
            parts = name.split("_", 1)
            if len(parts) != 2:
                continue
            fw = parts[0]
            try:
                import json

                data = json.loads(status_file.read_text(encoding="utf-8"))
            except Exception:
                continue

            if fw not in framework_stats:
                framework_stats[fw] = {
                    "total_controls": 0,
                    "covered_controls": 0,
                    "failed_controls": 0,
                    "under_review_controls": 0,
                    "uncovered_controls": 0,
                }

            framework_stats[fw]["total_controls"] += 1
            status = data.get("status", "")
            if status == _STATUS_COVERED:
                framework_stats[fw]["covered_controls"] += 1
            elif status == _STATUS_FAIL:
                framework_stats[fw]["failed_controls"] += 1
            elif status == _STATUS_UNDER_REVIEW:
                framework_stats[fw]["under_review_controls"] += 1
            elif status == _STATUS_UNCOVERED:
                framework_stats[fw]["uncovered_controls"] += 1

    frameworks = []
    for fw, stats in framework_stats.items():
        total = stats["total_controls"]
        covered = stats["covered_controls"]
        coverage_pct = round(covered / total * 100, 4) if total > 0 else 0.0
        frameworks.append(
            {
                "framework": fw,
                "total_controls": total,
                "covered_controls": covered,
                "failed_controls": stats["failed_controls"],
                "under_review_controls": stats["under_review_controls"],
                "uncovered_controls": stats["uncovered_controls"],
                "coverage_pct": coverage_pct,
            }
        )

    return {"frameworks": frameworks}


# ---------------------------------------------------------------------------
# /api/overrides/* — WQ-243 / WQ-244
# ---------------------------------------------------------------------------


@app.get("/api/overrides/pending")
def list_pending_overrides(
    limit: int = Query(100, ge=1, le=1000, description="Max overrides to return"),
    offset: int = Query(0, ge=0, description="Skip first N overrides"),
    x_user_id: str = Header(default="default"),
):
    """
    List all PENDING override requests for WQ-244 (Workflow Override UI).

    Auth: x_user_id header (internal service-to-service only).
    Returns: { "overrides": [OverrideRequest, ...], "total": int, "limit": int, "offset": int }
    """
    overrides = _override_store.list_all()
    pending = [
        {
            "override_id": o.override_id,
            "requesting_actor_id": o.requesting_actor_id,
            "reason": o.reason,
            "target_trace_id": o.target_trace_id,
            "target_workflow_id": o.target_workflow_id,
            "target_state_id": o.target_state_id,
            "original_decision_id": o.original_decision_id,
            "expires_at": o.expires_at,
            "status": o.status.value,
            "requested_at": o.requested_at,
            "governance_decision_id": o.governance_decision_id,
        }
        for o in overrides
        if o.status.value == "pending"
    ]
    total = len(pending)
    page = pending[offset : offset + limit]
    return {"overrides": page, "total": total, "limit": limit, "offset": offset}


@app.get("/api/overrides/{workflow_id}")
def get_overrides_for_workflow(
    workflow_id: str,
    x_user_id: str = Header(default="default"),
):
    """
    Fetch override status for a specific workflow (WQ-245).

    Auth: x_user_id header (internal service-to-service only).

    Returns all override requests (any status) for the given workflow_id,
    enabling the UI to display lifecycle visibility (pending/approved/rejected/applied/expired).

    Response: { "overrides": [OverrideItem, ...] }
    """
    overrides = _override_store.list_by_workflow(workflow_id)
    return {
        "overrides": [
            {
                "override_id": o.override_id,
                "requesting_actor_id": o.requesting_actor_id,
                "reason": o.reason,
                "target_trace_id": o.target_trace_id,
                "target_workflow_id": o.target_workflow_id,
                "target_state_id": o.target_state_id,
                "original_decision_id": o.original_decision_id,
                "status": o.status.value,
                "requested_at": o.requested_at,
                "expires_at": o.expires_at,
                "governance_decision_id": o.governance_decision_id,
                "approver_context": (
                    o.approver_context.to_authority_legitimacy_packet_dict()
                    if o.approver_context
                    else None
                ),
                "continuity_rule": (
                    o.approver_context.continuity_rule if o.approver_context else None
                ),
                "revocation_status": (
                    o.approver_context.revocation_status if o.approver_context else None
                ),
                "supersession_status": (
                    o.approver_context.supersession_status
                    if o.approver_context
                    else None
                ),
            }
            for o in overrides
        ]
    }


@app.post("/api/overrides/{override_id}/approve")
def approve_override(
    override_id: str,
    body: ApproveRequest,
    x_user_id: str = Header(default="default"),
):
    """
    Approve a PENDING override request.

    Auth: x_user_id header (internal service-to-service only).

    Request body:
        approver_context: ApproverAuthorityContextIn — pre-adjudicated approver authority
        turn_number: int — current turn number for governance decision co-creation
        trace_id: str — trace being overridden

    Response:
        { "success": bool, "governance_decision_id": str | null, "error": str | null }
    """
    # Import here to avoid circular reference at module level
    from src.protocols.runtime.governance.override_request import ApproverAuthorityContext
    from src.protocols.runtime.governance.legitimacy_evaluator import (
        legitimacy_evaluate,
        LegitimacyOutcome,
    )

    # Reconstruct ApproverAuthorityContext from request body
    approver_ctx = ApproverAuthorityContext(
        actor_id=body.approver_context.actor_id,
        state_id=body.approver_context.state_id,
        authority_basis=body.approver_context.authority_basis,
        provenance_chain=tuple(body.approver_context.provenance_chain),
        context_scope=body.approver_context.context_scope,
        issued_at=body.approver_context.issued_at,
        expires_at=body.approver_context.expires_at,
        continuity_rule=body.approver_context.continuity_rule,
        revocation_status=body.approver_context.revocation_status,
        supersession_status=body.approver_context.supersession_status,
    )

    # Pre-adjudication: evaluate approver authority before approval
    legitimacy_result = _override_service.evaluate_approver_authority(
        approver_context=approver_ctx,
        operation_scope="override_approval",
    )

    if legitimacy_result.outcome != LegitimacyOutcome.LEGITIMATE:
        return {
            "success": False,
            "governance_decision_id": None,
            "error": (
                f"Approver authority pre-adjudication failed: {legitimacy_result.outcome.value}. "
                f"Reason: {legitimacy_result.outcome_reason}"
            ),
        }

    # Approve the override
    success, err, gdec_id = _override_service.approve(
        override_id=override_id,
        approver_context=approver_ctx,
        legitimacy_result=legitimacy_result,
        turn_number=body.turn_number,
        trace_id=body.trace_id,
    )

    # Mirror the approval as a trace event so the Trace page shows the full
    # chain: rule blocked → override requested → override approved. The
    # causal_trace_log is a separate store from the immutable_event_log and
    # is what /api/trace reads from.
    if success:
        try:
            from src.protocols.runtime.state.causal_trace_log import (
                append_trace_events,
                get_trace_events,
            )

            existing = get_trace_events(trace_id=body.trace_id) or []
            next_seq = max((e.sequence for e in existing), default=0) + 1
            append_trace_events(
                [
                    {
                        "trace_id": body.trace_id,
                        "turn_number": body.turn_number,
                        "sequence": next_seq,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "event_type": "OVERRIDE_APPROVED",
                        "actor": "agencyos.override_service",
                        "input_state": {
                            "override_id": override_id,
                            "approver_id": approver_ctx.actor_id,
                            "authority_basis": approver_ctx.authority_basis,
                        },
                        "output_state": {
                            "governance_decision_id": gdec_id,
                            "decision": "APPROVED",
                            "overrides_rule_block": True,
                        },
                        "verdict": "pass",
                        "cause": None,
                        "rule_version_id": None,
                    }
                ]
            )
        except Exception:
            pass  # best-effort audit annotation

    # Emit a signed CanonicalDecisionArtifact + AccountabilityBinding so the
    # audit bundle carries real evidence of who approved what, not just the
    # access log.  Overrides are high_impact by construction.
    if success:
        try:
            from src.protocols.runtime.decision_artifact.generator import generate_artifact
            from src.protocols.runtime.decision_artifact.accountability import (
                AccountabilityBinding,
                AccountabilityLevel,
            )

            # Resolve policy references from the currently-active bindings on
            # the rule that was originally blocked for this trace.
            _rule_id = _resolve_rule_id_from_trace(body.trace_id)
            _policy_refs = _resolve_policy_references_for_rule(_rule_id)
            artifact = generate_artifact(
                version_store=_RuleVersionStore(),
                raw_inputs={
                    "override_id": override_id,
                    "target_trace_id": body.trace_id,
                    "approver_id": approver_ctx.actor_id,
                },
                trace_id=body.trace_id,
                decision_outcome="pass",
                # org_id in execution_metadata is required for the audit
                # bundle's list_artifacts() filter to surface this artifact.
                environment_metadata={"org_id": "system"},
                extra_metadata={
                    "source": "override_approval",
                    "governance_decision_id": gdec_id,
                    "rule_id": _rule_id,
                    "policy_references": _policy_refs,
                },
            )
            _DECISION_ARTIFACT_STORE.put(artifact)
            now = datetime.now(timezone.utc).isoformat()
            approver_name = _resolve_user_name(approver_ctx.actor_id)
            binding = AccountabilityBinding(
                decision_id=artifact.decision_id,
                decision_owner=approver_ctx.actor_id,
                decision_owner_name=approver_name,
                approver_id=approver_ctx.actor_id,
                approver_name=approver_name,
                accountability_level=AccountabilityLevel.high_impact,
                binding_notes=f"Override approval: {override_id}",
                created_at=now,
                updated_at=now,
            )
            _DECISION_ARTIFACT_STORE.put_accountability(binding)
        except Exception as _exc:
            logging.warning("decision-artifact emission skipped: %s", _exc)

    if success:
        _EVENT_BUS.publish(
            "override_resolved",
            {
                "org_id": "system",
                "override_id": override_id,
                "status": "approved",
            },
        )

    return {
        "success": success,
        "governance_decision_id": gdec_id,
        "error": err if not success else None,
    }


@app.post("/api/overrides/{override_id}/reject")
def reject_override(
    override_id: str,
    body: RejectRequest,
    x_user_id: str = Header(default="default"),
):
    """
    Reject a PENDING override request.

    Auth: x_user_id header (internal service-to-service only).

    Request body:
        turn_number: int — current turn number for governance decision co-creation
        trace_id: str — trace being rejected

    Response:
        { "success": bool, "error": str | null }
    """
    success, err, _ = _override_service.reject(
        override_id=override_id,
        turn_number=body.turn_number,
        trace_id=body.trace_id,
    )

    # Mirror the rejection as a trace event (see approve_override for rationale).
    if success:
        try:
            from src.protocols.runtime.state.causal_trace_log import (
                append_trace_events,
                get_trace_events,
            )

            existing = get_trace_events(trace_id=body.trace_id) or []
            next_seq = max((e.sequence for e in existing), default=0) + 1
            append_trace_events(
                [
                    {
                        "trace_id": body.trace_id,
                        "turn_number": body.turn_number,
                        "sequence": next_seq,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "event_type": "OVERRIDE_REJECTED",
                        "actor": "agencyos.override_service",
                        "input_state": {"override_id": override_id},
                        "output_state": {
                            "decision": "REJECTED",
                            "block_stands": True,
                        },
                        "verdict": "pass",
                        "cause": None,
                        "rule_version_id": None,
                    }
                ]
            )
        except Exception:
            pass

    # Emit signed decision artifact + high_impact accountability binding so
    # the rejection is preserved in the audit bundle alongside approvals.
    if success:
        try:
            from src.protocols.runtime.decision_artifact.generator import generate_artifact
            from src.protocols.runtime.decision_artifact.accountability import (
                AccountabilityBinding,
                AccountabilityLevel,
            )

            # Rejection has no approver_context in the request body; use the
            # session user id when available, otherwise fall back to a
            # system-level rejecter placeholder.  Reject preserves the block.
            rejecter = x_user_id or "system"
            _rule_id = _resolve_rule_id_from_trace(body.trace_id)
            _policy_refs = _resolve_policy_references_for_rule(_rule_id)
            artifact = generate_artifact(
                version_store=_RuleVersionStore(),
                raw_inputs={
                    "override_id": override_id,
                    "target_trace_id": body.trace_id,
                    "rejecter_id": rejecter,
                },
                trace_id=body.trace_id,
                decision_outcome="block",
                environment_metadata={"org_id": "system"},
                extra_metadata={
                    "source": "override_rejection",
                    "rule_id": _rule_id,
                    "policy_references": _policy_refs,
                },
            )
            _DECISION_ARTIFACT_STORE.put(artifact)
            now = datetime.now(timezone.utc).isoformat()
            rejecter_name = _resolve_user_name(rejecter)
            binding = AccountabilityBinding(
                decision_id=artifact.decision_id,
                decision_owner=rejecter,
                decision_owner_name=rejecter_name,
                approver_id=rejecter,
                approver_name=rejecter_name,
                accountability_level=AccountabilityLevel.high_impact,
                binding_notes=f"Override rejection: {override_id}",
                created_at=now,
                updated_at=now,
            )
            _DECISION_ARTIFACT_STORE.put_accountability(binding)
        except Exception:
            pass

    if success:
        _EVENT_BUS.publish(
            "override_resolved",
            {
                "org_id": "system",
                "override_id": override_id,
                "status": "rejected",
            },
        )

    return {
        "success": success,
        "error": err if not success else None,
    }


# ---------------------------------------------------------------------------
# /api/governance/activity — WQ-246 Governance Activity Feed
# ---------------------------------------------------------------------------


@app.get("/api/governance/activity")
def get_governance_activity(
    start_date: str | None = Query(
        None,
        description="ISO8601 UTC inclusive lower bound on event timestamp",
    ),
    end_date: str | None = Query(
        None,
        description="ISO8601 UTC inclusive upper bound on event timestamp",
    ),
    workflow_id: str | None = Query(
        None,
        description="Filter to events whose payload contains this workflow_id",
    ),
    user_id: str | None = Query(
        None,
        description="Filter to overrides requested by this actor_id",
    ),
    limit: int = Query(
        100, ge=1, le=1000, description="Max activity entries to return"
    ),
    offset: int = Query(0, ge=0, description="Skip first N entries"),
    x_user_id: str = Header(default="default"),
):
    """
    Aggregated governance activity feed combining override lifecycle events
    and blocked trace events, with optional date and attribute filters
    (WQ-246).

    Returns all override records (any status) and all blocked trace events
    from the causal trace log that carry a governance_decision with
    governance_action=block.

    Auth: x_user_id header (internal service-to-service only).
    """
    # ── Overrides ────────────────────────────────────────────────────────────
    all_overrides = _override_store.list_all()

    override_entries = []
    for o in all_overrides:
        # Apply user_id filter (requesting_actor_id)
        if user_id is not None and o.requesting_actor_id != user_id:
            continue
        # Apply workflow_id filter
        if workflow_id is not None and o.target_workflow_id != workflow_id:
            continue
        # Apply date filters to requested_at
        if start_date is not None and o.requested_at < start_date:
            continue
        if end_date is not None and o.requested_at > end_date:
            continue

        entry = {
            "type": "override",
            "override_id": o.override_id,
            "status": o.status.value,
            "requesting_actor_id": o.requesting_actor_id,
            "reason": o.reason,
            "target_trace_id": o.target_trace_id,
            "target_workflow_id": o.target_workflow_id,
            "target_state_id": o.target_state_id,
            "original_decision_id": o.original_decision_id,
            "governance_decision_id": o.governance_decision_id,
            "requested_at": o.requested_at,
            "expires_at": o.expires_at,
            "applied_at": getattr(o, "applied_at", None),
            "supersedes_decision_id": getattr(o, "supersedes_decision_id", None),
        }
        override_entries.append(entry)

    # ── Blocked traces — events with verdict=block ─────────────────────────
    blocked_events: list[dict] = []
    try:
        # Get all causal trace records that ended in a block
        # We retrieve all traces and filter for rule_decision events with
        # verdict=block whose output_state.decision=BLOCK
        from src.protocols.runtime.state.causal_trace_log import get_trace_events as _get_ct_events

        # Collect all trace records; the causal_trace_log keeps them in memory
        from src.protocols.runtime.state import causal_trace_log as _ctl_module

        # Pull every trace_id registered in the module-level registry
        all_trace_ids = list(_ctl_module._trace_by_id.keys())

        for trace_id in all_trace_ids:
            events = _get_ct_events(trace_id=trace_id)
            if not events:
                continue

            # Check if this trace has a rule_decision with verdict=block
            for ev in events:
                if ev.event_type == "RULE_DECISION" and ev.verdict == "block":
                    output_decision = ev.output_state.get("decision", "")
                    if output_decision != "BLOCK":
                        continue

                    # Apply filters
                    ts = ev.timestamp
                    if start_date is not None and ts < start_date:
                        continue
                    if end_date is not None and ts > end_date:
                        continue
                    if (
                        workflow_id is not None
                        and ev.output_state.get("workflow_id") != workflow_id
                    ):
                        continue

                    blocked_events.append(
                        {
                            "type": "blocked_trace",
                            "trace_id": ev.trace_id,
                            "turn_number": ev.turn_number,
                            "sequence": ev.sequence,
                            "timestamp": ev.timestamp,
                            "actor": ev.actor,
                            "event_type": ev.event_type,
                            "verdict": ev.verdict,
                            "cause": ev.cause,
                            "input_state": ev.input_state,
                            "output_state": ev.output_state,
                            "governance_decision_id": ev.output_state.get(
                                "governance_decision_id"
                            ),
                        }
                    )
                    break  # one block event per trace is enough
    except Exception:
        # Causal trace retrieval is best-effort; never fail the activity endpoint
        pass

    # ── Combine and sort by timestamp descending ──────────────────────────────
    all_entries: list[dict] = override_entries + blocked_events
    all_entries.sort(
        key=lambda e: e.get("requested_at") or e.get("timestamp") or "", reverse=True
    )

    total = len(all_entries)
    page = all_entries[offset : offset + limit]
    return {"activities": page, "total": total, "limit": limit, "offset": offset}


# ---------------------------------------------------------------------------
# /api/demo/simulate-blocked-action — seed realistic blocked-trace + override
# ---------------------------------------------------------------------------

_DEMO_SCENARIOS = {
    "missing_provenance": {
        "rule_id": "GOV-R001",
        "cause": "No Provenance",
        "reason": "Model approved credit decision without naming the authoritative source for applicant income data.",
        "rule_label": "Provenance chain required",
        "input_field": "applicant_income",
    },
    "assumed_authority": {
        "rule_id": "GOV-R002",
        "cause": "Assumed Authority",
        "reason": "Scoring model acted as the final approver without a named decision-authority role bound to the workflow step.",
        "rule_label": "Authority must be explicit",
        "input_field": "decision_authority",
    },
    "stale_inputs": {
        "rule_id": "GOV-R003",
        "cause": "Stale Inputs",
        "reason": "Risk model evaluated using credit report data timestamped 93 days ago; policy requires recency within 30 days.",
        "rule_label": "Input recency window exceeded",
        "input_field": "credit_report_date",
    },
}


class _SimulateBlockedActionBody(BaseModel):
    scenario: str  # one of _DEMO_SCENARIOS keys
    workflow_id: str = "customer-credit-decision"
    actor_id: str = "demo_actor"


def _read_demo_org_config(default: str = "observer") -> tuple[str, str]:
    """Return (enforcement_mode, org_id) for first org in orgs.json.

    Demo endpoint simulates against a single org. Returns default values
    if no orgs are configured.
    """
    try:
        p = REPO_ROOT / "runtime_state" / "monitor" / "orgs.json"
        if not p.exists():
            return default, "system"
        data = json.loads(p.read_text(encoding="utf-8"))
        for oid, entry in data.items():
            mode = entry.get("enforcement_mode")
            if mode in ("observer", "enforce"):
                return mode, oid
        return default, "system"
    except Exception:
        return default, "system"


@app.post("/api/demo/simulate-blocked-action")
def simulate_blocked_action(body: _SimulateBlockedActionBody):
    """
    Produce a realistic blocked-trace event + paired pending override request.
    Used to seed the Risk and Approvals feeds for live demos. The trace and
    override are real records persisted to runtime_state/ — they survive
    restarts and behave exactly like production-produced entries.

    Respects the org's enforcement_mode: in observer mode the event is
    tagged with would_block=true but blocked=false; in enforce mode the
    block is authoritative. Same downstream evaluation path.
    """
    from src.protocols.runtime.state.causal_trace_log import append_trace_events

    scenario = _DEMO_SCENARIOS.get(body.scenario)
    if scenario is None:
        raise HTTPException(
            status_code=400,
            detail=f"unknown scenario '{body.scenario}'. Valid: {sorted(_DEMO_SCENARIOS)}",
        )

    enforcement_mode, demo_org_id = _read_demo_org_config()
    # The rule either fires or it doesn't — verdict is stable across modes so
    # the Risk feed filter keeps picking up all rule events. Whether the fire
    # was enforced (block) or only logged (observer) is carried alongside on
    # output_state.enforcement_mode, and the UI renders the distinction.

    # Build a unique trace_id and decision_id for this simulated decision.
    turn_number = int(time.time())  # monotonic-enough for demo
    trace_id = f"trace_{turn_number}_1"
    decision_id = f"gdec_{uuid.uuid4().hex[:16]}"
    now_iso = datetime.now(timezone.utc).isoformat()

    # Append a RULE_DECISION event with verdict=block — matches what
    # /api/governance/activity recognises as a blocked_trace entry.
    append_trace_events(
        [
            {
                "trace_id": trace_id,
                "turn_number": turn_number,
                "sequence": 1,
                "timestamp": now_iso,
                "event_type": "RULE_DECISION",
                "actor": "agencyos.rule_engine",
                "input_state": {
                    "workflow_id": body.workflow_id,
                    "actor_id": body.actor_id,
                    "field_in_question": scenario["input_field"],
                    "scenario": body.scenario,
                },
                "output_state": {
                    "workflow_id": body.workflow_id,
                    "decision": "BLOCK",
                    "rule_id": scenario["rule_id"],
                    "rule_label": scenario["rule_label"],
                    "governance_decision_id": decision_id,
                    "enforcement_mode": enforcement_mode,
                },
                "verdict": "block",
                "cause": scenario["cause"],
                "rule_version_id": None,
            }
        ]
    )

    # Seed a matching entry in the immutable event log so co_create_governance_decision
    # can resolve the active turn when approving a paired override.
    try:
        _EVENT_LOG.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=1,
            event_type="rule_block",
            payload={
                "workflow_id": body.workflow_id,
                "rule_id": scenario["rule_id"],
                "rule_label": scenario["rule_label"],
                "cause": scenario["cause"],
                "scenario": body.scenario,
            },
            region="EU",
            jurisdiction="EU",
            ai_system_id="agencyos",
        )
    except Exception:
        # Best-effort — demo seeding must not hard-fail if the immutable log
        # rejects the insert (e.g. hash chain state in a test environment).
        pass

    # Create a paired pending override request against that trace.
    expires_at = datetime.fromtimestamp(
        time.time() + 60 * 60, tz=timezone.utc
    ).isoformat()
    state_id = f"state_{body.workflow_id}"
    override = _OverrideStore.__mro__[0]  # satisfy linter reference
    del override
    from src.protocols.runtime.governance.override_request import OverrideRequest

    req = OverrideRequest(
        requesting_actor_id=body.actor_id,
        reason=scenario["reason"],
        target_trace_id=trace_id,
        target_workflow_id=body.workflow_id,
        target_state_id=state_id,
        expires_at=expires_at,
        original_decision_id=decision_id,
    )
    errors = _override_store.create(req)
    if errors:
        raise HTTPException(
            status_code=500, detail={"override_validation_errors": errors}
        )

    _EVENT_BUS.publish(
        "blocked_action",
        {
            "org_id": demo_org_id,
            "trace_id": trace_id,
            "decision_id": decision_id,
            "workflow_id": body.workflow_id,
            "scenario": body.scenario,
            "cause": scenario["cause"],
            "rule_label": scenario["rule_label"],
        },
    )
    _EVENT_BUS.publish(
        "override_created",
        {
            "org_id": demo_org_id,
            "override_id": req.override_id,
            "trace_id": trace_id,
            "decision_id": decision_id,
            "workflow_id": body.workflow_id,
            "reason": scenario["reason"],
            "requesting_actor_id": body.actor_id,
        },
    )

    return {
        "trace_id": trace_id,
        "override_id": req.override_id,
        "decision_id": decision_id,
        "scenario": body.scenario,
        "workflow_id": body.workflow_id,
    }


# ── SDK ingress: /api/evaluate ──────────────────────────────────────────────
# Called by the @agencyos/sdk JS/TS client (and future Python SDK). Treats the
# caller's X-API-Key as the org identifier, evaluates every platform-shipped
# gap rule against the submitted step, and persists a RULE_DECISION trace
# event so the resulting decision shows up on the Risk feed exactly like
# internally-produced ones. Observer vs enforce comes from the org record;
# verdict is "allow" (no rule fires), "observe" (fires but org is observer),
# or "block" (fires and org is in enforce mode).
class _EvaluateStepBody(BaseModel):
    input_source: Optional[str] = None
    authority_binding: Optional[Any] = None
    transformation: Optional[Any] = None
    verification_method: Optional[str] = None
    owner_id: Optional[str] = None
    attestation_status: Optional[str] = None
    algorithm_phase: Optional[str] = None
    actor_role: Optional[str] = None
    pqc_status: Optional[str] = None


class _EvaluateBody(BaseModel):
    workflow_id: str
    actor_id: str = "sdk_actor"
    action: Optional[str] = None
    step: _EvaluateStepBody


@app.post("/api/evaluate")
def evaluate_action(
    body: _EvaluateBody,
    principal: _Principal = Depends(require_scope("evaluate")),
):
    from src.protocols.runtime.rule_engine.registry import GAP_TAXONOMY_RULES
    from src.protocols.runtime.rule_engine.evaluation import evaluate_rule
    from src.protocols.runtime.state.causal_trace_log import append_trace_events

    # WQ-UNI-2990 — principal.org is guaranteed non-None for non-legacy keys
    # and the legacy env token cannot reach `evaluate` scope (gated by
    # require_scope). A None `org` here is a structural invariant violation.
    org = principal.org
    if org is None:
        raise HTTPException(status_code=401, detail="missing_org_principal")

    # Rule evaluator pulls fields via getattr; wrap the payload in a shim.
    class _StepShim:
        pass

    shim = _StepShim()
    for k, v in body.step.model_dump().items():
        setattr(shim, k, v)

    violations: list[dict] = []
    for rule_id, rule in GAP_TAXONOMY_RULES.items():
        if not evaluate_rule(rule, shim):
            violations.append(
                {
                    "rule_id": rule.rule_id,
                    "rule_version": rule.rule_version,
                    "rule_name": rule.rule_name,
                    "definition": rule.definition,
                    "severity": (rule.condition.metadata or {}).get(
                        "severity", "unknown"
                    ),
                }
            )

    enforcement_mode = getattr(org, "enforcement_mode", "observer") or "observer"
    if not violations:
        verdict = "allow"
    elif enforcement_mode == "enforce":
        verdict = "block"
    else:
        verdict = "observe"

    turn_number = int(time.time())
    trace_id = f"trace_{turn_number}_sdk_{uuid.uuid4().hex[:6]}"
    now_iso = datetime.now(timezone.utc).isoformat()

    try:
        append_trace_events(
            [
                {
                    "trace_id": trace_id,
                    "turn_number": turn_number,
                    "sequence": 1,
                    "timestamp": now_iso,
                    "event_type": "RULE_DECISION",
                    "actor": "agencyos.sdk_evaluate",
                    "input_state": {
                        "workflow_id": body.workflow_id,
                        "actor_id": body.actor_id,
                        "action": body.action,
                        "step": body.step.model_dump(),
                        "org_id": org.org_id,
                    },
                    "output_state": {
                        "workflow_id": body.workflow_id,
                        "decision": (
                            "BLOCK"
                            if verdict == "block"
                            else ("OBSERVE" if verdict == "observe" else "ALLOW")
                        ),
                        "rule_ids": [v["rule_id"] for v in violations],
                        "enforcement_mode": enforcement_mode,
                    },
                    "verdict": verdict,
                    "cause": violations[0]["definition"] if violations else None,
                    "rule_version_id": None,
                }
            ]
        )
    except Exception:
        # Persistence must never fail the evaluation response itself — the
        # caller's verdict is authoritative, the trace is the audit shadow.
        pass

    if verdict == "block" and violations:
        _EVENT_BUS.publish(
            "blocked_action",
            {
                "org_id": org.org_id,
                "trace_id": trace_id,
                "workflow_id": body.workflow_id,
                "rule_id": violations[0]["rule_id"],
                "rule_label": violations[0]["rule_name"],
                "cause": violations[0]["definition"],
                "verdict": verdict,
            },
        )

    return {
        "trace_id": trace_id,
        "verdict": verdict,
        "enforcement_mode": enforcement_mode,
        "org_id": org.org_id,
        "violations": violations,
    }


@app.post("/api/demo/reset")
def demo_reset():
    """
    Wipe all demo-produced simulation artifacts:
      - Every override in runtime_state/override_store.json
      - Every entry in runtime_state/causal_trace.jsonl

    Leaves runtime_state/events.jsonl alone (the backfilled legacy entries
    should not be disturbed). Intended for repeated demo walkthroughs.
    """
    from src.protocols.runtime.state.causal_trace_log import _trace_by_id, _trace_ids_by_turn

    # 1. Override store — wipe via store API so in-memory and file stay in sync
    store_path = _OVERRIDE_STORE_PATH
    try:
        if store_path.exists():
            store_path.write_text("{}", encoding="utf-8")
        # Re-initialise the in-memory dict of the singleton
        _override_store._store.clear()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"override wipe failed: {exc}")

    # 2. Causal trace log — truncate file and clear module-level caches
    from src.protocols.runtime.state import causal_trace_log as _ctl

    try:
        p = _ctl._log_path()
        if p.exists():
            p.write_text("", encoding="utf-8")
        _trace_by_id.clear()
        _trace_ids_by_turn.clear()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"trace wipe failed: {exc}")

    _EVENT_BUS.publish("demo_reset", {"org_id": "system"})

    return {"reset": True, "cleared": ["override_store", "causal_trace_log"]}


# ---------------------------------------------------------------------------
# /api/governance/predictive-alerts — WQ-260
# ---------------------------------------------------------------------------


@app.get("/api/governance/predictive-alerts")
def get_predictive_alerts(
    window_days: int = Query(
        7, ge=1, le=90, description="Rolling window in calendar days"
    ),
    spike_factor: float = Query(
        2.0, ge=1.0, description="Multiplier over rolling average to qualify as a spike"
    ),
    proximity_pct: float = Query(
        80.0,
        ge=1.0,
        le=100.0,
        description="% of hard ceiling that triggers a near-threshold alert",
    ),
    hard_ceiling: float = Query(
        10.0,
        ge=1.0,
        description="Max tolerated average daily violations per event type",
    ),
    min_trend_slope: float = Query(
        0.5,
        ge=0.0,
        description="Min violations/day/day slope to trigger an upward-trend alert",
    ),
    x_user_id: str = Header(default="default"),
):
    """
    Return early-warning governance alerts derived from the event log (WQ-260).

    Three heuristics are applied per violation event type:
      - upward_trend    — sustained daily-count slope exceeds min_trend_slope
      - spike           — single-day count exceeds rolling_avg × spike_factor
      - near_threshold  — rolling average >= proximity_pct % of hard_ceiling

    Returns an empty alerts list when the event log does not exist or has no events.
    """
    from src.protocols.runtime.diagnostics.predictive_alerts import generate_predictive_alerts

    try:
        result = generate_predictive_alerts(
            event_log_path=str(_EVENT_LOG_PATH),
            window_days=window_days,
            spike_factor=spike_factor,
            proximity_pct=proximity_pct,
            hard_ceiling=hard_ceiling,
            min_trend_slope=min_trend_slope,
        )
    except FileNotFoundError:
        result = {
            "generated_at": datetime.now(tz=timezone.utc).isoformat(),
            "window_days": window_days,
            "alerts": [],
        }

    return result


# ---------------------------------------------------------------------------
# /api/events/export — WQ-238A
# ---------------------------------------------------------------------------

_MAX_EXPORT_PAGE_SIZE = 1000  # default page_size
_MAX_EXPORT_TOTAL = 100_000  # hard cap per request


def _verify_bearer_token(authorization: str | None) -> None:
    """
    WQ-UNI-2990 — DEPRECATED private shim. New routes MUST use
    `Depends(require_scope("<scope>"))` instead. This function is retained
    only so any call site missed by the WQ-UNI-2990 migration continues to
    enforce at least the admin-scope floor.

    Behaviour (Release N): accepts `Authorization: Bearer <token>` where
    `token` is either (a) the legacy INNERLIGHT_API_TOKEN env var value, or
    (b) a per-org scoped key whose scope set contains `admin`. Open-dev mode
    (empty env token AND no Bearer header) remains a no-op for back-compat
    with the Risk → Trace demo walkthrough.
    """
    from monitor.org import resolve_credential as _resolve_credential

    if not _INNERLIGHT_API_TOKEN and not authorization:
        return
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401, detail="Invalid Authorization header format"
        )
    token = authorization[len("Bearer ") :]
    if _INNERLIGHT_API_TOKEN and token == _INNERLIGHT_API_TOKEN:
        _emit_legacy_env_deprecation_once()
        return
    hit = _resolve_credential(token)
    if hit is None:
        raise HTTPException(status_code=401, detail="invalid_credential")
    _org, rec = hit
    if "admin" not in rec.scopes:
        raise HTTPException(
            status_code=403, detail={"error": "scope_denied", "required": "admin"}
        )


@app.get("/api/events/export")
def export_events(
    format: str = Query("json", pattern="^(json|csv)$"),
    start_date: str | None = Query(
        None, description="ISO8601 UTC inclusive lower bound"
    ),
    end_date: str | None = Query(None, description="ISO8601 UTC inclusive upper bound"),
    org: str | None = Query(None, description="Filter by org_id in event payload"),
    workflow: str | None = Query(
        None, description="Filter by workflow_id in event payload"
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(_MAX_EXPORT_PAGE_SIZE, ge=1, le=_MAX_EXPORT_PAGE_SIZE),
    principal: _Principal = Depends(require_scope("export")),
):
    """
    Export events from the ImmutableEventLog as JSON or CSV.

    Auth (WQ-UNI-2990): X-API-Key or Authorization: Bearer — scope=`export`.
    Returns 401 if absent/invalid, 403 if scope denied.

    Pagination: page/page_size. Hard cap of 100,000 records per request;
    requests beyond the cap must paginate.

    CSV columns: event_id, trace_id, turn_number, sequence, event_type,
    timestamp, payload (raw JSON string).

    JSON: top-level array [] with no envelope.
    """

    # Collect records via streaming iterator (memory-efficient)
    all_records: list = []
    for record in _EVENT_LOG.stream_events(
        org_id=org,
        workflow_id=workflow,
        start_date=start_date,
        end_date=end_date,
    ):
        all_records.append(record)
        if len(all_records) >= _MAX_EXPORT_TOTAL:
            break

    total = len(all_records)

    # Apply pagination slice
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    page_records = all_records[start_idx:end_idx]

    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "event_id",
                "trace_id",
                "turn_number",
                "sequence",
                "event_type",
                "timestamp",
                "payload",
            ]
        )
        for rec in page_records:
            writer.writerow(
                [
                    rec.event_id,
                    rec.trace_id,
                    rec.turn_number,
                    rec.sequence,
                    rec.event_type,
                    rec.timestamp,
                    json.dumps(rec.payload),
                ]
            )
        output.seek(0)

        return StreamingResponse(
            io.BytesIO(output.read().encode("utf-8")),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=events_p{page}.csv",
                "X-Total-Count": str(total),
                "X-Page": str(page),
                "X-Page-Size": str(len(page_records)),
            },
        )

    # JSON — top-level array, no envelope
    return [
        {
            "event_id": rec.event_id,
            "trace_id": rec.trace_id,
            "turn_number": rec.turn_number,
            "sequence": rec.sequence,
            "event_type": rec.event_type,
            "timestamp": rec.timestamp,
            "payload": rec.payload,
        }
        for rec in page_records
    ]


# ---------------------------------------------------------------------------
# /api/audit/export-bundle — signed tamper-evident audit bundle download
# ---------------------------------------------------------------------------


@app.post("/api/audit/export-bundle")
def export_audit_bundle_endpoint(
    org_id: str = Query("system", description="Org scope for the bundle"),
    start_date: str | None = Query(None, description="ISO8601 UTC lower bound"),
    end_date: str | None = Query(None, description="ISO8601 UTC upper bound"),
    principal: _Principal = Depends(require_scope("export")),
):
    """
    Produce a signed tamper-evident audit bundle as a downloadable ZIP.

    The bundle is a directory of JSON artifacts (decision artifacts,
    access log entries, snapshots, governance changes, external events)
    plus a manifest carrying a SHA-256 content hash over the directory.
    The ZIP is assembled in a temp directory and streamed to the caller;
    no server-side retention.

    Auditor verification: unzip, run runtime/audit/snapshot_verifier.py
    over the manifest.json to confirm tamper-evidence.
    """
    import io as _io
    import tempfile as _tempfile
    import zipfile as _zipfile
    import shutil as _shutil
    from src.protocols.runtime.audit.auditor import AuditorAccessLayer, AuditorQueryFilter
    from src.protocols.runtime.audit.bundle_export import export_audit_bundle

    access_layer = AuditorAccessLayer(
        artifact_store=_DECISION_ARTIFACT_STORE,
        access_log=_ACCESS_LOG,
        snapshot_store=_SNAPSHOT_STORE,
        change_store=_GOVERNANCE_CHANGE_STORE,
        evidence_store=_NORMALIZED_EVIDENCE_STORE,
    )
    query = AuditorQueryFilter(
        org_id=org_id,
        start_date=start_date,
        end_date=end_date,
    )

    tmp_root = Path(_tempfile.mkdtemp(prefix="agencyos_bundle_"))
    try:
        bundle_dir, _manifest = export_audit_bundle(
            access_layer=access_layer,
            query=query,
            output_dir=tmp_root,
            demo_mode=_DEMO_MODE,  # WQ-UNI-3558 REQ-3558-010
        )

        # Ensure auditor sees the full bundle structure even when a store
        # is empty — drop a placeholder file in every empty subdirectory
        # that explains the category was checked and contained no records.
        for sub in bundle_dir.iterdir():
            if sub.is_dir() and not any(sub.iterdir()):
                (sub / "_no_records.txt").write_text(
                    f"No records in the '{sub.name}' store for the requested query.\n"
                    f"This is not a missing export — the store was checked and was empty.\n",
                    encoding="utf-8",
                )

        # Zip the bundle dir into an in-memory buffer
        buf = _io.BytesIO()
        with _zipfile.ZipFile(buf, "w", _zipfile.ZIP_DEFLATED) as zf:
            for fp in bundle_dir.rglob("*"):
                if fp.is_file():
                    zf.write(fp, arcname=fp.relative_to(bundle_dir))
        buf.seek(0)

        now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        filename = f"agencyos_audit_bundle_{org_id}_{now}.zip"

        return StreamingResponse(
            buf,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
            },
        )
    finally:
        # Best-effort cleanup; ignore errors so the response still streams
        try:
            _shutil.rmtree(tmp_root, ignore_errors=True)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# /api/access-log — WQ-253 Access & API Audit Log Retrieval
# ---------------------------------------------------------------------------


@app.get("/api/access-log")
def get_access_log(
    actor_id: str | None = Query(None, description="Filter by actor_id"),
    endpoint: str | None = Query(None, description="Filter by exact endpoint path"),
    outcome: str | None = Query(
        None, description="Filter by outcome: success|error|unauthorized|not_found"
    ),
    start_date: str | None = Query(
        None, description="ISO8601 UTC inclusive lower bound on timestamp"
    ),
    end_date: str | None = Query(
        None, description="ISO8601 UTC inclusive upper bound on timestamp"
    ),
    limit: int = Query(500, ge=1, le=10000, description="Max entries to return"),
    offset: int = Query(0, ge=0, description="Skip first N entries"),
    x_user_id: str = Header(default="default"),
    principal: _Principal = Depends(require_scope("export")),
):
    """
    Retrieve access audit log entries for compliance review (WQ-253).

    Auth (WQ-UNI-2990): X-API-Key or Authorization: Bearer — scope=`export`.

    All query filters are optional and combinable.

    Returns:
        { "entries": [...], "total": int }
    """

    entries = _ACCESS_LOG.get_entries(
        actor_id=actor_id,
        endpoint=endpoint,
        start_date=start_date,
        end_date=end_date,
        outcome=outcome,
        limit=limit,
        offset=offset,
    )

    return {
        "entries": [
            {
                "log_id": e.log_id,
                "actor_id": e.actor_id,
                "timestamp": e.timestamp,
                "method": e.method,
                "endpoint": e.endpoint,
                "status_code": e.status_code,
                "outcome": e.outcome,
                "duration_ms": e.duration_ms,
            }
            for e in entries
        ],
        "total": len(entries),
    }


# ---------------------------------------------------------------------------
# /api/export/audit-bundle — WQ-256 One-Click Audit Export Bundle
# ---------------------------------------------------------------------------

_AUDIT_BUNDLE_MAX_EVENTS = 50_000  # hard cap on events.jsonl entries in bundle


@app.get("/api/export/audit-bundle")
def export_audit_bundle(
    event_log_path: str = Query(
        "runtime_state/wq236_event_log.jsonl",
        description="Path to the WQ-236 JSONL event log used for compliance report",
    ),
    window_start_iso: str | None = Query(
        None, description="ISO8601 inclusive lower bound for compliance report"
    ),
    window_end_iso: str | None = Query(
        None, description="ISO8601 inclusive upper bound for compliance report"
    ),
    principal: _Principal = Depends(require_scope("export")),
):
    """
    Export a complete governance audit bundle as a ZIP archive.

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).
    Returns 401 if absent or invalid.

    ZIP contents:
      - compliance_report.json   — full compliance report (WQ-240)
      - access_log.jsonl         — all access log entries (WQ-253)
      - events.jsonl             — immutable event log (up to 50,000 entries)
      - sla_metrics.json         — SLA timing metrics (WQ-254)
      - manifest.json            — bundle metadata and content index

    Filename: orin-audit-bundle-<YYYY-MM-DD>.zip

    WQ-256 — One-Click Audit Export Bundle.
    """
    generated_at = datetime.now(timezone.utc).isoformat()
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # ── 1. Compliance report ─────────────────────────────────────────────────
    compliance_report_data: dict = {}
    compliance_report_error: str | None = None
    try:
        report_input = ComplianceReportInput(
            window_start_iso=window_start_iso,
            window_end_iso=window_end_iso,
            event_log_path=event_log_path,
        )
        report = _generate_compliance_report(report_input)
        # ComplianceReport is a dataclass — serialise via asdict
        compliance_report_data = asdict(report)
    except (FileNotFoundError, ValueError) as exc:
        compliance_report_error = str(exc)
        compliance_report_data = {"error": compliance_report_error}

    # ── 2. SLA metrics (derived from the same report if available) ───────────
    sla_metrics_data: dict = {}
    if compliance_report_error is None:
        try:
            sla_metrics_data = compliance_report_data.get("sla_metrics") or {
                "per_event": [],
                "summary": {},
            }
        except Exception:
            sla_metrics_data = {"per_event": [], "summary": {}}
    else:
        sla_metrics_data = {"error": compliance_report_error}

    # ── 3. Access log entries ────────────────────────────────────────────────
    access_log_lines: list[str] = []
    for entry in _ACCESS_LOG.get_entries():
        access_log_lines.append(json.dumps(asdict(entry), ensure_ascii=False))

    # ── 4. Immutable event log (stream, capped) ──────────────────────────────
    events_lines: list[str] = []
    for record in _EVENT_LOG.stream_events():
        events_lines.append(
            json.dumps(
                {
                    "event_id": record.event_id,
                    "trace_id": record.trace_id,
                    "turn_number": record.turn_number,
                    "sequence": record.sequence,
                    "event_type": record.event_type,
                    "timestamp": record.timestamp,
                    "payload": record.payload,
                },
                ensure_ascii=False,
            )
        )
        if len(events_lines) >= _AUDIT_BUNDLE_MAX_EVENTS:
            break

    # ── 5. Manifest ──────────────────────────────────────────────────────────
    manifest = {
        "bundle_version": "1.0",
        "generated_at": generated_at,
        "generator": "orin/api/export/audit-bundle",
        "wq": "WQ-256",
        "contents": [
            {
                "filename": "compliance_report.json",
                "description": "Aggregated compliance report (WQ-240)",
                "record_count": None if compliance_report_error else 1,
                "error": compliance_report_error,
            },
            {
                "filename": "access_log.jsonl",
                "description": "Append-only API access audit log (WQ-253)",
                "record_count": len(access_log_lines),
                "error": None,
            },
            {
                "filename": "events.jsonl",
                "description": "Immutable governance event log",
                "record_count": len(events_lines),
                "capped_at": (
                    _AUDIT_BUNDLE_MAX_EVENTS
                    if len(events_lines) >= _AUDIT_BUNDLE_MAX_EVENTS
                    else None
                ),
                "error": None,
            },
            {
                "filename": "sla_metrics.json",
                "description": "Governance SLA & enforcement timing metrics (WQ-254)",
                "record_count": None,
                "error": compliance_report_error,
            },
        ],
    }

    # ── 6. Build ZIP in memory ───────────────────────────────────────────────
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "compliance_report.json",
            json.dumps(compliance_report_data, indent=2, default=str),
        )
        zf.writestr("access_log.jsonl", "\n".join(access_log_lines))
        zf.writestr("events.jsonl", "\n".join(events_lines))
        zf.writestr(
            "sla_metrics.json", json.dumps(sla_metrics_data, indent=2, default=str)
        )
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))

    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orin-audit-bundle-{date_str}.zip"',
        },
    )


# ---------------------------------------------------------------------------
# /api/replay — WQ-262 Decision Replay & Reproducibility
# ---------------------------------------------------------------------------

from src.protocols.runtime.replay import (
    ReplayEngine as _ReplayEngine,
    ReplayNotFound as _ReplayNotFound,
    ReplayBlocker as _ReplayBlocker,
)
from src.protocols.runtime.state.causal_trace_log import (
    get_trace_events as _get_causal_trace_events_fn,
)


class _CausalTraceLogAdapter:
    """Thin adapter so ReplayEngine can call get_trace_events(trace_id=...)."""

    def get_trace_events(self, trace_id: str) -> list:
        return _get_causal_trace_events_fn(trace_id=trace_id)


from src.protocols.runtime.rule_engine.version_store import RuleVersionStore as _RuleVersionStore

_REPLAY_ENGINE = _ReplayEngine(
    event_log=_CausalTraceLogAdapter(),
    version_store=_RuleVersionStore(),
)


@app.get("/api/replay/{trace_id}")
def replay_decision(
    trace_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    Replay a past governance decision to verify reproducibility (WQ-262).

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).

    Returns:
        ReplayResult as JSON on success (200).
        404 if trace_id is not found.
        409 if the trace has no rule_version_id (deterministic replay not possible).
    """
    try:
        result = _REPLAY_ENGINE.replay(trace_id)
    except _ReplayNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except _ReplayBlocker as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "replay_blocked",
                "reason": str(exc),
            },
        )

    return {
        "trace_id": result.trace_id,
        "original_outcome": result.original_outcome,
        "replayed_outcome": result.replayed_outcome,
        "is_consistent": result.is_consistent,
        "replayed_at": result.replayed_at,
        "rule_version_id": result.rule_version_id,
    }


# ---------------------------------------------------------------------------
# /api/reports/:report_id/reproduce — WQ-272 Report Reproducibility
# ---------------------------------------------------------------------------

from src.protocols.runtime.report_registry import (
    ReportRegistry as _ReportRegistry,
    ReportReproducer as _ReportReproducer,
)
from src.protocols.runtime.determinism.hasher import ExecutionHasher as _ExecutionHasher

_REPORT_REGISTRY = _ReportRegistry()
_REPORT_REPRODUCER = _ReportReproducer(
    registry=_REPORT_REGISTRY,
    hasher=_ExecutionHasher(),
)


@app.get("/api/reports/{report_id}/reproduce")
def reproduce_report(
    report_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    Re-generate the compliance report identified by report_id from its stored
    inputs and verify that the result matches the originally stored hash (WQ-272).

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).
    Returns 401 if absent or invalid.

    Returns:
        200 — reproduction result with hash_matches, stored_hash,
              reproduced_hash, and the reproduced report content.
        404 — report_id not found in the registry.
        409 — report was regenerated but hash does not match.
        500 — regeneration failed with an unexpected error.
    """
    result = _REPORT_REPRODUCER.reproduce(report_id)

    if result.error and result.reproduced_hash == "" and result.stored_hash == "":
        # report_id not found
        raise HTTPException(status_code=404, detail=result.error)

    if result.error:
        # Regeneration or hashing failed
        raise HTTPException(status_code=500, detail=result.error)

    response_body = {
        "report_id": report_id,
        "hash_matches": result.hash_matches,
        "stored_hash": result.stored_hash,
        "reproduced_hash": result.reproduced_hash,
        "report": result.report.to_dict() if result.report is not None else None,
    }

    if not result.hash_matches:
        raise HTTPException(status_code=409, detail=response_body)

    return response_body


# ---------------------------------------------------------------------------
# /api/decision/:id/full-chain — WQ-264 Decision Continuity Graph
# ---------------------------------------------------------------------------


@app.get("/api/decision/{decision_id}/full-chain")
def get_decision_full_chain(
    decision_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    Return the full decision continuity chain for a given decision_id (WQ-264).

    Links policy version -> rule version -> trace events -> decision -> report
    into a single queryable response.

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).

    Returns:
        DecisionChain as JSON on success (200).
        404 if decision_id is not found.
        501 if the decision graph module is not yet fully implemented.

    STUB — returns 501 until DecisionGraphQuery is fully implemented in the
    Engineering pass. The endpoint signature, auth pattern, and error codes
    are final and must not change during implementation.
    """
    # Try query store by decision_id first (pre-built chains)
    try:
        chain = _DECISION_GRAPH_QUERY.full_chain(decision_id)
        return asdict(chain)
    except KeyError:
        pass

    # Try on-demand build by resolving the trace_id for this decision_id.
    # decision_id is a UUID4; trace_id has format trace_{turn}_{seq}.
    # Use the store's reverse index to find the correct trace_id.
    try:
        resolved_trace_id = _DECISION_CHAIN_STORE.get_trace_id(decision_id)
        if resolved_trace_id is None:
            # No known mapping — cannot build on-demand
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "not_found",
                    "reason": "No decision chain found for the given decision_id.",
                    "decision_id": decision_id,
                },
            )
        records = _get_causal_trace_events(trace_id=resolved_trace_id)
        if records:
            chain = _DECISION_GRAPH_BUILDER.build(resolved_trace_id)
            return asdict(chain)
    except HTTPException:
        raise
    except Exception:
        pass

    raise HTTPException(
        status_code=404,
        detail={
            "error": "not_found",
            "reason": "No decision chain found for the given decision_id.",
            "decision_id": decision_id,
        },
    )


# ---------------------------------------------------------------------------
# /api/attribution/{decision_id} — WQ-269 Multi-Actor Decision Attribution
# ---------------------------------------------------------------------------


@app.get("/api/attribution/{decision_id}")
def get_attribution(
    decision_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    Retrieve actor attribution for a decision (WQ-269).

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).
    Returns 401 if absent or invalid.

    Returns:
        200 — attribution record with decision_id, actors (id, type, role, confidence),
              and recorded_at.
        404 — no attribution found for the given decision_id.
    """
    record = _ATTRIBUTION_WRITER.get_attribution(decision_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"No attribution found for decision_id {decision_id!r}",
        )
    return record.to_dict()


# ---------------------------------------------------------------------------
# /api/trace — WQ-241 Decision Trace Retrieval API
# ---------------------------------------------------------------------------


@app.get("/api/trace")
def get_trace(
    turn_number: int | None = Query(
        None, description="Return trace events for this turn number"
    ),
    trace_id: str | None = Query(
        None, description="Return trace events for this trace_id"
    ),
    principal: _Principal = Depends(require_scope("export")),
):
    """
    Retrieve causal trace events for audit inspection (WQ-241).

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).
    Returns 401 if absent or invalid.

    Provide turn_number OR trace_id. If neither is provided returns 422.

    Returns:
        events: ordered list of trace events (by sequence ascending)
        first_failure: first non-pass event, or null if all passed
    """
    if turn_number is None and trace_id is None:
        raise HTTPException(
            status_code=422,
            detail="At least one of turn_number or trace_id must be provided",
        )

    events = _get_causal_trace_events(turn_number=turn_number, trace_id=trace_id)
    first_failure = _get_causal_first_failure(
        turn_number=turn_number, trace_id=trace_id
    )

    return {
        "events": [
            {
                "trace_id": ev.trace_id,
                "turn_number": ev.turn_number,
                "sequence": ev.sequence,
                "timestamp": ev.timestamp,
                "event_type": ev.event_type,
                "actor": ev.actor,
                "input_state": ev.input_state,
                "output_state": ev.output_state,
                "verdict": ev.verdict,
                "cause": ev.cause,
            }
            for ev in events
        ],
        "first_failure": (
            {
                "trace_id": first_failure.trace_id,
                "turn_number": first_failure.turn_number,
                "sequence": first_failure.sequence,
                "timestamp": first_failure.timestamp,
                "event_type": first_failure.event_type,
                "actor": first_failure.actor,
                "input_state": first_failure.input_state,
                "output_state": first_failure.output_state,
                "verdict": first_failure.verdict,
                "cause": first_failure.cause,
            }
            if first_failure is not None
            else None
        ),
    }


# ---------------------------------------------------------------------------
# /api/scope — WQ-276 Governance Scope Declaration & Boundary Definition
# ---------------------------------------------------------------------------


@app.get("/api/scope/{org_id}")
def get_scope(org_id: str):
    """
    Return the current governance scope declaration for org_id (WQ-276).

    A scope declaration records every system, model, and workflow the org has
    explicitly addressed — either included in governance coverage or explicitly
    excluded with a stated reason.

    Returns 404 when no declaration has been submitted for the org.

    Response shape:
      org_id      : str
      version     : str
      declared_at : ISO-8601 UTC timestamp
      entries     : list of ScopeEntry dicts
        entry_id        : str
        entry_type      : "system" | "model" | "workflow"
        name            : str
        description     : str
        included        : bool
        exclusion_reason: str | null
        declared_at     : ISO-8601 UTC timestamp
        declared_by     : str
    """
    declaration = _SCOPE_REGISTRY.get_current(org_id)
    if declaration is None:
        raise HTTPException(
            status_code=404,
            detail=f"No scope declaration found for org_id {org_id!r}",
        )
    return {
        "org_id": declaration.org_id,
        "version": declaration.version,
        "declared_at": declaration.declared_at.isoformat(),
        "entries": [
            {
                "entry_id": e.entry_id,
                "entry_type": e.entry_type.value,
                "name": e.name,
                "description": e.description,
                "included": e.included,
                "exclusion_reason": e.exclusion_reason,
                "declared_at": e.declared_at.isoformat(),
                "declared_by": e.declared_by,
            }
            for e in declaration.entries
        ],
    }


@app.get("/api/scope/{org_id}/gaps")
def get_scope_gaps(org_id: str):
    """
    Return assets discoverable for org_id that have no governance scope entry
    (WQ-276).

    Gaps indicate potential blind spots: assets that are running but have never
    been explicitly included or excluded from governance coverage.

    Note: the gap detector ships with a NullDiscoverySource stub. Until
    Engineering wires in a real asset inventory adapter, this endpoint will
    always return an empty gaps list. The stub_discovery field signals when
    the null source is active.

    Response shape:
      org_id          : str
      gaps            : list[str]   — names of undeclared assets
      stub_discovery  : bool        — true while NullDiscoverySource is active
    """
    gaps = _SCOPE_GAP_DETECTOR.detect(org_id)
    return {
        "org_id": org_id,
        "gaps": gaps,
        "stub_discovery": True,  # Set to False once a real DiscoverySource is wired
    }


@app.post("/chat")
def chat(
    turn: Turn,
    x_user_id: str = Header(default="default"),
    principal: _Principal = Depends(require_scope("submit")),
):
    request_id = str(uuid.uuid4())
    started = time.time()

    log.info("request_id=%s user=%s raw_input=%r", request_id, x_user_id, turn.message)

    # Side-channel: run signal engine (read-only) to determine response_type
    # and dominant signal before routing. Does not modify any runtime state.
    prior_signal = _TENANT_PRIOR_SIGNAL.get(x_user_id)
    sig_ctx = _signal_engine.process(turn.message, prior_signal=prior_signal)
    is_resolve = sig_ctx.response_type == "resolve"
    signal_category = (
        sig_ctx.dominant_signal if not sig_ctx.clarification_needed else ""
    )

    # Advance prior_signal for this tenant on the next turn.
    if signal_category:
        _TENANT_PRIOR_SIGNAL[x_user_id] = signal_category

    # WQ-122 — Agent activation authority: write agent_topology into runtime
    # health state before handle_user_turn() so mediation can read it via
    # _resolve_agent_activation(). Authority: OS signal classifier only.
    # Write condition: signal_category matches a revealed agent's signal field
    # AND that agent has status="revealed". Clears to "none" when no match.
    _activation_topology = "none"
    if signal_category:
        for _a in _user_agents(x_user_id).values():
            if _a.get("signal") == signal_category and _a.get("status") == "revealed":
                _activation_topology = signal_category
                break
    if isinstance(_runtime_router.runtime_health_state, dict):
        _runtime_router.runtime_health_state["agent_topology"] = _activation_topology

    # Set thread-local user_id so conversation handlers can resolve
    # per-tenant history without receiving it through the payload dict.
    _tls.current_user_id = x_user_id

    # Dynamic provider routing — select model_host per turn based on response_type.
    # Resolution turns use INNERLIGHT_RESOLUTION_MODEL when set.
    # All other turns use INNERLIGHT_CLARIFICATION_MODEL when set.
    # Falls back to MODEL_HOST (INNERLIGHT_HOST) when the targeted env var is not set.
    if is_resolve and _RESOLUTION_MODEL:
        _turn_model_host = _RESOLUTION_MODEL
    elif not is_resolve and _CLARIFICATION_MODEL:
        _turn_model_host = _CLARIFICATION_MODEL
    else:
        _turn_model_host = MODEL_HOST

    # Route through InnerLight runtime.
    # host identity and surface are set at server startup via env vars.
    # ingress_surface is always "ui" for this FastAPI ingress path.
    response_text = handle_user_turn(
        turn.message,
        artifact_handoff_handler=_phase1_artifact_handoff_handler,
        model_host=_turn_model_host,
        ingress_surface="ui",
    )

    # WQ-053: contamination guard — reject any response that contains internal
    # context block markers before it is returned or persisted. This catches
    # cases where the runtime returns assembled prompt content instead of a
    # model-generated reply (e.g. no_handler path, future regressions).
    if _is_contaminated(response_text):
        log.error(
            "response_contamination_detected request_id=%s user=%s — replacing with fallback",
            request_id,
            x_user_id,
        )
        response_text = _CONTAMINATION_FALLBACK

    # Agent reveal — only on resolution, only when a signal was identified.
    # Agents are revealed progressively; none are preloaded.
    agent_reveal = None
    if is_resolve and signal_category:
        agent = _get_or_reveal_agent(signal_category, x_user_id)
        if agent:
            agent_reveal = {
                "agent_id": agent["id"],
                "agent_name": agent["name"],
                "short_description": agent["short_description"],
            }

    # Sessions — record signal + resolution pair on resolve turns only.
    # No transcript is stored. No internal runtime state is included.
    session_recorded = False
    if is_resolve and signal_category:
        session_entry = {
            "session_id": request_id,
            "signal": signal_category,
            "resolution": response_text,
            "timestamp": _now_iso(),
            "tag": None,
        }
        _user_sessions(x_user_id).append(session_entry)
        _save_sessions(x_user_id)
        session_recorded = True
        log.info(
            "session_recorded session_id=%s signal=%s", request_id, signal_category
        )

    duration_ms = int((time.time() - started) * 1000)
    log.info(
        "request_id=%s duration_ms=%d response_preview=%r agent_reveal=%r",
        request_id,
        duration_ms,
        response_text[:80],
        agent_reveal["agent_name"] if agent_reveal else None,
    )

    return {
        "request_id": request_id,
        "handled_by": "innerlight_ingress",
        "response": response_text,
        "duration_ms": duration_ms,
        "agent_reveal": agent_reveal,
        "session_recorded": session_recorded,
    }


# ---------------------------------------------------------------------------
# Inline UI
# ---------------------------------------------------------------------------

_UI = """<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <title>InnerLight</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: monospace; background: #0d0d0d; color: #e0e0e0;
           display: flex; height: 100vh; overflow: hidden; }

    /* ── Sidebar ── */
    #sidebar {
      width: 188px;
      background: #111;
      border-right: 1px solid #1e1e1e;
      display: flex;
      flex-direction: column;
      padding: 28px 0 20px;
      gap: 2px;
      flex-shrink: 0;
    }
    .nav-item {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 9px 20px;
      cursor: pointer;
      color: #666;
      font-size: 13px;
      border-left: 2px solid transparent;
      transition: color 0.12s, background 0.12s;
      user-select: none;
    }
    .nav-item:hover:not(.dimmed) { color: #b0b0b0; background: #161616; }
    .nav-item.active {
      color: #e0e0e0;
      background: #161616;
      border-left: 2px solid #7eb8f7;
    }
    .nav-item.dimmed { color: #333; cursor: default; pointer-events: none; }
    .nav-icon { font-size: 15px; width: 18px; text-align: center; flex-shrink: 0; }

    /* ── Main ── */
    #main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }

    /* ── Views ── */
    .view { display: none; flex: 1; flex-direction: column; overflow: hidden; }
    .view.active { display: flex; }

    /* ── Home view ── */
    #home-view {
      align-items: center;
      justify-content: center;
      padding: 60px 40px;
      text-align: center;
    }
    #home-view h1 {
      font-size: 28px;
      font-weight: normal;
      color: #e0e0e0;
      margin-bottom: 14px;
      letter-spacing: -0.3px;
      line-height: 1.3;
    }
    #home-view p {
      font-size: 14px;
      color: #666;
      margin-bottom: 40px;
      max-width: 400px;
      line-height: 1.7;
    }
    #get-started {
      background: #152434;
      border: 1px solid #1e3a5f;
      color: #7eb8f7;
      padding: 11px 30px;
      border-radius: 4px;
      cursor: pointer;
      font-family: monospace;
      font-size: 13px;
      letter-spacing: 0.4px;
      transition: background 0.12s, border-color 0.12s;
    }
    #get-started:hover { background: #1c3048; border-color: #2a4a70; }

    /* ── Chat view ── */
    #chat-view { padding: 16px; gap: 10px; }
    #log {
      flex: 1;
      overflow-y: auto;
      border: 1px solid #1e1e1e;
      padding: 12px;
      border-radius: 4px;
      background: #0d0d0d;
    }
    .entry { padding: 5px 0; border-bottom: 1px solid #161616; line-height: 1.6; font-size: 13px; }
    .entry.you   { color: #7eb8f7; }
    .entry.il    { color: #b0e0b0; white-space: pre-wrap; }
    .entry.err   { color: #f78080; }
    .entry.agent { color: #888; font-size: 11px; letter-spacing: 0.5px; padding: 3px 0; }
    #row { display: flex; gap: 8px; flex-shrink: 0; }
    #input {
      flex: 1;
      background: #111;
      border: 1px solid #2a2a2a;
      color: #e0e0e0;
      padding: 9px 12px;
      border-radius: 4px;
      font-family: monospace;
      font-size: 13px;
    }
    #input:focus { outline: none; border-color: #444; }
    #send-btn {
      background: #1a1a1a;
      border: 1px solid #2a2a2a;
      color: #888;
      padding: 9px 18px;
      border-radius: 4px;
      cursor: pointer;
      font-family: monospace;
      font-size: 13px;
      transition: color 0.12s, background 0.12s;
    }
    #send-btn:hover { background: #222; color: #e0e0e0; }

    /* ── Agents view ── */
    #agents-view { padding: 24px; gap: 16px; overflow-y: auto; }
    #agents-header {
      font-size: 13px;
      color: #666;
      border-bottom: 1px solid #1e1e1e;
      padding-bottom: 12px;
      flex-shrink: 0;
    }
    #agents-list {
      display: flex;
      flex-direction: column;
      gap: 12px;
      overflow-y: auto;
    }
    .no-agents {
      color: #444;
      font-size: 13px;
      padding: 20px 0;
    }
    .agent-card {
      background: #111;
      border: 1px solid #1e1e1e;
      border-radius: 4px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .agent-name {
      font-size: 14px;
      color: #e0e0e0;
      font-weight: normal;
    }
    .agent-desc {
      font-size: 12px;
      color: #666;
      line-height: 1.6;
    }
    .agent-fields {
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .agent-fields label {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 11px;
      color: #555;
      letter-spacing: 0.4px;
    }
    .agent-field {
      flex: 1;
      background: #0d0d0d;
      border: 1px solid #2a2a2a;
      color: #b0b0b0;
      padding: 5px 8px;
      border-radius: 3px;
      font-family: monospace;
      font-size: 11px;
    }
    .agent-field:focus { outline: none; border-color: #444; }
    .agent-actions {
      display: flex;
      gap: 8px;
    }
    .agent-actions button {
      background: #1a1a1a;
      border: 1px solid #2a2a2a;
      color: #888;
      padding: 5px 14px;
      border-radius: 3px;
      cursor: pointer;
      font-family: monospace;
      font-size: 11px;
      transition: color 0.12s, background 0.12s;
    }
    .agent-actions button:hover { background: #222; color: #e0e0e0; }
    .agent-actions .delete-btn:hover { color: #f78080; }

    /* ── Sessions view ── */
    #sessions-view { padding: 24px; gap: 16px; overflow-y: auto; }
    #sessions-header {
      font-size: 13px;
      color: #666;
      border-bottom: 1px solid #1e1e1e;
      padding-bottom: 12px;
      flex-shrink: 0;
    }
    #sessions-list {
      display: flex;
      flex-direction: column;
      gap: 10px;
      overflow-y: auto;
    }
    .no-sessions {
      color: #444;
      font-size: 13px;
      padding: 20px 0;
    }
    .session-card {
      background: #111;
      border: 1px solid #1e1e1e;
      border-radius: 4px;
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .session-meta {
      display: flex;
      align-items: center;
      gap: 12px;
      font-size: 11px;
      color: #555;
      letter-spacing: 0.4px;
    }
    .session-signal {
      color: #7eb8f7;
      font-size: 11px;
      letter-spacing: 0.5px;
      text-transform: uppercase;
    }
    .session-timestamp { color: #444; }
    .session-tag { color: #666; font-style: italic; }
    .session-resolution {
      font-size: 13px;
      color: #b0e0b0;
      line-height: 1.6;
      white-space: pre-wrap;
    }
  </style>
</head>
<body>
  <nav id="sidebar">
    <div class="nav-item active" id="nav-home">
      <span class="nav-icon">&#8962;</span>
      <span>Home</span>
    </div>
    <div class="nav-item" id="nav-chat">
      <span class="nav-icon">&#128172;</span>
      <span>Chat</span>
    </div>
    <div class="nav-item dimmed" id="nav-agents">
      <span class="nav-icon">&#9671;</span>
      <span>Agents</span>
    </div>
    <div class="nav-item dimmed" id="nav-sessions">
      <span class="nav-icon">&#9711;</span>
      <span>Sessions</span>
    </div>

  </nav>

  <main id="main">
    <div id="home-view" class="view active">
      <h1>A space to think clearly.</h1>
      <p>Bring what&#8217;s on your mind. One thing at a time.</p>
      <button id="get-started">Get Started</button>
    </div>

    <div id="chat-view" class="view">
      <div id="log"></div>
      <div id="row">
        <input id="input" placeholder="What&#8217;s on your mind&#8230;" autocomplete="off" />
        <button id="send-btn">Send</button>
      </div>
    </div>

    <div id="agents-view" class="view">
      <div id="agents-header">Your agents</div>
      <div id="agents-list"></div>
    </div>

    <div id="sessions-view" class="view">
      <div id="sessions-header">Sessions</div>
      <div id="sessions-list"></div>
    </div>
  </main>

  <script>
    const logEl   = document.getElementById("log");
    const inputEl = document.getElementById("input");

    let agentsUnlocked   = false;
    let sessionsUnlocked = false;

    // ── View navigation ──────────────────────────────────────────────────

    function showView(name) {
      document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
      document.getElementById(name + "-view").classList.add("active");
      document.querySelectorAll(".nav-item:not(.dimmed)").forEach(n => n.classList.remove("active"));
      const navEl = document.getElementById("nav-" + name);
      if (navEl) navEl.classList.add("active");
      if (name === "chat") inputEl.focus();
      if (name === "agents") fetchAndRenderAgents();
      if (name === "sessions") fetchAndRenderSessions();
    }

    // ── Agent reveal ─────────────────────────────────────────────────────

    function unlockAgentsMenu() {
      if (agentsUnlocked) return;
      agentsUnlocked = true;
      const navAgents = document.getElementById("nav-agents");
      navAgents.classList.remove("dimmed");
      navAgents.onclick = () => showView("agents");
    }

    function handleAgentReveal(reveal) {
      if (!reveal) return;
      unlockAgentsMenu();
      addEntry("agent", "[ " + reveal.agent_name + " ]");
    }

    // ── Agents view ──────────────────────────────────────────────────────

    async function fetchAndRenderAgents() {
      try {
        const res  = await fetch("/agents");
        const data = await res.json();
        renderAgents(data.agents);
      } catch (err) {
        document.getElementById("agents-list").textContent = "Unable to load agents.";
      }
    }

    function renderAgents(agents) {
      const container = document.getElementById("agents-list");
      container.innerHTML = "";
      if (!agents || agents.length === 0) {
        const empty = document.createElement("div");
        empty.className = "no-agents";
        empty.textContent = "No agents revealed yet. Agents appear after a resolution.";
        container.appendChild(empty);
        return;
      }
      agents.forEach(agent => {
        const card = document.createElement("div");
        card.className = "agent-card";
        card.dataset.id = agent.id;

        card.innerHTML =
          "<div class='agent-name'>" + escHtml(agent.name) + "</div>" +
          "<div class='agent-desc'>" + escHtml(agent.short_description) + "</div>" +
          "<div class='agent-fields'>" +
            "<label>Tone<input class='agent-field' data-field='tone' value='" + escAttr(agent.tone) + "' /></label>" +
            "<label>Language<input class='agent-field' data-field='language' value='" + escAttr(agent.language) + "' /></label>" +
            "<label>Emphasis<input class='agent-field' data-field='emphasis' value='" + escAttr(agent.emphasis) + "' /></label>" +
          "</div>" +
          "<div class='agent-actions'>" +
            "<button onclick='saveAgent(this)'>Save</button>" +
            "<button class='delete-btn' onclick='deleteAgent(this)'>Delete</button>" +
          "</div>";

        container.appendChild(card);
      });
    }

    async function saveAgent(btn) {
      const card = btn.closest(".agent-card");
      const agentId = card.dataset.id;
      const fields = card.querySelectorAll(".agent-field");
      const update = {};
      fields.forEach(f => { update[f.dataset.field] = f.value; });
      try {
        await fetch("/agents/" + agentId, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(update),
        });
        const prev = btn.textContent;
        btn.textContent = "Saved";
        setTimeout(() => { btn.textContent = prev; }, 1500);
      } catch (err) {
        btn.textContent = "Error";
      }
    }

    async function deleteAgent(btn) {
      const card = btn.closest(".agent-card");
      const agentId = card.dataset.id;
      try {
        await fetch("/agents/" + agentId, { method: "DELETE" });
        card.remove();
        // If list is now empty, show empty state
        const container = document.getElementById("agents-list");
        if (container.children.length === 0) {
          const empty = document.createElement("div");
          empty.className = "no-agents";
          empty.textContent = "No agents revealed yet. Agents appear after a resolution.";
          container.appendChild(empty);
        }
      } catch (err) {
        btn.textContent = "Error";
      }
    }

    // ── Sessions view ─────────────────────────────────────────────────────

    function unlockSessionsMenu() {
      if (sessionsUnlocked) return;
      sessionsUnlocked = true;
      const navSessions = document.getElementById("nav-sessions");
      navSessions.classList.remove("dimmed");
      navSessions.onclick = () => showView("sessions");
    }

    async function fetchAndRenderSessions() {
      try {
        const res  = await fetch("/sessions");
        const data = await res.json();
        renderSessions(data.sessions);
      } catch (err) {
        document.getElementById("sessions-list").textContent = "Unable to load sessions.";
      }
    }

    function renderSessions(sessions) {
      const container = document.getElementById("sessions-list");
      container.innerHTML = "";
      if (!sessions || sessions.length === 0) {
        const empty = document.createElement("div");
        empty.className = "no-sessions";
        empty.textContent = "No sessions yet. Sessions appear after a resolution.";
        container.appendChild(empty);
        return;
      }
      sessions.forEach(s => {
        const card = document.createElement("div");
        card.className = "session-card";

        const ts = s.timestamp ? s.timestamp.replace("T", " ").replace("+00:00", " UTC") : "";
        const tagHtml = s.tag
          ? "<span class='session-tag'>" + escHtml(s.tag) + "</span>"
          : "";

        card.innerHTML =
          "<div class='session-meta'>" +
            "<span class='session-signal'>" + escHtml(s.signal) + "</span>" +
            "<span class='session-timestamp'>" + escHtml(ts) + "</span>" +
            tagHtml +
          "</div>" +
          "<div class='session-resolution'>" + escHtml(s.resolution) + "</div>";

        container.appendChild(card);
      });
    }

    // ── Chat ─────────────────────────────────────────────────────────────

    function addEntry(cls, text) {
      const div = document.createElement("div");
      div.className = "entry " + cls;
      div.textContent = text;
      logEl.appendChild(div);
      logEl.scrollTop = logEl.scrollHeight;
    }

    async function send() {
      const text = inputEl.value.trim();
      if (!text) return;
      inputEl.value = "";
      addEntry("you", "> " + text);
      try {
        const res  = await fetch("/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        const data = await res.json();
        addEntry("il", data.response);
        if (data.agent_reveal) {
          handleAgentReveal(data.agent_reveal);
        }
        if (data.session_recorded) {
          unlockSessionsMenu();
        }
      } catch (err) {
        addEntry("err", "error: " + err.message);
      }
    }

    // ── Utilities ────────────────────────────────────────────────────────

    function escHtml(s) {
      return String(s)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function escAttr(s) {
      return String(s).replace(/'/g, "&#39;").replace(/"/g, "&quot;");
    }

    document.getElementById("nav-home").addEventListener("click", () => showView("home"));
    document.getElementById("nav-chat").addEventListener("click", () => showView("chat"));
    document.getElementById("get-started").addEventListener("click", () => showView("chat"));
    document.getElementById("send-btn").addEventListener("click", send);
    inputEl.addEventListener("keydown", e => { if (e.key === "Enter") send(); });

    // ── Startup state restore ──────────────────────────────────────────────
    // Restores menu unlock states from persisted data without exposing
    // internal runtime state to the UI.

    async function initState() {
      try {
        const res  = await fetch("/state");
        const data = await res.json();
        if (data.agents_unlocked)   unlockAgentsMenu();
        if (data.sessions_unlocked) unlockSessionsMenu();
      } catch (_) {
        // Non-blocking — continue silently if endpoint unavailable.
      }
    }

    document.addEventListener("DOMContentLoaded", initState);
  </script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def ui():
    dist_index = REPO_ROOT / "ui" / "dist" / "index.html"
    if dist_index.exists():
        return HTMLResponse(content=dist_index.read_text())
    return HTMLResponse(content=_UI)  # fallback to inline UI


@app.get("/api/boundary/{decision_id}")
def get_boundary_summary(
    decision_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-268: Return boundary enforcement summary for a given decision_id.

    Response fields:
        decision_id:          str
        total_checks:         int
        enforced_count:       int
        violated_count:       int
        not_applicable_count: int
        overall_verdict:      str  — "enforced" | "violated" | "not_applicable" | "unknown"
        checks:               list of boundary check records
    """
    summary = _BOUNDARY_REPORTER.get_summary(decision_id)
    if summary.total_checks == 0:
        raise HTTPException(
            status_code=404, detail="No boundary checks found for decision_id"
        )
    return {
        "decision_id": summary.decision_id,
        "total_checks": summary.total_checks,
        "enforced_count": summary.enforced_count,
        "violated_count": summary.violated_count,
        "not_applicable_count": summary.not_applicable_count,
        "overall_verdict": summary.overall_verdict,
        "checks": [
            {
                "decision_id": c.decision_id,
                "boundary_type": c.boundary_type,
                "verdict": c.verdict.value,
                "detail": c.detail,
                "checked_at": c.checked_at.isoformat(),
            }
            for c in summary.checks
        ],
    }


# ---------------------------------------------------------------------------
# WQ-266 — External Evidence Ingestion (Architect-ratified schema)
# ---------------------------------------------------------------------------


class _IngestEventRequest(BaseModel):
    source: str
    event_type: str
    occurred_at: str
    payload: dict
    correlation_id: str | None = None
    submitted_by: str | None = None
    # WQ-330: caller-supplied idempotency key. When provided, the event is
    # stored under this key and subsequent calls with the same key are treated
    # as duplicates (safe replay). When absent a fresh UUID is generated.
    idempotency_key: str | None = None


@app.post("/api/events/ingest", status_code=202)
def ingest_event(
    body: _IngestEventRequest,
    principal: _Principal = Depends(require_scope("submit")),
):
    """
    Ingest an external system event into governance evaluation.

    Auth: Bearer token (INNERLIGHT_API_TOKEN env var).

    WQ-330 Idempotency & Replay Protection:
      - If ``idempotency_key`` is provided, it is used as the event_id.
        Subsequent calls with the same ``idempotency_key`` return 202 with
        ``is_duplicate: true`` and the original event_id — no new state is written.
      - If ``idempotency_key`` is absent, a fresh UUID4 event_id is generated.

    Request fields (all required unless noted):
      source         — origin system identifier
      event_type     — categorized event class
      occurred_at    — ISO-8601 datetime
      payload        — raw event data object
      correlation_id — (optional) links to existing internal decision trace
      submitted_by   — (optional) actor identity
      idempotency_key — (optional) caller-supplied dedup key

    Returns 202 Accepted:
      event_id       — internal UUID (or idempotency_key if supplied)
      status         — "accepted" or "duplicate"
      trace_attached — true only if correlation_id resolved to existing trace
      is_duplicate   — true if this event_id was already processed

    Returns 422 for missing required fields (Pydantic validation).
    """
    # WQ-330: use caller-supplied idempotency key as event_id if provided,
    # otherwise generate a fresh UUID so every un-keyed call is unique.
    event_id = body.idempotency_key if body.idempotency_key else str(uuid.uuid4())

    # WQ-330: reject duplicates before writing any state.
    if _NORMALIZED_EVIDENCE_STORE.is_duplicate(event_id):
        return {
            "event_id": event_id,
            "status": "duplicate",
            "trace_attached": False,
            "is_duplicate": True,
        }

    event = _NormalizedEvent(
        event_id=event_id,
        source=body.source,
        event_type=body.event_type,
        occurred_at=body.occurred_at,
        received_at=datetime.now(timezone.utc).isoformat(),
        payload=body.payload,
        correlation_id=body.correlation_id,
        submitted_by=body.submitted_by,
        normalization_version=_NORMALIZATION_VERSION,
    )

    trace_attached = _NORMALIZED_EVIDENCE_STORE.save(event)

    return {
        "event_id": event.event_id,
        "status": "accepted",
        "trace_attached": trace_attached,
        "is_duplicate": False,
    }


# ---------------------------------------------------------------------------
# WQ-270 — Governance Change Approval & Version Control (stubs)
# ---------------------------------------------------------------------------


class _GovChangeSubmitRequest(BaseModel):
    kind: str
    rule_id: Optional[str] = None
    policy_id: Optional[str] = None
    proposed_by: str
    justification: str
    proposed_content: dict


class _GovChangeApproveRequest(BaseModel):
    approved_by: str
    notes: Optional[str] = None


@app.post("/api/governance/changes/submit")
def governance_change_submit(
    body: _GovChangeSubmitRequest,
    x_user_id: str = Header(default="default"),
):
    """
    WQ-270: Submit a new governance change proposal.

    Auth: x_user_id header (internal service-to-service only).

    Request body:
        kind:             str — "rule_update" | "policy_update" | "mapping_update"
        rule_id:          str | null — governance rule identifier
        policy_id:        str | null — policy identifier
        proposed_by:      str — non-empty actor identity
        justification:    str — human-readable rationale
        proposed_content: dict — full proposed change content

    Response:
        { "proposal": ChangeProposal.to_dict() }

    Errors:
        400 — missing or empty required field
    """
    try:
        kind = _ChangeKind(body.kind)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"invalid kind: {body.kind!r}")
    try:
        proposal = _GOVERNANCE_CHANGE_WORKFLOW.submit(
            kind=kind,
            proposed_by=body.proposed_by,
            justification=body.justification,
            proposed_content=body.proposed_content,
            rule_id=body.rule_id,
            policy_id=body.policy_id,
            actor_role="governance_submitter",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"proposal": proposal.to_dict()}


@app.post("/api/governance/changes/{proposal_id}/approve")
def governance_change_approve(
    proposal_id: str,
    body: _GovChangeApproveRequest,
    x_user_id: str = Header(default="default"),
):
    """
    WQ-270: Approve or reject a pending governance change proposal.

    This endpoint handles both approve and reject based on body content.
    To reject, set approved_by and include notes; the workflow layer
    distinguishes approve vs reject via a separate reject endpoint
    (see /api/governance/changes/{proposal_id}/reject — to be added by Engineering
    if required, or reject logic may be embedded here via a status field).

    Auth: x_user_id header (internal service-to-service only).

    Path param:
        proposal_id: UUID4 string identifying the proposal.

    Request body:
        approved_by: str — non-empty actor identity of the approver
        notes:       str | null — optional commentary

    Response:
        { "change": VersionedChange.to_dict() }

    Errors:
        400 — approved_by empty, proposal not found, or already decided
    """
    try:
        versioned_change = _GOVERNANCE_CHANGE_WORKFLOW.approve(
            proposal_id=proposal_id,
            approved_by=body.approved_by,
            notes=body.notes,
            actor_role="governance_approver",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"change": versioned_change.to_dict()}


@app.get("/api/governance/changes/pending")
def governance_changes_pending(
    limit: int = Query(100, ge=1, le=1000, description="Max proposals to return"),
    offset: int = Query(0, ge=0, description="Skip first N proposals"),
    x_user_id: str = Header(default="default"),
):
    """
    WQ-270: List all pending governance change proposals.

    Auth: x_user_id header (internal service-to-service only).

    Response:
        { "pending": [ ChangeProposal.to_dict(), ... ], "total": int, "limit": int, "offset": int }
    """
    all_pending = _GOVERNANCE_CHANGE_STORE.list_pending()
    total = len(all_pending)
    page = all_pending[offset : offset + limit]
    return {
        "pending": [p.to_dict() for p in page],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


# ---------------------------------------------------------------------------
# WQ-297: Policy Conflict Detection
# ---------------------------------------------------------------------------


@app.get("/api/governance/rules/conflicts")
async def get_rule_conflicts(
    limit: int = Query(100, ge=1, le=1000, description="Max conflicts to return"),
    offset: int = Query(0, ge=0, description="Skip first N conflicts"),
):
    """Return all detected conflicts between active governance rules."""
    from src.protocols.runtime.rule_engine.conflict_detector import detect_conflicts
    from src.protocols.runtime.rule_engine.registry import GAP_TAXONOMY_RULES

    conflicts = detect_conflicts(GAP_TAXONOMY_RULES)
    total = len(conflicts)
    page = conflicts[offset : offset + limit]
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "conflicts": [c.to_dict() for c in page],
    }


@app.get("/api/governance/rules/{rule_id}/history")
def governance_rule_history(
    rule_id: str,
    x_user_id: str = Header(default="default"),
):
    """
    WQ-270: Return the full version history of approved changes for a rule.

    Returns VersionedChange records where proposal.rule_id == rule_id,
    in chronological order (oldest first).

    Auth: x_user_id header (internal service-to-service only).

    Path param:
        rule_id: Governance rule identifier (e.g. "GOV-R004").

    Response:
        { "rule_id": str, "history": [ VersionedChange.to_dict(), ... ] }

    Errors:
        501 — not yet implemented
    """
    raise HTTPException(status_code=501, detail="WQ-270: not yet implemented")


# ---------------------------------------------------------------------------
# WQ-273 — Data Retention & Deletion Policy Engine
# ---------------------------------------------------------------------------


class _PlaceHoldRequest(BaseModel):
    category: str
    object_ids: list[str]
    held_by: str
    reason: str


class _PurgeRequest(BaseModel):
    cutoff_date: str  # ISO-8601 date string, e.g. "2024-01-01"
    operator: str


class _RoleAssignRequest(BaseModel):
    user_id: str
    role_id: str


# ---------------------------------------------------------------------------
# WQ-295 — Decision Accountability Binding
# ---------------------------------------------------------------------------


class _AccountabilityBindingRequest(BaseModel):
    decision_owner: str
    approver_id: Optional[str] = None
    accountability_level: str = "standard"  # "standard" | "high_impact"
    binding_notes: Optional[str] = None


@app.get("/api/retention/policies")
def retention_list_policies(
    limit: int = Query(100, ge=1, le=1000, description="Max policies to return"),
    offset: int = Query(0, ge=0, description="Skip first N policies"),
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-273: Return all registered retention policies.

    Auth: Bearer token (INNERLIGHT_API_TOKEN).

    Response:
        { "policies": [ RetentionPolicy.to_dict(), ... ], "total": int, "limit": int, "offset": int }

    Errors:
        401 — missing or invalid bearer token
        501 — not yet implemented
    """
    raise HTTPException(status_code=501, detail="WQ-273: not yet implemented")


@app.post("/api/retention/holds")
def retention_place_hold(
    body: _PlaceHoldRequest,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-273: Place a legal hold on one or more objects within a category.

    Auth: Bearer token (INNERLIGHT_API_TOKEN).

    Request body:
        category:   DataCategory string value (e.g. "audit_log")
        object_ids: Non-empty list of object identifier strings
        held_by:    Non-empty identity of the principal placing the hold
        reason:     Non-empty free-text justification

    Response:
        { "hold": LegalHold.to_dict() }

    Errors:
        400 — missing or empty required field; unknown category
        401 — missing or invalid bearer token
        501 — not yet implemented
    """
    raise HTTPException(status_code=501, detail="WQ-273: not yet implemented")


# ---------------------------------------------------------------------------
# WQ-303 — Legal Hold & Evidence Preservation Controls
# ---------------------------------------------------------------------------


@app.post("/api/legal-hold/apply")
def legal_hold_apply(
    body: _PlaceHoldRequest,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-303: Place a legal hold on one or more objects within a category.

    Auth: Bearer token (INNERLIGHT_API_TOKEN).

    Request body:
        category:   DataCategory string value (e.g. "decision_chain", "snapshot")
        object_ids: Non-empty list of object identifier strings
        held_by:    Non-empty identity of the principal placing the hold
        reason:     Non-empty free-text justification

    Response:
        { "hold": LegalHold.to_dict() }

    Errors:
        400 — missing or empty required field; unknown category
        401 — missing or invalid bearer token
    """
    # Validate category
    try:
        category = _DataCategory(body.category)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown category {body.category!r}. Valid values: {[c.value for c in _DataCategory]}",
        )

    # Validate required non-empty fields
    if not body.object_ids:
        raise HTTPException(status_code=400, detail="object_ids must be non-empty")
    if not body.held_by:
        raise HTTPException(status_code=400, detail="held_by must be non-empty")
    if not body.reason:
        raise HTTPException(status_code=400, detail="reason must be non-empty")

    hold = _LEGAL_HOLD_REGISTRY.place_hold(
        category=category,
        object_ids=body.object_ids,
        held_by=body.held_by,
        reason=body.reason,
    )
    return {"hold": hold.to_dict()}


@app.get("/api/legal-hold/status")
def legal_hold_status(
    category: str = Query(..., description="DataCategory string value"),
    object_id: str = Query(..., description="Object identifier to check"),
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-303: Check whether a specific object is under an active legal hold.

    Auth: Bearer token (INNERLIGHT_API_TOKEN).

    Query params:
        category:  DataCategory string value (e.g. "decision_chain", "snapshot")
        object_id: Object identifier to check

    Response:
        { "on_hold": bool, "hold_id": str | None }

    Errors:
        400 — missing param; unknown category
        401 — missing or invalid bearer token
    """
    try:
        cat = _DataCategory(category)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown category {category!r}. Valid values: {[c.value for c in _DataCategory]}",
        )

    on_hold = _LEGAL_HOLD_REGISTRY.is_on_hold(cat, object_id)
    hold_id = _LEGAL_HOLD_REGISTRY.find_hold_id(cat, object_id)
    return {"on_hold": on_hold, "hold_id": hold_id}


@app.delete("/api/retention/holds/{hold_id}")
def retention_release_hold(
    hold_id: str,
    released_by: str = Query(...),
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-273: Release an active legal hold.

    Auth: Bearer token (INNERLIGHT_API_TOKEN).

    Path param:
        hold_id: UUID4 string identifying the hold to release.

    Query param:
        released_by: Non-empty identity of the principal releasing the hold.

    Response:
        { "hold": LegalHold.to_dict() }  — with released_at populated

    Errors:
        400 — released_by empty
        401 — missing or invalid bearer token
        404 — hold_id not found
        501 — not yet implemented
    """
    raise HTTPException(status_code=501, detail="WQ-273: not yet implemented")


@app.post("/api/retention/purge/{category}")
def retention_purge_category(
    category: str,
    body: _PurgeRequest,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-273: Trigger an expiry purge for all objects in a category older than
    cutoff_date.

    Auth: Bearer token (INNERLIGHT_API_TOKEN).

    Path param:
        category: DataCategory string value (e.g. "snapshot").

    Request body:
        cutoff_date: ISO-8601 date string — objects created before this date
                     are eligible for deletion.
        operator:    Non-empty identity of the caller triggering the purge.

    Response:
        { "deleted": [ DeletionRecord.to_dict(), ... ], "count": int }

    Errors:
        400 — unknown category; invalid cutoff_date; operator empty
        401 — missing or invalid bearer token
        409 — one or more objects are under a legal hold (LegalHoldActiveError)
        501 — not yet implemented
    """
    raise HTTPException(status_code=501, detail="WQ-273: not yet implemented")


# ---------------------------------------------------------------------------
# Snapshot routes — WQ-267
# ---------------------------------------------------------------------------


@app.get("/api/snapshot/{snapshot_id}")
def get_snapshot(
    snapshot_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    Retrieve a system state snapshot by its UUID4 snapshot_id (WQ-267).

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).

    Returns:
        snapshot.to_dict() on 200.
        401 if not authenticated.
        404 if snapshot_id is not found.
    """
    snapshot = _SNAPSHOT_RECONSTRUCTOR.get_snapshot(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return snapshot.to_dict()


@app.get("/api/decision/{decision_id}/snapshot")
def get_snapshot_for_decision(
    decision_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    Retrieve the snapshot anchored to a governance decision (WQ-267).

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).

    Returns:
        snapshot.to_dict() on 200.
        401 if not authenticated.
        404 if no snapshot exists for this decision_id.
    """
    snapshot = _SNAPSHOT_RECONSTRUCTOR.get_snapshot_for_decision(decision_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Snapshot not found for decision")
    return snapshot.to_dict()


# ---------------------------------------------------------------------------
# WQ-295 — Decision Accountability Binding API
# /api/decision/:id/accountability
# ---------------------------------------------------------------------------


@app.get("/api/decision/{decision_id}/accountability")
def get_decision_accountability(
    decision_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    Retrieve the accountability binding for a governance decision (WQ-295).

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).

    Returns:
        AccountabilityBinding as JSON on 200.
        401 if not authenticated.
        404 if no binding exists for the given decision_id.
    """
    binding = _DECISION_ARTIFACT_STORE.get_accountability(decision_id)
    if binding is None:
        raise HTTPException(
            status_code=404,
            detail=f"No accountability binding found for decision_id {decision_id!r}",
        )
    return binding.to_dict()


@app.post("/api/decision/{decision_id}/accountability")
def bind_decision_accountability(
    decision_id: str,
    body: _AccountabilityBindingRequest,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    Create or replace the accountability binding for a governance decision (WQ-295).

    Emits governance_accountability_bound event to the event log.
    Enforces approver_id requirement for high_impact accountability_level.

    Auth: Bearer token in Authorization header (INNERLIGHT_API_TOKEN env var).

    Body:
        decision_owner:        Non-empty identity string of the decision owner
        approver_id:           Optional identity of the approver
        accountability_level:  "standard" (default) or "high_impact"
        binding_notes:         Optional rationale text

    Returns:
        AccountabilityBinding as JSON on 201 (created) or 200 (replaced).
        400 if decision_owner is empty or high_impact without approver_id.
        401 if not authenticated.
    """
    # Validate non-empty decision_owner
    if not body.decision_owner or not body.decision_owner.strip():
        raise HTTPException(
            status_code=400,
            detail="decision_owner must be a non-empty string",
        )

    # Validate approver_id for high_impact
    level_str = body.accountability_level.lower()
    if level_str not in ("standard", "high_impact"):
        raise HTTPException(
            status_code=400,
            detail="accountability_level must be 'standard' or 'high_impact'",
        )

    if level_str == "high_impact" and (
        body.approver_id is None or not body.approver_id.strip()
    ):
        raise HTTPException(
            status_code=400,
            detail="approver_id is required for high_impact accountability_level",
        )

    # Build the binding
    try:
        binding = _generate_binding(
            decision_id=decision_id,
            decision_owner=body.decision_owner.strip(),
            approver_id=body.approver_id.strip() if body.approver_id else None,
            accountability_level=_AccountabilityLevel(level_str),
            binding_notes=body.binding_notes.strip() if body.binding_notes else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Store it
    _DECISION_ARTIFACT_STORE.put_accountability(binding)

    # Emit event to event log
    _EVENT_LOG.append(
        event_type="governance_accountability_bound",
        payload={
            "decision_id": decision_id,
            "decision_owner": body.decision_owner.strip(),
            "approver_id": body.approver_id.strip() if body.approver_id else None,
            "accountability_level": level_str,
            "binding_notes": body.binding_notes,
        },
    )

    # Determine if this was a create or replace
    # Check if binding existed before (we just overwrote it)
    # Return 201 for new bindings, 200 for updates — we track via existence check
    existing = _DECISION_ARTIFACT_STORE.get_accountability(decision_id)
    # We already stored it above, so existing is not None
    # 201 if this was the first time for this decision_id
    # (the store doesn't expose a was_created flag, so we use the rule:
    # if the decision_artifact itself exists, this is an update; else create)
    artifact_exists = _DECISION_ARTIFACT_STORE.get(decision_id) is not None
    status_code = 200 if artifact_exists else 201

    return JSONResponse(content=binding.to_dict(), status_code=status_code)


# ---------------------------------------------------------------------------
# WQ-292 — Decision Replay Endpoint
# POST /api/decision/:id/replay
# GET  /api/decision/:id/replay (retrieve replay results)
# ---------------------------------------------------------------------------


class _ReplayRequest(BaseModel):
    """Body for POST /api/decision/:id/replay."""

    determinism_mode: str = "STRICT"  # "STRICT" or "BOUNDED"
    model_id: Optional[str] = None
    execution_environment: dict[str, Any] = {}
    allow_stale_rules: bool = False


@app.post("/api/decision/{decision_id}/replay")
def replay_decision(
    decision_id: str,
    body: _ReplayRequest,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-292 — Replay a governance decision and validate reproducibility.

    POST /api/decision/:id/replay triggers:
      1. Retrieval of the CanonicalDecisionArtifact (WQ-291) by decision_id.
      2. Trace resolution via trace_hash.
      3. Rule version availability check (pinned rule versions from artifact).
      4. WQ-262 ReplayEngine invocation using causal trace + rule version store.
      5. Outcome comparison under determinism_mode (STRICT or BOUNDED).
      6. ReplayResultRecord written to in-memory replay store.

    Returns ReplayResultRecord as JSON on 200.
    Raises 404 if artifact not found.
    Raises 409 if dependencies are missing and allow_stale_rules=False.
    Raises 500 on unexpected replay engine failure.

    Auth (WQ-UNI-2990): scope=`admin`.
    """
    from src.protocols.runtime.decision_artifact import DeterminismMode, ReplayParams

    # Validate determinism_mode
    mode_str = body.determinism_mode.upper()
    if mode_str not in ("STRICT", "BOUNDED"):
        raise HTTPException(
            status_code=400,
            detail="determinism_mode must be 'STRICT' or 'BOUNDED'",
        )
    determinism_mode = DeterminismMode(mode_str)

    params = ReplayParams(
        determinism_mode=determinism_mode,
        model_id=body.model_id,
        execution_environment=body.execution_environment,
        allow_stale_rules=body.allow_stale_rules,
    )

    engine = _get_artifact_replay_engine()

    from src.protocols.runtime.decision_artifact import (
        DecisionArtifactNotFound,
        ReplayDependencyMissing,
        ReplayEngineError,
    )

    try:
        result = engine.replay(decision_id, params)
    except DecisionArtifactNotFound:
        raise HTTPException(
            status_code=404,
            detail=f"Decision artifact not found: {decision_id}",
        )
    except ReplayDependencyMissing as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )
    except ReplayEngineError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Replay engine error: {exc}",
        )

    return result.to_dict()


@app.get("/api/decision/{decision_id}/replay")
def get_replay_results(
    decision_id: str,
    principal: _Principal = Depends(require_scope("admin")),
):
    """
    WQ-292 — Retrieve all replay result records for a decision_id.

    Returns a list of ReplayResultRecord dicts (newest first).

    Auth (WQ-UNI-2990): scope=`admin`.
    """
    engine = _get_artifact_replay_engine()
    records = engine._replay_store.get_by_decision(decision_id)
    return {"replays": [r.to_dict() for r in reversed(records)]}


# ── Roles & Permissions endpoints — WQ-247 ───────────────────────────────────


@app.get("/api/roles")
def list_roles(
    limit: int = Query(100, ge=1, le=1000, description="Max roles to return"),
    offset: int = Query(0, ge=0, description="Skip first N roles"),
    x_user_id: str = Header(default="default"),
):
    """
    Return all defined roles (WQ-247).

    Returns: { "roles": [Role, ...], "total": int, "limit": int, "offset": int }
    """
    with _lock_rbac:
        roles = list(_ROLES_STORE.values())
    total = len(roles)
    page = roles[offset : offset + limit]
    return {"roles": page, "total": total, "limit": limit, "offset": offset}


@app.get("/api/users")
def list_users(
    limit: int = Query(100, ge=1, le=1000, description="Max users to return"),
    offset: int = Query(0, ge=0, description="Skip first N users"),
    x_user_id: str = Header(default="default"),
):
    """
    Return all users with their assigned role IDs (WQ-247).

    Returns: { "users": [User, ...], "total": int, "limit": int, "offset": int }
    """
    with _lock_rbac:
        users = list(_USERS_STORE.values())
    total = len(users)
    page = users[offset : offset + limit]
    return {"users": page, "total": total, "limit": limit, "offset": offset}


@app.post("/api/roles/assign")
def assign_role(body: _RoleAssignRequest, x_user_id: str = Header(default="default")):
    """
    Assign a role to a user (WQ-247).

    Body: { "user_id": str, "role_id": str }
    Returns: { "success": true }
    """
    with _lock_rbac:
        if body.user_id not in _USERS_STORE:
            raise HTTPException(status_code=404, detail="User not found")
        if body.role_id not in _ROLES_STORE:
            raise HTTPException(status_code=404, detail="Role not found")
        user = _USERS_STORE[body.user_id]
        if body.role_id not in user["roles"]:
            user["roles"].append(body.role_id)
    return {"success": True}


@app.post("/api/roles/unassign")
def unassign_role(body: _RoleAssignRequest, x_user_id: str = Header(default="default")):
    """
    Remove a role from a user (WQ-247).

    Body: { "user_id": str, "role_id": str }
    Returns: { "success": true }
    """
    with _lock_rbac:
        if body.user_id not in _USERS_STORE:
            raise HTTPException(status_code=404, detail="User not found")
        user = _USERS_STORE[body.user_id]
        if body.role_id in user["roles"]:
            user["roles"].remove(body.role_id)
    return {"success": True}


# ---------------------------------------------------------------------------
# /regulator/proof/{decision_id} — WQ-290 Formal Admissibility Proof Artifact
# ---------------------------------------------------------------------------


@app.get("/regulator/proof/{decision_id}")
def get_regulator_proof(
    decision_id: str,
    framework: str = Query("EU_AI_ACT", description="Regulatory framework identifier"),
    format: str = Query("json", description="Output format: json or pdf"),
    x_user_id: str = Header(default="default"),
):
    """
    Generate and return a formal admissibility proof artifact for a governance
    decision, suitable for regulator submission.

    WQ-290 — Formal Admissibility Proof Artifact (Regulator Export).

    Returns:
      - JSON: Full RegulatorProofArtifact with embedded replay evidence,
              custody chain, and Ed25519 signature.
      - PDF: Human-readable rendering of the proof artifact.

    Auth: x_user_id header (internal service-to-service).
    Auth note: For production deployments, add additional authentication
               (e.g. Bearer token) before exposing this endpoint externally.
    """
    generator = _get_regulator_proof_generator()

    # Check decision artifact exists
    artifact = _DECISION_ARTIFACT_STORE.get(decision_id)
    if artifact is None:
        raise HTTPException(
            status_code=404,
            detail=f"decision artifact not found: {decision_id}",
        )

    try:
        proof = generator.generate(
            decision_ids=[decision_id],
            actions=["artifact_generated", "exported"],
            packet_hash=None,
            original_decision=None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if format == "pdf":
        import tempfile
        from pathlib import Path

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            _export_proof_to_pdf(proof, tmp_path)
            with open(tmp_path, "rb") as fh:
                body = fh.read()
        finally:
            import os

            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        from fastapi.responses import StreamingResponse

        return StreamingResponse(
            io.BytesIO(body),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="proof_{decision_id}.pdf"',
            },
        )

    # JSON default
    return proof.for_export()


@app.get("/regulator/proof/{decision_id}/verify")
def verify_regulator_proof(
    decision_id: str,
    x_user_id: str = Header(default="default"),
):
    """
    Verify a regulator proof artifact for a governance decision.

    WQ-290 — Formal Admissibility Proof Artifact (Regulator Export).

    Performs three-phase verification:
      Phase 1: Signature verification (Ed25519)
      Phase 2: Custody chain integrity
      Phase 3: Replay evidence verification

    Returns: VerificationResult with phase-level outcomes.

    Auth: x_user_id header (internal service-to-service).
    """
    from src.protocols.runtime.regulator_proof.verifier import verify_proof
    from src.protocols.runtime.regulator_proof.schema import RegulatorProofArtifact

    artifact = _DECISION_ARTIFACT_STORE.get(decision_id)
    if artifact is None:
        raise HTTPException(
            status_code=404,
            detail=f"decision artifact not found: {decision_id}",
        )

    generator = _get_regulator_proof_generator()
    try:
        proof = generator.generate(
            decision_ids=[decision_id],
            actions=["artifact_generated", "verified"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    result = verify_proof(proof)
    return {
        "admissibility_id": result.admissibility_id,
        "all_passed": result.all_passed,
        "phase1_signature": {
            "phase": result.phase1.phase,
            "name": result.phase1.name,
            "passed": result.phase1.passed,
            "outcome": result.phase1.outcome.value,
            "message": result.phase1.message,
        },
        "phase2_custody": {
            "phase": result.phase2.phase,
            "name": result.phase2.name,
            "passed": result.phase2.passed,
            "outcome": result.phase2.outcome.value,
            "message": result.phase2.message,
        },
        "phase3_replay": {
            "phase": result.phase3.phase,
            "name": result.phase3.name,
            "passed": result.phase3.passed,
            "outcome": result.phase3.outcome.value,
            "message": result.phase3.message,
        },
    }


@app.get("/regulator/proof/{decision_id}/export")
def export_regulator_proof(
    decision_id: str,
    framework: str = Query("EU_AI_ACT", description="Regulatory framework identifier"),
    x_user_id: str = Header(default="default"),
    principal: _Principal = Depends(require_scope("export")),
):
    """
    Export a regulator proof artifact to runtime_state/ as JSON.

    WQ-290 — Formal Admissibility Proof Artifact (Regulator Export).

    Returns: { "path": str, "proof": dict } with the exported file path.

    Auth: x_user_id header (internal service-to-service).
    """
    from pathlib import Path as _Path

    artifact = _DECISION_ARTIFACT_STORE.get(decision_id)
    if artifact is None:
        raise HTTPException(
            status_code=404,
            detail=f"decision artifact not found: {decision_id}",
        )

    generator = _get_regulator_proof_generator()
    try:
        proof = generator.generate(
            decision_ids=[decision_id],
            actions=["artifact_generated", "exported"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    output_dir = REPO_ROOT / "runtime_state" / "regulator_proofs"
    proof_path, manifest = _export_proof_to_json(
        proof, output_dir / f"proof_{decision_id}.json"
    )

    return {
        "path": str(proof_path),
        "manifest": manifest,
        "proof": proof.for_export(),
    }


# ---------------------------------------------------------------------------
# WQ-UNI-3026 — event backend upload endpoint
# ---------------------------------------------------------------------------
# POST /api/event/upload — multipart PDF ingest. Streams the upload body with a
# 10MB chunk-level cap (no full-buffer of oversized payloads), runs the
# 3024 sanitizer, puts to R2 via an injected client, emits Witness events,
# and triggers the 3025 parser.
#
# `org_id` is derived from the authenticated principal — NEVER from a client
# field. R2 client is module-scoped and injectable for tests
# (app.state.event_r2_client + app.state.event_r2_bucket).
# ---------------------------------------------------------------------------
from src.protocols.runtime.event.upload_endpoint import (  # noqa: E402
    eventUploadResult,
    handle_event_upload,
    STATUS_PAYLOAD_TOO_LARGE,
)
from src.protocols.runtime.event.upload_rate_limit import OrgUploadRateLimiter  # noqa: E402

# Single shared rate limiter for the running process. Tests reset via
# `_event_UPLOAD_RATE_LIMITER.reset()`.
_event_UPLOAD_RATE_LIMITER: OrgUploadRateLimiter = OrgUploadRateLimiter()

# Default bucket name; tests / production override via app.state.
_event_UPLOAD_DEFAULT_BUCKET: str = os.environ.get(
    "ORIN_event_UPLOAD_BUCKET", "event-uploads"
)

# 10MB hard cap (parent §5).
_event_UPLOAD_MAX_BYTES: int = 10 * 1024 * 1024

# In-process audit-event sink for Witness propagation. Production wiring
# replaces this with a connector to the immutable event log; for v1 this is
# a bounded list that ops/QA can inspect via the existing audit-export path.
_event_UPLOAD_EVENT_SINK: list[dict] = []
_event_UPLOAD_EVENT_SINK_MAX: int = 10_000


def _emit_event_upload_event(event: dict) -> None:
    """Append upload audit events to the in-process Witness sink.

    WQ-UNI-3028 dual-write shim: ALSO forwards to
    ``runtime.storage.uploads.emit_upload_event`` so that received / parsed /
    isolation_violation events from 3026's upload path land in the same
    immutable event log that 3028's confirm/discard and 3030's purge events
    target. The original list-sink semantics are preserved unchanged so
    nothing in 3026 / 3027 / production audit-export wiring breaks.
    """
    try:
        _event_UPLOAD_EVENT_SINK.append(event)
        # Bound the sink to avoid unbounded growth in long-running processes.
        if len(_event_UPLOAD_EVENT_SINK) > _event_UPLOAD_EVENT_SINK_MAX:
            del _event_UPLOAD_EVENT_SINK[
                : len(_event_UPLOAD_EVENT_SINK) - _event_UPLOAD_EVENT_SINK_MAX
            ]
    except Exception:
        # Audit append must never raise into the request path.
        pass

    # WQ-UNI-3028 — dual-write to 3030 immutable event log. Failures here
    # must NEVER raise into the request path (audit-fan-out is best-effort).
    try:
        _event_dual_write_to_immutable_log(event)
    except Exception:
        pass


def _event_dual_write_to_immutable_log(event: dict) -> None:
    """WQ-UNI-3028 — forward a 3024-shaped upload event to the 3030 ledger.

    Uses ``emit_upload_event`` for received / parsed / isolation_violation,
    matching 3030's "author cannot be verifier" rule (confirmed is reserved
    for the intake-commit path and is emitted there directly).
    """
    from src.protocols.runtime.storage.uploads import (
        UploadEventKind,
        emit_upload_event,
    )

    event_type = event.get("event_type") or ""
    if not event_type.startswith("event_upload."):
        return
    kind_str = event_type[len("event_upload.") :]
    # 'confirmed' must never be forwarded via emit_upload_event (it raises).
    if kind_str == "confirmed":
        return
    try:
        kind = UploadEventKind(kind_str)
    except ValueError:
        return
    org_id = event.get("org_id") or ""
    if not org_id:
        return
    payload = {k: v for k, v in event.items() if k not in ("event_type",)}
    emit_upload_event(
        subsystem="event",
        kind=kind,
        org_id=org_id,
        payload=payload,
    )


def _event_extract_multipart_boundary(content_type: str) -> str:
    """Extract the boundary value from a Content-Type header. Returns "" on miss."""
    if not content_type:
        return ""
    lower = content_type.lower()
    if "multipart/form-data" not in lower:
        return ""
    parts = [p.strip() for p in content_type.split(";")]
    for p in parts:
        if p.lower().startswith("boundary="):
            value = p.split("=", 1)[1].strip()
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            return value
    return ""


def _event_parse_multipart(body: bytes, boundary: str) -> Optional[dict]:
    """
    Minimal RFC 7578 multipart/form-data parser sufficient for this endpoint.

    Recognises only two field names:
        - "file"            → returns __file_bytes__ + __file_filename__
        - "wq_session_id"   → returns the value as text
    Returns None on any structural failure.
    """
    if not boundary:
        return None
    delim = b"--" + boundary.encode("ascii")
    end_delim = delim + b"--"
    # Sections are separated by CRLF + delimiter; strip the leading delimiter.
    if delim not in body:
        return None
    # Drop preamble; split on delimiter.
    parts = body.split(delim)
    out: dict[str, Any] = {}
    for raw in parts:
        if not raw or raw in (b"--", b"--\r\n"):
            continue
        # Each part starts with CRLF then headers; ends with CRLF before next delim.
        # Strip leading CRLF.
        if raw.startswith(b"\r\n"):
            raw = raw[2:]
        # The closing "--" sentinel may appear at the start of the trailer.
        if raw.startswith(b"--"):
            continue
        # Find the blank-line terminator separating headers from body.
        try:
            header_blob, content = raw.split(b"\r\n\r\n", 1)
        except ValueError:
            continue
        # Trim trailing CRLF that precedes the next boundary.
        if content.endswith(b"\r\n"):
            content = content[:-2]
        headers_text = header_blob.decode("utf-8", errors="replace")
        cd_header = ""
        for line in headers_text.split("\r\n"):
            if line.lower().startswith("content-disposition:"):
                cd_header = line[len("content-disposition:") :].strip()
                break
        if not cd_header:
            continue
        # Parse name + filename.
        name = ""
        filename = ""
        for token in cd_header.split(";"):
            token = token.strip()
            if token.lower().startswith("name="):
                v = token.split("=", 1)[1].strip()
                if v.startswith('"') and v.endswith('"'):
                    v = v[1:-1]
                name = v
            elif token.lower().startswith("filename="):
                v = token.split("=", 1)[1].strip()
                if v.startswith('"') and v.endswith('"'):
                    v = v[1:-1]
                filename = v
        if name == "file":
            out["__file_bytes__"] = content
            out["__file_filename__"] = filename
        elif name == "wq_session_id":
            out["wq_session_id"] = content.decode("utf-8", errors="replace")
    return out


def _resolve_event_r2_client() -> tuple[Any, str]:
    """
    Return the (r2_client, bucket) pair to use for the current request.

    Tests inject via app.state.event_r2_client / app.state.event_r2_bucket.
    Production wiring sets these at startup with an SDK-backed client; if
    neither is configured, calling the endpoint raises a generic 500 (no
    SDK available is a deployment-time issue, not a client issue).
    """
    client = getattr(app.state, "event_r2_client", None)
    bucket = getattr(app.state, "event_r2_bucket", None) or _event_UPLOAD_DEFAULT_BUCKET
    return client, bucket


@app.post("/api/event/upload")
async def event_upload_endpoint(
    request: Request,
    principal: _Principal = Depends(require_scope("submit")),
):
    """
    POST /api/event/upload — accept a PDF event, run sanitize+parse, return parse preview.

    See team/handoffs/WQ-UNI-3026_architect_design.md §3 for the full
    contract; team/handoffs/WQ-UNI-3009_architect_design.md §5/§6/§7/§8/§9
    for inherited invariants.
    """
    org_id = _principal_org_id(principal)
    if not org_id:
        return JSONResponse(
            status_code=401,
            content={"error": "authentication required"},
        )

    actor_user_id: str = ""
    try:
        actor_user_id = getattr(request.state, "session_user_id", "") or ""
    except Exception:
        actor_user_id = ""

    # Read the multipart body as a stream, capping at 10MB+epsilon so we
    # never buffer an 11MB payload (parent §5: chunk-level reject). We do
    # not depend on python-multipart — the body is parsed with stdlib only.
    content_type = request.headers.get("content-type", "")
    boundary = _event_extract_multipart_boundary(content_type)
    if not boundary:
        return JSONResponse(
            status_code=400,
            content={"error": "multipart/form-data with boundary required"},
        )

    body_chunks: list[bytes] = []
    total = 0
    cap = _event_UPLOAD_MAX_BYTES + 4096  # tiny headroom for multipart envelope
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > cap:
            return JSONResponse(
                status_code=413,
                content={"error": "file exceeds 10 MB cap"},
            )
        body_chunks.append(chunk)
    raw_body = b"".join(body_chunks)

    parsed = _event_parse_multipart(raw_body, boundary)
    if parsed is None:
        return JSONResponse(
            status_code=400,
            content={"error": "invalid multipart body"},
        )

    file_bytes = parsed.get("__file_bytes__", b"")
    filename = parsed.get("__file_filename__", "")
    if not file_bytes:
        return JSONResponse(
            status_code=400,
            content={"error": "file field is required"},
        )
    if len(file_bytes) > _event_UPLOAD_MAX_BYTES:
        return JSONResponse(
            status_code=413,
            content={"error": "file exceeds 10 MB cap"},
        )

    wq_session_id_raw = parsed.get("wq_session_id", "")
    wq_session_id = (wq_session_id_raw.strip() if wq_session_id_raw else None) or None

    r2_client, bucket = _resolve_event_r2_client()
    if r2_client is None:
        # WQ-UNI-3037: structured error so operators can distinguish a
        # missing R2 wiring from an opaque 500. Startup hook attempts to
        # wire the client; failure is logged with the missing env vars.
        return JSONResponse(
            status_code=503,
            content={
                "error": "ERR_R2_NOT_CONFIGURED",
                "detail": "upload subsystem not configured",
            },
        )

    result: eventUploadResult = handle_event_upload(
        file_bytes=file_bytes,
        filename=filename,
        org_id=org_id,
        actor_user_id=actor_user_id,
        bucket=bucket,
        r2_client=r2_client,
        audit_emit=_emit_event_upload_event,
        rate_limiter=_event_UPLOAD_RATE_LIMITER,
        wq_session_id=wq_session_id,
    )
    return JSONResponse(status_code=result.http_status, content=result.body)


# ---------------------------------------------------------------------------
# WQ-UNI-3028 — event intake confirm + discard endpoints
# ---------------------------------------------------------------------------
# POST /api/event/upload/confirm — practitioner-confirmed commit. Persists the
# practitioner-edited eventIntakeForm and emits event_upload.confirmed via the
# 3030 emit_confirmed_event(from_commit_path=True) call. The
# `confirmed_by_practitioner: bool` parameter is the structural cross-cutting
# invariant from WQ-UNI-3009 §4 — fail-closed when False.
#
# POST /api/event/upload/discard — practitioner discard. Deletes the R2 object
# (org-scope-checked) and emits event_upload.discarded.
#
# Both routes derive `org_id` from the authenticated principal — never from
# the request body. Cross-org access (a body-supplied upload_id whose object
# key segments to a different org) is rejected with HTTP 403 and emits
# event_upload.isolation_violation through 3030's storage primitives. Note:
# design §8 specifies generic-500 for parse-worker key-mismatch (oracle
# suppression at the storage boundary); a route-level confirm/discard with
# a non-secret upload_id is a different surface and 403 is the conventional
# code, per coordinator disposition for WQ-UNI-3028.
# ---------------------------------------------------------------------------
from src.protocols.runtime.compliance.admissibility.deprecation import (
    get_deprecation_headers,
)  # noqa: E402
from src.protocols.runtime.event.intake_commit import (  # noqa: E402
    ConfirmationRequiredError,
    IntakeFormShapeError,
    commit_uploaded_event,
)
from src.protocols.runtime.event.intake_discard import discard_uploaded_event  # noqa: E402
from src.protocols.runtime.event.persistence import eventSubmissionStore  # noqa: E402
from src.protocols.runtime.storage.uploads import (
    IsolationViolation as _UploadsIsolationViolation,
)  # noqa: E402
from src.protocols.runtime.storage.uploads.client import R2Client as _R2ClientWrapper  # noqa: E402

_event_INTAKE_DEFAULT_STORAGE_DIR: str = os.environ.get(
    "ORIN_event_INTAKE_STORAGE_DIR",
    str(REPO_ROOT / "runtime_state" / "event_intake"),
)


def _resolve_event_intake_store() -> eventSubmissionStore:
    """Return the eventSubmissionStore for this process.

    Tests inject via ``app.state.event_intake_store``; production falls through
    to a singleton rooted at ``ORIN_event_INTAKE_STORAGE_DIR``.
    """
    store = getattr(app.state, "event_intake_store", None)
    if store is not None:
        return store
    store = eventSubmissionStore(
        _event_INTAKE_DEFAULT_STORAGE_DIR
    )  # pragma: no cover  # production-only fallback path; tests always inject app.state.event_intake_store
    app.state.event_intake_store = store  # pragma: no cover
    return store  # pragma: no cover


# ---------------------------------------------------------------------------
# WQ-UNI-3129 / 3130 / 3131 / 3133 / 3134 — Supabase persistence accessors.
# Per-domain lazy singletons. Env-presence gates construction:
#   SUPABASE_URL + SUPABASE_SERVICE_KEY both present → adapter built.
#   Either missing → return None → existing persistence=None no-op fires.
# Failure mode: log-and-continue at every caller (PRISM persister still
# raises; the caller wraps + swallows).
# ---------------------------------------------------------------------------
_event_PERSISTENCE: Any = None
_ACTION_LOG_PERSISTENCE: Any = None


def _resolve_event_persistence():
    """Return SupabasePersistenceAdapter or None when env unconfigured."""
    global _event_PERSISTENCE
    if _event_PERSISTENCE is not None:
        return _event_PERSISTENCE
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get(
        "SUPABASE_SERVICE_KEY"
    )
    if not url or not key:
        return None
    try:
        from src.protocols.runtime.event.intake.supabase_persistence import SupabasePersistenceAdapter

        _event_PERSISTENCE = SupabasePersistenceAdapter(url, key)
    except Exception as exc:  # pragma: no cover  # construction is straight-line
        logging.warning("event_persist_adapter_init_failed err=%s", exc)
        return None
    return _event_PERSISTENCE


def _resolve_action_log_persistence():
    """Return SupabaseActionLogAdapter or None when env unconfigured."""
    global _ACTION_LOG_PERSISTENCE
    if _ACTION_LOG_PERSISTENCE is not None:
        return _ACTION_LOG_PERSISTENCE
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get(
        "SUPABASE_SERVICE_KEY"
    )
    if not url or not key:
        return None
    try:
        from src.protocols.runtime.event.intake.action_log_persistence import SupabaseActionLogAdapter

        _ACTION_LOG_PERSISTENCE = SupabaseActionLogAdapter(url, key)
    except Exception as exc:  # pragma: no cover
        logging.warning("action_log_persist_adapter_init_failed err=%s", exc)
        return None
    return _ACTION_LOG_PERSISTENCE


def _supabase_env_present() -> bool:
    """True iff both SUPABASE_URL and SUPABASE_SERVICE_KEY are set."""
    return bool(
        os.environ.get("SUPABASE_URL")
        and (
            os.environ.get("SUPABASE_SECRET_KEY")
            or os.environ.get("SUPABASE_SERVICE_KEY")
        )
    )


def _persist_event_session_mirror(
    *,
    submission_id: str,
    intake_session_id: str,
    org_id: str,
    intake_form: dict,
) -> None:
    """Mirror an event submission to event_sessions via SupabasePersistenceAdapter.

    Best-effort: log-and-continue on failure. No-op when env unconfigured.
    """
    adapter = _resolve_event_persistence()
    if adapter is None:
        return
    # WQ-UNI-3136: Hoist 9 reserved keys from intake_form["session"] into the
    # top level of field_values so SupabasePersistenceAdapter (post-3135) does
    # not raise ValueError on every real call. customer_id is sourced from the
    # authenticated request context (org_id) per architect design §1 Q1.
    session_fields = (
        intake_form.get("session", {}) if isinstance(intake_form, dict) else {}
    )
    if not isinstance(session_fields, dict):
        session_fields = {}
    field_values: dict = {}
    if isinstance(intake_form, dict):
        field_values.update(intake_form)
    # Top-level reserved keys required by the adapter (8 from session + customer_id).
    _RESERVED_FROM_SESSION = (
        "session_organisation",
        "session_primary_contact",
        "session_role_title",
        "session_date_of_intake",
        "session_completed_by",
        "instrument_id",
        "instrument_version",
        "assessment_type",
    )
    for key in _RESERVED_FROM_SESSION:
        if key in session_fields and session_fields[key] not in (None, ""):
            field_values[key] = session_fields[key]
    # customer_id: from authenticated request context (org_id) when not present.
    if "customer_id" not in field_values or field_values.get("customer_id") in (
        None,
        "",
    ):
        field_values["customer_id"] = org_id
    try:
        from src.protocols.runtime.event.intake.session import IntakeSession, IntakeStatus

        now_iso = datetime.now(timezone.utc).isoformat()
        sess = IntakeSession(
            session_id=intake_session_id,
            system_id=str(session_fields.get("session_organisation") or org_id),
            schema_id=str(session_fields.get("instrument_id") or "event"),
            status=(
                IntakeStatus.SUBMITTED
                if hasattr(IntakeStatus, "SUBMITTED")
                else list(IntakeStatus)[-1]
            ),
            field_values=field_values,
            evidence_refs={},
            errors=[],
            created_at=now_iso,
            updated_at=now_iso,
        )
        adapter.save_session(sess)
    except ValueError as exc:
        # WQ-UNI-3136: surface reserved-key contract violations explicitly so
        # future drift is visible instead of being swallowed as a generic warning.
        present_reserved = sorted(
            k
            for k in (
                "customer_id",
                "session_organisation",
                "session_primary_contact",
                "session_role_title",
                "session_date_of_intake",
                "session_completed_by",
                "instrument_id",
                "instrument_version",
                "assessment_type",
            )
            if k in field_values
        )
        logging.error(
            "event_persist_value_error table=event_sessions session_id=%s present_reserved=%s err=%s",
            intake_session_id,
            present_reserved,
            exc,
        )
    except Exception as exc:
        resp_body = ""
        if hasattr(exc, "response") and exc.response is not None:
            resp_body = f" resp={exc.response.text[:500]}"
        logging.warning(
            "event_persist_failed table=event_sessions err=%s%s", exc, resp_body
        )


def _persist_prism_pipeline_job(
    *,
    job_id: str,
    assessment_id: str,
    session_id: str,
) -> bool:
    """Insert an event_prism_pipeline_jobs row (queued). Returns True on success."""
    if not _supabase_env_present():
        return False
    try:
        from tools.ticketing import default_client

        client = default_client()
        client._backend.insert(
            "event_prism_pipeline_jobs",
            rows=[
                {
                    "job_id": job_id,
                    "assessment_id": assessment_id,
                    "session_id": session_id,
                    "status": "queued",
                }
            ],
        )
        return True
    except Exception as exc:
        logging.warning(
            "event_persist_failed table=event_prism_pipeline_jobs err=%s", exc
        )
        return False


def _persist_prism_package(
    *,
    job_id: str,
    assessment_id: str,
    package: Any,
    event_summary: Any = None,
) -> None:
    """Wrap pipeline_persister.persist_prism_package — log-and-continue."""
    if not _supabase_env_present():
        return
    try:
        from src.protocols.runtime.prism.api.pipeline_persister import (
            persist_prism_package,
            PipelinePersistError,
        )

        try:
            persist_prism_package(
                job_id=job_id,
                assessment_id=assessment_id,
                package=package,
                event_summary=event_summary,
            )
        except PipelinePersistError as exc:
            logging.warning("prism_persist_failed table=prism_reports err=%s", exc)
    except Exception as exc:
        logging.warning("prism_persist_failed table=prism_reports err=%s", exc)


def _persist_prequal(
    row: dict, *, method: str = "POST", prequal_ref: Optional[str] = None
) -> None:
    """Mirror prequal session writes to prequal_submissions.

    method='POST' upserts (merge-duplicates on prequal_id);
    method='PATCH' updates by prequal_id eq.<ref>. Best-effort.
    """
    if not _supabase_env_present():
        return
    try:
        from tools.ticketing import default_client

        client = default_client()
        # Map in-memory body shape → DDL columns. Unknown keys go into respondent_data.
        prequal_id = str(
            row.get("prequal_ref") or row.get("prequal_id") or prequal_ref or ""
        )
        if not prequal_id:
            logging.warning("prequal_persist_skipped reason=no_prequal_id")
            return
        payload: dict = {
            "prequal_id": prequal_id,
            "respondent_data": {
                k: v for k, v in row.items() if k not in ("prequal_ref", "prequal_id")
            },
        }
        # Stage / org_id are useful denormalized fields — keep inside respondent_data.
        if method == "POST":
            client._backend.upsert(
                "prequal_submissions",
                rows=[payload],
                on_conflict=["prequal_id"],
            )
        else:
            client._backend.update(
                "prequal_submissions",
                values={"respondent_data": payload["respondent_data"]},
                filters=[Filter("prequal_id", "eq", prequal_id)],
            )
    except Exception as exc:
        logging.warning("prequal_persist_failed table=prequal_submissions err=%s", exc)


def _persist_action_attribution(
    *,
    session_id: str,
    action_type: str,
    user_id: Optional[str],
    role: Optional[str] = None,
    metadata: Optional[dict] = None,
    correlation_id: Optional[str] = None,
) -> None:
    """Append a row to action_attribution_log via ActionAttributionLogger.

    Append-only at the DB level (DDL trigger). Best-effort at the app level.
    """
    adapter = _resolve_action_log_persistence()
    if adapter is None:
        return
    try:
        from src.protocols.runtime.event.intake.action_logger import ActionAttributionLogger

        logger_obj = ActionAttributionLogger(
            rbac_engine=None,  # unknown role → defaults to "unknown"
            persistence_adapter=adapter,
        )
        logger_obj.log_action(
            session_id=session_id,
            action_type=action_type,
            user_id=user_id,
            role=role,
            metadata=metadata or {},
            correlation_id=correlation_id,
        )
    except Exception as exc:
        logging.warning(
            "attribution_persist_failed table=action_attribution_log err=%s", exc
        )


def _resolve_event_r2_wrapper() -> Optional[_R2ClientWrapper]:
    """Build an R2Client wrapper from the existing 3026 raw client + bucket.

    Tests inject the raw boto-like client via ``app.state.event_r2_client`` and
    the bucket name via ``app.state.event_r2_bucket``; we wrap them to the
    shape ``runtime.storage.uploads.delete_object`` expects. Returns None
    when no client is configured.
    """
    raw_client, bucket = _resolve_event_r2_client()
    if raw_client is None:
        return None
    region = os.environ.get("R2_REGION") or "unset"
    return _R2ClientWrapper(bucket=bucket, region=region, s3=raw_client)


@app.post("/api/event/upload/confirm")
async def event_upload_confirm_endpoint(
    request: Request,
    principal: _Principal = Depends(require_scope("submit")),
):
    """POST /api/event/upload/confirm — practitioner-confirmed commit.

    Body (JSON):
        upload_id: str
        wq_session_id: str
        intake_form: eventIntakeForm
        fields_edited_count: int
        fields_accepted_as_extracted_count: int
        confirmed_by_practitioner: bool   # MUST be True

    Returns 200 with {submission_id, intake_session_id} on success.
    """
    org_id = _principal_org_id(principal)
    if not org_id:
        return JSONResponse(
            status_code=401, content={"error": "authentication required"}
        )

    actor_user_id: str = ""
    try:
        actor_user_id = getattr(request.state, "session_user_id", "") or ""
    except Exception:
        actor_user_id = ""
    if not actor_user_id:
        # Fall back to the principal-derived actor id so the audit trail is
        # never blank; key:<id>@<org> for API-key callers.
        actor_user_id = _principal_actor_id(principal)

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "invalid JSON body"})
    if not isinstance(body, dict):
        return JSONResponse(
            status_code=400, content={"error": "JSON body must be an object"}
        )

    # NEVER accept org_id from the body — auth-derived only. Reject loudly
    # if a client tries to supply one.
    if "org_id" in body and body["org_id"] != org_id:
        # Cross-org body claim → 403 + isolation_violation.
        try:
            from src.protocols.runtime.storage.uploads import emit_upload_event, UploadEventKind

            emit_upload_event(
                subsystem="event",
                kind=UploadEventKind.isolation_violation,
                org_id=org_id,
                payload={
                    "route": "/api/event/upload/confirm",
                    "attempted_org_id": str(body.get("org_id")),
                    "upload_id": str(body.get("upload_id", "")),
                },
            )
        except Exception:
            pass
        return JSONResponse(status_code=403, content={"error": "forbidden"})

    upload_id = str(body.get("upload_id", "")).strip()
    wq_session_id = str(body.get("wq_session_id", "")).strip()
    intake_form = body.get("intake_form")
    fields_edited_count = int(body.get("fields_edited_count", 0) or 0)
    fields_accepted_as_extracted_count = int(
        body.get("fields_accepted_as_extracted_count", 0) or 0
    )
    confirmed_by_practitioner = bool(body.get("confirmed_by_practitioner", False))

    if not upload_id or not wq_session_id:
        return JSONResponse(
            status_code=400,
            content={"error": "upload_id and wq_session_id are required"},
        )

    store = _resolve_event_intake_store()

    try:
        result = commit_uploaded_event(
            org_id=org_id,
            actor_user_id=actor_user_id,
            upload_id=upload_id,
            wq_session_id=wq_session_id,
            intake_form=intake_form if isinstance(intake_form, dict) else {},
            fields_edited_count=fields_edited_count,
            fields_accepted_as_extracted_count=fields_accepted_as_extracted_count,
            confirmed_by_practitioner=confirmed_by_practitioner,
            store=store,
        )
    except ConfirmationRequiredError:
        return JSONResponse(
            status_code=400,
            content={"error": "practitioner confirmation required"},
        )
    except IntakeFormShapeError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    # ---- WQ-UNI-3130: mirror confirmed event submission to event_sessions ----
    _persist_event_session_mirror(
        submission_id=result.submission_id,
        intake_session_id=result.intake_session_id,
        org_id=org_id,
        intake_form=intake_form if isinstance(intake_form, dict) else {},
    )

    # ---- WQ-UNI-3134: attribution log row for the event confirm event ----
    _persist_action_attribution(
        session_id=result.intake_session_id,
        action_type="session_finalized",
        user_id=actor_user_id,
        metadata={
            "submission_id": result.submission_id,
            "org_id": org_id,
            "fields_edited_count": fields_edited_count,
            "fields_accepted_as_extracted_count": fields_accepted_as_extracted_count,
            "source": "event_upload_confirm",
        },
    )

    # ---- PRISM pipeline: auto-generate decision package after commit ----
    prism_report = None
    try:
        from src.protocols.runtime.prism.api.prism_pipeline import PRISMPipeline
        from src.protocols.runtime.prism.api.types import eventSubmission as PRISMeventSubmission

        session_fields = (
            intake_form.get("session", {}) if isinstance(intake_form, dict) else {}
        )
        field_values: dict = {}
        if isinstance(intake_form, dict):
            from src.protocols.runtime.event.wire_shape import flatten_nested_field_values

            field_values = flatten_nested_field_values(
                {
                    "session": session_fields,
                    "domain_responses": intake_form.get("domains", []),
                    "diagnostic": intake_form.get("diagnostic", {}),
                }
            )

        prism_input = PRISMeventSubmission(
            session_id=result.intake_session_id,
            system_id=session_fields.get(
                "session_organisation", result.intake_session_id
            ),
            schema_id=session_fields.get("instrument_id", "event"),
            field_values=field_values,
            evidence_refs={},
        )
        pipeline = PRISMPipeline()
        package = pipeline.run_to_package(prism_input)

        # Build mode_render_blocks from the regulatory map so the
        # regulatory perspective has data regardless of generation mode.
        _mode_blocks: list[Any] = []
        try:
            from src.protocols.runtime.prism.regulatory_map_reader import read_regulatory_map
            from src.protocols.runtime.prism.regulatory_block_builder import build_regulatory_blocks

            _map_entries = read_regulatory_map()
            _mode_blocks = list(build_regulatory_blocks(package, _map_entries))
        except Exception:
            _mode_blocks = []

        # Persist to filesystem via ReportPersistence
        from src.protocols.runtime.prism.api.report_persistence import ReportPersistence
        from src.protocols.runtime.prism.schema import PrismReport, PrismMode
        import uuid as _uuid
        from datetime import datetime as _dt, timezone as _tz

        _persisted_report = PrismReport(
            report_id=str(_uuid.uuid4()),
            prism_mode=PrismMode.C_SUITE,
            source_submission_id=result.submission_id,
            generated_by_org_id=org_id,
            generated_at=_dt.now(_tz.utc).isoformat(),
            decision_package=package,
            mode_render_blocks=tuple(_mode_blocks),
        )
        ReportPersistence().write(_persisted_report)

        # ---- WQ-UNI-3131: persist PRISM package to Supabase prism_reports ----
        # Synchronously enqueue an event_prism_pipeline_jobs row so the
        # persister has a job_id to mark completed. Both calls are
        # log-and-continue.
        _job_id = str(_uuid.uuid4())
        if _persist_prism_pipeline_job(
            job_id=_job_id,
            assessment_id=result.intake_session_id,
            session_id=result.intake_session_id,
        ):
            _persist_prism_package(
                job_id=_job_id,
                assessment_id=result.intake_session_id,
                package=package,
                event_summary=None,
            )

        prism_report = {
            "package_id": package.package_id,
            "report_id": _persisted_report.report_id,
            "system_id": package.system_id,
            "overall_score": package.overall_score,
            "deployable": package.deployable,
            "generated_at": _persisted_report.generated_at,
            "gap_count": len(package.gaps),
            "remediation_count": len(package.remediation_actions),
        }
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "PRISM pipeline failed after event confirm — event result preserved."
        )

    response_body: dict = {
        "submission_id": result.submission_id,
        "intake_session_id": result.intake_session_id,
    }
    if prism_report is not None:
        response_body["prism_report"] = prism_report

    # SEC-009: Apply RFC 8594 deprecation headers to legacy event confirm route.
    dep_headers = get_deprecation_headers(
        legacy_path="/api/event/upload/confirm",
        canonical_path="/v1/admissibility/event",
    )
    if dep_headers.get("_phase") == 3:
        return RedirectResponse(url="/v1/admissibility/event", status_code=308)
    response = JSONResponse(status_code=200, content=response_body)
    for key, value in dep_headers.items():
        if not key.startswith("_"):
            response.headers[key] = value
    return response


@app.get("/api/event/sessions", dependencies=[Depends(require_scope("submit"))])
async def event_list_sessions_endpoint(
    request: Request,
    principal: _Principal = Depends(require_scope("submit")),
):
    """GET /api/event/sessions — list all confirmed event submissions for this org."""
    store = _resolve_event_intake_store()
    submission_ids = store.list_submissions()
    sessions = []
    for sid in submission_ids:
        try:
            sub = store.load_submission(sid)
            data = sub.data if isinstance(sub.data, dict) else {}
            session_fields = data.get("session", {}) if isinstance(data, dict) else {}
            sessions.append(
                {
                    "session_id": sub.submission_id,
                    "instrument_id": session_fields.get("instrument_id", sub.schema_id),
                    "domains": [
                        d.get("domain")
                        for d in data.get("domains", [])
                        if isinstance(d, dict)
                    ],
                    "started_at": sub.submitted_at,
                    "completed_at": sub.submitted_at,
                    "submission_id": sub.submission_id,
                    "status": "submitted",
                    "field_values": session_fields,
                }
            )
        except Exception:
            continue
    return JSONResponse(status_code=200, content={"sessions": sessions})


@app.get(
    "/api/event/sessions/{submission_id}",
    dependencies=[Depends(require_scope("submit"))],
)
async def event_session_detail_endpoint(
    submission_id: str,
    principal: _Principal = Depends(require_scope("submit")),
):
    """GET /api/event/sessions/{submission_id} — full submission data for one session."""
    store = _resolve_event_intake_store()
    try:
        sub = store.load_submission(submission_id)
    except KeyError:
        return JSONResponse(status_code=404, content={"error": "session not found"})
    data = sub.data if isinstance(sub.data, dict) else {}
    session_fields = data.get("session", {}) if isinstance(data, dict) else {}
    return JSONResponse(
        status_code=200,
        content={
            "session_id": sub.submission_id,
            "submission_id": sub.submission_id,
            "submitted_at": sub.submitted_at,
            "schema_id": sub.schema_id,
            "status": "submitted",
            "field_values": session_fields,
            "intake_form": data,
        },
    )


@app.delete(
    "/api/event/sessions/{submission_id}",
    dependencies=[Depends(require_scope("submit"))],
)
async def event_delete_session_endpoint(
    submission_id: str,
    principal: _Principal = Depends(require_scope("submit")),
):
    """DELETE /api/event/sessions/{submission_id} — remove a submitted event session and its PRISM report."""
    store = _resolve_event_intake_store()
    deleted = store.delete_submission(submission_id)
    if not deleted:
        return JSONResponse(status_code=404, content={"error": "session not found"})
    # Also remove associated PRISM report file if present
    try:
        from src.protocols.runtime.prism.api.report_persistence import ReportPersistence
        import json as _json

        rp = ReportPersistence()
        if rp.base_dir.exists():
            for fpath in rp.base_dir.glob("*.json"):
                if fpath.name.startswith("."):
                    continue
                try:
                    data = _json.loads(fpath.read_text(encoding="utf-8"))
                    if data.get("source_submission_id") == submission_id:
                        fpath.unlink(missing_ok=True)
                except Exception:
                    pass
    except Exception:
        pass
    return JSONResponse(status_code=204, content=None)


@app.post("/api/prism/reports", dependencies=[Depends(require_scope("submit"))])
async def prism_report_create_endpoint(
    request: Request,
    principal: _Principal = Depends(require_scope("submit")),
):
    """POST /api/prism/reports — re-evaluate (generate new PRISM report for an event submission).

    Used by the dashboard "Re-evaluate" button. event submission data is loaded
    from the local eventSubmissionStore (the source of truth for upload-path
    sessions). Runs the PRISM pipeline and persists the new report.
    """
    org_id = _principal_org_id(principal)
    if not org_id:
        return JSONResponse(
            status_code=401, content={"error": "authentication required"}
        )

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "invalid JSON body"})
    if not isinstance(body, dict):
        return JSONResponse(
            status_code=400, content={"error": "JSON body must be an object"}
        )

    submission_id = str(body.get("submission_id", "")).strip()
    if not submission_id:
        return JSONResponse(
            status_code=400, content={"error": "submission_id is required"}
        )

    store = _resolve_event_intake_store()
    try:
        sub = store.load_submission(submission_id)
    except KeyError:
        return JSONResponse(
            status_code=404,
            content={
                "code": "ERR_event_SUBMISSION_NOT_FOUND",
                "message": f"No event submission found for submission_id={submission_id!r}",
                "retryable": False,
                "context": {"submission_id": submission_id},
            },
        )

    # Reconstruct field_values from stored intake form (same pattern as confirm handler)
    data = sub.data if isinstance(sub.data, dict) else {}
    session_fields = data.get("session", {}) if isinstance(data, dict) else {}
    field_values: dict = {}
    field_values.update(session_fields)
    for dr in data.get("domains", []):
        if isinstance(dr, dict):
            field_values.update(dr.get("question_answers", {}))
            for k in ("risk_signal", "session_notes", "domain"):
                if k in dr:
                    field_values[f"{dr.get('domain', '')}_{k}"] = dr[k]
    diag = data.get("diagnostic", {})
    if isinstance(diag, dict):
        field_values.update({k: v for k, v in diag.items() if not isinstance(v, list)})

    # Run PRISM pipeline (same pattern as confirm handler lines 6567-6622)
    from src.protocols.runtime.prism.api.prism_pipeline import PRISMPipeline
    from src.protocols.runtime.prism.api.types import eventSubmission as PRISMeventSubmission

    prism_input = PRISMeventSubmission(
        session_id=submission_id,
        system_id=session_fields.get("session_organisation", submission_id),
        schema_id=session_fields.get("instrument_id", "event"),
        field_values=field_values,
        evidence_refs={},
    )
    pipeline = PRISMPipeline()
    package = pipeline.run_to_package(prism_input)

    # Build mode_render_blocks
    _mode_blocks: list[Any] = []
    try:
        from src.protocols.runtime.prism.regulatory_map_reader import read_regulatory_map
        from src.protocols.runtime.prism.regulatory_block_builder import build_regulatory_blocks

        _map_entries = read_regulatory_map()
        _mode_blocks = list(build_regulatory_blocks(package, _map_entries))
    except Exception:
        _mode_blocks = []

    # Persist to filesystem
    from src.protocols.runtime.prism.api.report_persistence import ReportPersistence
    from src.protocols.runtime.prism.schema import PrismReport, PrismMode
    import uuid as _uuid
    from datetime import datetime as _dt, timezone as _tz

    _raw_mode = body.get("prism_mode", "c_suite")
    if _raw_mode not in ("c_suite", "auditor", "regulatory"):
        _raw_mode = "c_suite"
    _resolved_mode = PrismMode(_raw_mode)
    _persisted_report = PrismReport(
        report_id=str(_uuid.uuid4()),
        prism_mode=_resolved_mode,
        source_submission_id=submission_id,
        generated_by_org_id=org_id,
        generated_at=_dt.now(_tz.utc).isoformat(),
        decision_package=package,
        mode_render_blocks=tuple(_mode_blocks),
    )
    ReportPersistence().write(_persisted_report)

    return JSONResponse(status_code=200, content=_persisted_report.to_dict())


@app.get(
    "/api/prism/reports/by-session/{submission_id}",
    dependencies=[Depends(require_scope("submit"))],
)
async def prism_report_by_session_endpoint(
    submission_id: str,
    principal: _Principal = Depends(require_scope("submit")),
):
    """GET /api/prism/reports/by-session/{submission_id} — fetch PRISM report by event submission ID."""
    from src.protocols.runtime.prism.api.report_persistence import ReportPersistence
    import os, json as _json

    persistence = ReportPersistence()
    reports_dir = os.path.join("runtime_state", "prism", "reports")
    if not os.path.isdir(reports_dir):
        return JSONResponse(status_code=404, content={"error": "no reports found"})

    for fname in os.listdir(reports_dir):
        if not fname.endswith(".json"):
            continue
        report_id = fname[:-5]
        try:
            report = persistence.read(report_id)
        except Exception:
            continue
        if report is None or report.source_submission_id != submission_id:
            continue
        return JSONResponse(status_code=200, content=report.to_dict())

    return JSONResponse(
        status_code=404, content={"error": "report not found for submission"}
    )


@app.post("/api/event/upload/discard")
async def event_upload_discard_endpoint(
    request: Request,
    principal: _Principal = Depends(require_scope("submit")),
):
    """POST /api/event/upload/discard — practitioner discard.

    Body (JSON):
        upload_id: str
        wq_session_id: str
        object_key: str
        reason: 'practitioner_discarded' | 'parse_failed' | 'retention_expired'

    Cross-org access → 403 (route-level surface; see file-header note re
    design §8 generic-500 oracle suppression).
    """
    org_id = _principal_org_id(principal)
    if not org_id:
        return JSONResponse(
            status_code=401, content={"error": "authentication required"}
        )

    actor_user_id: str = ""
    try:
        actor_user_id = getattr(request.state, "session_user_id", "") or ""
    except Exception:
        actor_user_id = ""
    if not actor_user_id:
        actor_user_id = _principal_actor_id(principal)

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "invalid JSON body"})
    if not isinstance(body, dict):
        return JSONResponse(
            status_code=400, content={"error": "JSON body must be an object"}
        )

    if "org_id" in body and body["org_id"] != org_id:
        try:
            from src.protocols.runtime.storage.uploads import emit_upload_event, UploadEventKind

            emit_upload_event(
                subsystem="event",
                kind=UploadEventKind.isolation_violation,
                org_id=org_id,
                payload={
                    "route": "/api/event/upload/discard",
                    "attempted_org_id": str(body.get("org_id")),
                    "upload_id": str(body.get("upload_id", "")),
                },
            )
        except Exception:
            pass
        return JSONResponse(status_code=403, content={"error": "forbidden"})

    upload_id = str(body.get("upload_id", "")).strip()
    wq_session_id = str(body.get("wq_session_id", "")).strip()
    object_key = str(body.get("object_key", "")).strip()
    reason = str(body.get("reason", "practitioner_discarded")).strip()

    if not upload_id or not wq_session_id or not object_key:
        return JSONResponse(
            status_code=400,
            content={"error": "upload_id, wq_session_id, and object_key are required"},
        )
    if reason not in ("practitioner_discarded", "parse_failed", "retention_expired"):
        return JSONResponse(status_code=400, content={"error": "invalid reason"})

    r2_wrapper = _resolve_event_r2_wrapper()
    if r2_wrapper is None:
        return JSONResponse(status_code=500, content={"error": "server error"})

    try:
        discard_uploaded_event(
            org_id=org_id,
            actor_user_id=actor_user_id,
            upload_id=upload_id,
            wq_session_id=wq_session_id,
            object_key=object_key,
            reason=reason,  # type: ignore[arg-type]
            r2_client=r2_wrapper,
        )
    except _UploadsIsolationViolation:
        # Cross-org delete attempt — 3030 already emitted isolation_violation
        # before raising. Map to 403 per route-level surface convention.
        return JSONResponse(status_code=403, content={"error": "forbidden"})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    return JSONResponse(status_code=200, content={"discarded": True})


# ---------------------------------------------------------------------------
# WQ-UNI-3105 — Prequal session endpoints (in-memory store)
# ---------------------------------------------------------------------------

_prequal_sessions: dict = {}
_prequal_lock = threading.Lock()


class PrequalSessionBody(BaseModel):
    prequal_ref: str
    stage: str
    stage1: dict
    stage2: dict | None = None
    org_id: str | None = None


@app.post("/api/prequal/sessions")
async def prequal_create_session(body: PrequalSessionBody):
    """POST /api/prequal/sessions — create a new prequal session."""
    with _prequal_lock:
        _prequal_sessions[body.prequal_ref] = body.dict()
        snapshot = dict(_prequal_sessions[body.prequal_ref])
    # WQ-UNI-3133: mirror to Supabase prequal_submissions (UPSERT on prequal_id).
    _persist_prequal(snapshot)
    # WQ-UNI-3134: attribution row for prequal create.
    _persist_action_attribution(
        session_id=body.prequal_ref,
        action_type="evaluation_run",
        user_id=None,
        metadata={
            "source": "prequal_create_session",
            "stage": body.stage,
            "org_id": body.org_id,
        },
    )
    return JSONResponse(status_code=201, content=snapshot)


@app.get("/api/prequal/sessions")
async def prequal_list_sessions(org_id: str | None = Query(default=None)):
    """GET /api/prequal/sessions — list prequal sessions, scoped by org_id.

    WQ-UNI-3105 F3: when org_id is provided and is not the all-orgs sentinel
    (``__all__``), only sessions whose stored org_id matches are returned.
    Super-admin callers pass ``__all__`` and receive every session.
    """
    with _prequal_lock:
        sessions = list(_prequal_sessions.values())
    if org_id is not None and org_id != "__all__":
        sessions = [s for s in sessions if s.get("org_id") == org_id]
    return JSONResponse(status_code=200, content={"sessions": sessions})


@app.get("/api/prequal/sessions/{prequal_ref}")
async def prequal_get_session(prequal_ref: str):
    """GET /api/prequal/sessions/{prequal_ref} — get a prequal session by ref."""
    with _prequal_lock:
        session = _prequal_sessions.get(prequal_ref)
    if session is None:
        return JSONResponse(status_code=404, content={"error": "session not found"})
    return JSONResponse(status_code=200, content=session)


@app.patch("/api/prequal/sessions/{prequal_ref}")
async def prequal_update_session(prequal_ref: str, request: Request):
    """PATCH /api/prequal/sessions/{prequal_ref} — update stage/answers."""
    with _prequal_lock:
        if prequal_ref not in _prequal_sessions:
            return JSONResponse(status_code=404, content={"error": "session not found"})
        body = await request.json()
        _prequal_sessions[prequal_ref].update(body)
        updated = dict(_prequal_sessions[prequal_ref])
    # WQ-UNI-3133: mirror update to Supabase (PATCH by prequal_id).
    _persist_prequal(updated, method="PATCH", prequal_ref=prequal_ref)
    return JSONResponse(status_code=200, content=updated)


# ---------------------------------------------------------------------------
# WQ-UNI-3207 — Agent Decommissioning Ceremony
# ---------------------------------------------------------------------------
_DECOMMISSION_STORE = _CeremonyStore()


@app.post("/api/decommission/{agent_id}")
async def decommission_agent(agent_id: str, org_id: str = Header(alias="X-Org-ID")):
    """Trigger full 5-phase sunset ceremony for agent_id."""
    try:
        record = _execute_ceremony(agent_id, org_id, store=_DECOMMISSION_STORE)
        status_code = (
            202
            if record.status.value
            in ("pending", "credentials_revoking", "access_removing")
            else 200
        )
        return JSONResponse(status_code=status_code, content=record.to_dict())
    except Exception as exc:
        return JSONResponse(
            status_code=500, content={"error": str(exc), "agent_id": agent_id}
        )


@app.get("/api/decommission/{agent_id}/status")
async def decommission_status(agent_id: str, org_id: str = Header(alias="X-Org-ID")):
    """Get ceremony status for agent_id."""
    records = _DECOMMISSION_STORE.list_by_agent(agent_id)
    if not records:
        return JSONResponse(
            status_code=404,
            content={"error": "no ceremony found", "agent_id": agent_id},
        )
    latest = records[-1]
    return JSONResponse(status_code=200, content=latest.to_dict())


@app.get("/api/decommission/ceremonies")
async def decommission_list(limit: int = 20, org_id: str = Header(alias="X-Org-ID")):
    """List recent ceremonies."""
    all_records = _DECOMMISSION_STORE._load_all()
    sorted_records = sorted(all_records, key=lambda r: r.created_at, reverse=True)[
        :limit
    ]
    return JSONResponse(status_code=200, content=[r.to_dict() for r in sorted_records])


# ---------------------------------------------------------------------------
# WQ-368 — API Versioning & Backward Compatibility
# ---------------------------------------------------------------------------
# Import the v1 router and versioning middleware.  The v1 router exposes
# /v1/<path> aliases for every major client-facing endpoint group.
# V1VersionMiddleware intercepts legacy (unversioned) paths and issues a 307
# redirect to the canonical /v1/ path, and wraps /v1/* JSON responses in
# {"api_version": "v1", "data": <payload>}.
#
# /healthz is infrastructure — it is never versioned, wrapped, or redirected.
# ---------------------------------------------------------------------------
from tools.mcp.server.versioning import v1_router, V1VersionMiddleware  # noqa: E402

# Register /v1/* mirrored endpoints — delegates to the same handler functions
# already wired on `app` above.  Each registration re-uses the original
# function object so no logic is duplicated.
#
# Pattern: v1_router.<method>("/api/<path>")(original_handler_fn)
# This makes all /v1/api/* paths available without copying implementation.

# --- metrics ---
v1_router.get("/api/metrics")(get_metrics)
v1_router.get("/api/metrics/events")(get_system_events)

# --- trust ---
v1_router.get("/api/trust/public-key")(get_public_key)

# --- overrides ---
v1_router.post("/api/overrides")(create_override)
v1_router.get("/api/overrides/pending")(list_pending_overrides)
v1_router.get("/api/overrides/{override_id}")(get_overrides_for_workflow)
v1_router.post("/api/overrides/{override_id}/approve")(approve_override)
v1_router.post("/api/overrides/{override_id}/reject")(reject_override)

# --- governance ---
v1_router.get("/api/governance/activity")(get_governance_activity)
v1_router.get("/api/governance/predictive-alerts")(get_predictive_alerts)

# --- demo seeding ---
v1_router.post("/api/demo/simulate-blocked-action")(simulate_blocked_action)
v1_router.post("/api/demo/reset")(demo_reset)

# --- audit bundle ---
v1_router.post("/api/audit/export-bundle")(export_audit_bundle_endpoint)

# --- compliance ---
v1_router.get("/api/compliance/eu-ai-act")(get_eu_ai_act_alignment)
v1_router.get("/api/compliance/eu-ai-act/export")(export_compliance_report)
v1_router.get("/api/compliance/sla-metrics")(get_sla_metrics)

# --- coverage ---
v1_router.get("/api/coverage/{framework}")(get_coverage_snapshot)
v1_router.get("/api/coverage/{framework}/{control_id}")(get_control_details)
v1_router.get("/api/coverage/{framework}/{control_id}/history")(
    get_control_event_history
)
v1_router.post("/api/coverage/sync")(sync_coverage)
v1_router.get("/api/coverage/snapshots/{framework}")(list_snapshots)
v1_router.get("/api/coverage/export/{framework}")(export_coverage)
v1_router.get("/api/coverage/dashboard")(get_coverage_dashboard)

# --- events export ---
v1_router.get("/api/events/export")(export_events)

# --- decision replay ---
v1_router.post("/api/decision/{decision_id}/replay")(replay_decision)
v1_router.get("/api/decision/{decision_id}/replay")(get_replay_results)

# --- roles & users ---
v1_router.get("/api/roles")(list_roles)
v1_router.post("/api/roles/assign")(assign_role)
v1_router.post("/api/roles/unassign")(unassign_role)
v1_router.get("/api/users")(list_users)

# --- regulator proof ---
v1_router.get("/regulator/proof/{decision_id}")(get_regulator_proof)
v1_router.get("/regulator/proof/{decision_id}/verify")(verify_regulator_proof)
v1_router.get("/regulator/proof/{decision_id}/export")(export_regulator_proof)

# --- agents / sessions / state / monitor ---
v1_router.get("/agents")(list_agents)
v1_router.patch("/agents/{agent_id}")(update_agent)
v1_router.delete("/agents/{agent_id}")(delete_agent)
v1_router.get("/sessions")(list_sessions)
v1_router.get("/state")(get_state)
v1_router.get("/monitor")(get_monitor)

# --- decommission (WQ-UNI-3207) ---
v1_router.post("/api/decommission/{agent_id}")(decommission_agent)
v1_router.get("/api/decommission/{agent_id}/status")(decommission_status)
v1_router.get("/api/decommission/ceremonies")(decommission_list)

# Snapshot and decision snapshot routes (WQ-267) — exposed on v1 as well so
# legacy /api/snapshot/* callers redirected by V1VersionMiddleware resolve here.
v1_router.get("/api/snapshot/{snapshot_id}")(get_snapshot)
v1_router.get("/api/decision/{decision_id}/snapshot")(get_snapshot_for_decision)
v1_router.get("/api/decision/{decision_id}/full-chain")(get_decision_full_chain)

app.include_router(v1_router)
app.add_middleware(V1VersionMiddleware)


@app.get("/{full_path:path}", response_class=HTMLResponse)
def spa_fallback(full_path: str):
    dist_index = REPO_ROOT / "ui" / "dist" / "index.html"
    if dist_index.exists():
        return FileResponse(dist_index)
    raise HTTPException(status_code=404)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server.main:app", host="127.0.0.1", port=8010, reload=True)
