"""
runtime/api/__init__.py -- WQ-UNI-220

Public API surface for OBEXGATE governance execution and query.

Service Boundary: Dashboard API (WQ-UNI-3505 REQ-3505-005)
Owns the read-optimized query surface for the governance dashboard
(/api/v1/dashboard/, /api/system/). Dashboard endpoints are GET-only
with SWR caching. The enforcement API (/v1/submissions, /v1/artifacts/export)
is the write path. Cross-cutting concerns (auth, RBAC, rate limiting,
audit sink) are owned by this module's middleware chain and apply
uniformly across all five services.

Five Service Boundaries (WQ-UNI-3505):
  Discovery   -- runtime/discovery/       (scan lifecycle, preflight, export)
  Evidence    -- runtime/api/artifacts.py + runtime/audit/evidence_rest.py
  Receipts    -- runtime/audit/            (ImmutableEventLog, access_log)
  Compliance  -- runtime/compliance/aku_oku/ + artifacts.py compliance_report
  Dashboard   -- dashboard/src/lib/dashboard-api.ts + this module

Cross-Cutting Concerns:
  Auth        -- API key + JWT (runtime/api/auth.py)
  RBAC        -- role hierarchy user/manager/admin (runtime/api/__init__.py:344)
  Rate Limit  -- per-tier sliding window (runtime/rate_limit/limiter.py)
  Audit Sink  -- ImmutableEventLog (every mutation emits before returning)

Exposes:
- APIApp: main application class with middleware
- auth_middleware: API key + JWT authentication
- rbac_middleware: per-operation role requirement check
- tier_middleware: tier validation; rate limit + operation gating
- rate_limit_middleware: sliding window; uses RateLimiter

Design decisions:
- Stateless HTTP wrapper; all governance state owned by runtime
- Middleware chain: auth -> tier -> rate_limit -> rbac -> handler
- ImmutableEventLog is the only audit sink; every mutation emits before returning
- Error responses always use ErrorSchema.to_dict() shape; no ad-hoc error dicts
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional
from functools import wraps

from src.protocols.runtime.api.auth import CallerContext, get_caller_context
from src.protocols.runtime.api.errors import (
    APIError,
    EnforcementDeniedError,
    InsufficientRoleError,
    InvalidTokenError,
    MissingAPIKeyError,
    RateLimitExceededError,
    TierInsufficientError,
    map_exception_to_response,
)
from src.protocols.runtime.api.submissions import SubmissionRequest
from src.protocols.runtime.api.niti import (
    AssessmentTriggerRequest,
    ScannerDeployRequest,
    SessionCreateRequest,
    SessionUpdateRequest,
    handle_create_session,
    handle_get_session,
    handle_update_session,
    handle_submit_session,
    handle_deploy_scanner,
    handle_scanner_status,
    handle_scanner_results,
    handle_retract_scanner,
    handle_trigger_assessment,
    handle_get_assessment,
    handle_health,
)
from src.protocols.runtime.rate_limit.limiter import RateLimiter
from src.protocols.runtime.rate_limit.schema import RateLimitOutcome, WindowConfig

from src.protocols.runtime.authorization import (
    ActionAuthorizer,
    AuthorizationAction,
    AuthorizationError,
    AuthorizationRole,
    PermissionRule,
)
from src.protocols.runtime.authorization.default_permissions import default_permission_rules
from src.protocols.runtime.authorization.integrity_engine import AuthorizationIntegrityEngine
from src.protocols.runtime.authorization.log import AuthorizationLog


# String role name → AuthorizationRole enum
_ROLE_MAP: dict[str, AuthorizationRole] = {
    "user": AuthorizationRole.USER,
    "manager": AuthorizationRole.MANAGER,
    "admin": AuthorizationRole.ADMIN,
}

# Handler name → AuthorizationAction mapping
_HANDLER_ACTIONS: dict[str, AuthorizationAction] = {
    "submit": AuthorizationAction.SUBMIT_EVF,
    "status": AuthorizationAction.VIEW_STATUS,
    "violations": AuthorizationAction.VIEW_VIOLATIONS,
    "artifacts": AuthorizationAction.EXPORT_ARTIFACTS,
    "audit_log": AuthorizationAction.VIEW_AUDIT_LOG,
    # WQ-UNI-486: Niti-facing API surface — all operations use SUBMIT_EVF
    "niti_api": AuthorizationAction.SUBMIT_EVF,
}


# ---------------------------------------------------------------------------
# Tier configuration
# ---------------------------------------------------------------------------

# Tier to rate limit mapping (per API design §Rate Limiting Contract)
_TIER_RATE_LIMITS = {
    "tier_1": {
        "key_requests_per_min": 1000,
        "ip_requests_per_min": 2000,
    },
    "tier_2": {
        "key_requests_per_min": 100,
        "ip_requests_per_min": 200,
    },
    "tier_3": {
        "key_requests_per_min": 10,
        "ip_requests_per_min": 20,
    },
    "sandbox": {
        "key_requests_per_min": 10000,
        "ip_requests_per_min": 20000,
    },
}

# Tier to allowed operations mapping
_TIER_OPERATIONS = {
    "tier_3": frozenset({"submit", "status"}),
    # tier_1, tier_2, sandbox: all operations allowed
}


# ---------------------------------------------------------------------------
# Role configuration
# ---------------------------------------------------------------------------

# Operation to minimum role mapping
_OPERATION_ROLES = {
    "submit": "user",
    "status": "user",
    "violations": "manager",
    "artifacts": "manager",
    "audit_log": "manager",
    # WQ-UNI-486: Niti endpoints require admin role (Niti key has admin)
    "niti_api": "admin",
}


def _role_hierarchy() -> dict[str, int]:
    """
    Return role hierarchy for comparison.
    Higher number = more privileged.
    """
    return {
        "user": 1,
        "manager": 3,
        "admin": 5,
    }


def _has_sufficient_role(
    caller_roles: tuple[str, ...],
    required_role: str,
) -> bool:
    """Check if caller has sufficient role (or higher)."""
    hierarchy = _role_hierarchy()
    required_level = hierarchy.get(required_role, 0)
    for role in caller_roles:
        if hierarchy.get(role, 0) >= required_level:
            return True
    return False


# ---------------------------------------------------------------------------
# Middleware helpers
# ---------------------------------------------------------------------------

@dataclass
class MiddlewareResult:
    """Result from a middleware chain step."""
    handled: bool
    response: Optional[tuple[dict, int]] = None  # (body, status_code)


def _run_middleware_chain(
    ctx: CallerContext,
    operation: str,
    rate_limiter: Optional[RateLimiter],
    caller_ip: Optional[str],
) -> MiddlewareResult:
    """
    Run the middleware chain: auth -> tier -> rate_limit -> rbac.

    Returns MiddlewareResult with handled=True if any middleware rejected the request.
    """
    # Tier validation
    tier_ops = _TIER_OPERATIONS.get(ctx.tier)
    if tier_ops is not None and operation not in tier_ops:
        raise TierInsufficientError(
            required_tier="tier_1 or tier_2",
            actual_tier=ctx.tier,
        )

    # Rate limiting
    if rate_limiter is not None:
        tier_limits = _TIER_RATE_LIMITS.get(ctx.tier, _TIER_RATE_LIMITS["tier_3"])
        key_limit = tier_limits["key_requests_per_min"]

        # Use evaluate (non-raising) path
        decision = rate_limiter.evaluate(
            caller_key=ctx.caller_key,
            caller_ip=caller_ip,
        )

        if decision.outcome != RateLimitOutcome.ALLOWED:
            raise RateLimitExceededError(
                retry_after_seconds=int(decision.window_seconds),
                limit=decision.limit,
                remaining=max(0, decision.limit - decision.count),
            )

    return MiddlewareResult(handled=False)


# ---------------------------------------------------------------------------
# APIApp
# ---------------------------------------------------------------------------

class APIApp:
    """
    Public API application.

    Provides middleware and route handlers for the OBEXGATE governance API.

    Constructor args:
        event_log      -- ImmutableEventLog instance for audit emission
        rate_limiter   -- RateLimiter instance (optional; creates default if None)
        auth_engine    -- AuthorizationIntegrityEngine instance (optional; falls back to flat hierarchy)

    Usage:
        app = APIApp(event_log=event_log)
        app.add_route("POST", "/v1/submissions", handle_submit)
        app.add_route("GET", "/v1/submissions/{id}/status", handle_status)
        ...
    """

    def __init__(
        self,
        event_log=None,
        rate_limiter: Optional[RateLimiter] = None,
        auth_engine: Optional[AuthorizationIntegrityEngine] = None,
    ) -> None:
        self._event_log = event_log
        self._rate_limiter = rate_limiter
        self._auth_engine = auth_engine
        self._routes: dict[tuple[str, str], Callable] = {}

        # Create default rate limiter if none provided
        if self._rate_limiter is None:
            self._rate_limiter = RateLimiter(
                key_config=WindowConfig(
                    window_seconds=60.0,
                    max_requests=1000,
                    burst_threshold=800,
                    block_threshold=1000,
                ),
                ip_config=WindowConfig(
                    window_seconds=60.0,
                    max_requests=2000,
                    burst_threshold=1600,
                    block_threshold=2000,
                ),
            )

        # WQ-UNI-486: Auto-register Niti-facing API routes
        self.register_niti_routes()

    def add_route(self, method: str, path: str, handler: Callable) -> None:
        """Register a route handler."""
        self._routes[(method.upper(), path)] = handler

    def register_niti_routes(self) -> None:
        """Register all WQ-UNI-486 Niti-facing API routes.

        11 endpoints under /api/v1/niti/ namespace.
        """
        from src.protocols.runtime.api import niti as _niti

        self.add_route("POST", "/api/v1/niti/sessions", _niti.handle_create_session)
        self.add_route("GET", "/api/v1/niti/sessions/{session_id}", _niti.handle_get_session)
        self.add_route("PUT", "/api/v1/niti/sessions/{session_id}", _niti.handle_update_session)
        self.add_route("POST", "/api/v1/niti/sessions/{session_id}/submit", _niti.handle_submit_session)
        self.add_route("POST", "/api/v1/niti/scanner/deploy", _niti.handle_deploy_scanner)
        self.add_route("GET", "/api/v1/niti/scanner/{deployment_id}/status", _niti.handle_scanner_status)
        self.add_route("GET", "/api/v1/niti/scanner/{deployment_id}/results", _niti.handle_scanner_results)
        self.add_route("POST", "/api/v1/niti/scanner/{deployment_id}/retract", _niti.handle_retract_scanner)
        self.add_route("POST", "/api/v1/niti/assessments", _niti.handle_trigger_assessment)
        self.add_route("GET", "/api/v1/niti/assessments/{assessment_id}", _niti.handle_get_assessment)
        self.add_route("GET", "/api/v1/niti/health", _niti.handle_health)

    def _get_handler(self, method: str, path: str) -> Optional[Callable]:
        """Get handler for method + path.

        First tries exact match. If not found, tries template-based
        matching against all registered routes for this method.
        """
        # Exact match first
        handler = self._routes.get((method.upper(), path))
        if handler is not None:
            return handler

        # Template-based match
        for (m, p), h in self._routes.items():
            if m == method.upper():
                params = self._extract_path_params(path, p)
                if params is not None:
                    return h
        return None

    def _extract_path_params(self, path: str, template: str) -> dict[str, str] | None:
        """Extract path parameters from path given a template.

        Returns dict of param_name -> value if the path matches the template,
        or None if it does not match.
        """
        path_parts = path.strip("/").split("/")
        template_parts = template.strip("/").split("/")

        if len(path_parts) != len(template_parts):
            return None

        params: dict[str, str] = {}
        for path_part, template_part in zip(path_parts, template_parts):
            if template_part.startswith("{"):
                param_name = template_part[1:-1]
                params[param_name] = path_part
            elif template_part != path_part:
                return None
        return params

    def _run_middleware(
        self,
        ctx: CallerContext,
        operation: str,
        caller_ip: Optional[str],
    ) -> None:
        """
        Run middleware chain, raising APIError on rejection.
        """
        _run_middleware_chain(
            ctx=ctx,
            operation=operation,
            rate_limiter=self._rate_limiter,
            caller_ip=caller_ip,
        )

    def _check_rbac(self, ctx: CallerContext, operation: str) -> None:
        """Check RBAC for operation using governance engine or flat fallback."""
        if self._auth_engine is not None:
            action = _HANDLER_ACTIONS.get(operation)
            if action is None:
                raise InsufficientRoleError(
                    required_role="unknown",
                    actual_roles=ctx.roles,
                )
            # Map string roles to AuthorizationRole enum values
            auth_roles = []
            for r in ctx.roles:
                mapped = _ROLE_MAP.get(r)
                if mapped is not None:
                    auth_roles.append(mapped)
            if not auth_roles:
                raise InsufficientRoleError(
                    required_role="user",
                    actual_roles=ctx.roles,
                )
            try:
                self._auth_engine.enforce_action(
                    actor_id=ctx.caller_key,
                    action=action,
                    actor_roles=auth_roles,
                )
            except AuthorizationError as e:
                raise InsufficientRoleError(
                    required_role=str(e.decision.action.value),
                    actual_roles=ctx.roles,
                )
        else:
            # Flat hierarchy fallback (backward compat)
            required_role = _OPERATION_ROLES.get(operation, "user")
            if not _has_sufficient_role(ctx.roles, required_role):
                raise InsufficientRoleError(
                    required_role=required_role,
                    actual_roles=ctx.roles,
                )

    def _run_enforcement(
        self,
        ctx: CallerContext,
        operation: str,
        body: Optional[dict],
        handler_closure: Callable[[], Any],
    ) -> Any:
        """WQ-ARCH-05: OBEXGATE enforcement interceptor (governed routes only).

        Inserted after RBAC, before handler dispatch. A route is *governed* iff
        its body carries the 11 required PilotInputRow fields (Option A: the
        body already supplies the governance row). Non-governed requests pass
        through untouched — ``handler_closure`` runs exactly once with no
        behavior change.

        For governed requests, builds a PilotInputRow dict from the body
        (decision_point ← operation, actor/org ← ctx) and routes the handler
        through ``inline_gate.enforce`` so the handler runs exactly once iff the
        decision permits. On deny, converts ``ActionDenied`` to
        ``EnforcementDeniedError`` (403) — the handler never ran.
        """
        from src.protocols.runtime.pilot.contract import _ALLOWED_KEYS, _REQUIRED
        from src.protocols.runtime.pilot.inline_gate import ActionDenied, enforce

        body = body or {}
        # Governed-route gating: applies only when the body carries a governance row.
        if not all(body.get(f) not in (None, "") for f in _REQUIRED):
            return handler_closure()

        # Carry every governance field the body supplies (required + optional);
        # parse_input_row rejects unknown keys, so filter to the allowed contract.
        row = {f: body[f] for f in _ALLOWED_KEYS if f in body}
        # ctx + operation override caller-supplied identity/decision-point fields.
        row["actor"] = ctx.caller_key
        row["org"] = ctx.org_id
        row["decision_point"] = operation

        try:
            gate_result = enforce(row, handler_closure)
        except ActionDenied as denied:
            receipt = denied.receipt
            raise EnforcementDeniedError(
                enforcement_state=denied.enforcement_state,
                reason=denied.reason,
                receipt_id=receipt.receipt_id if receipt is not None else None,
                evidence_hash=receipt.evidence_hash if receipt is not None else None,
            ) from denied
        return gate_result.result

    def _build_error_response(self, exc: APIError) -> tuple[dict, int]:
        """Build (body, status_code) from APIError."""
        return exc.to_dict(), exc.status_code

    def _build_success_response(self, data: Any) -> tuple[dict, int]:
        """Build (body, status_code) from success response dataclass."""
        from dataclasses import asdict
        return asdict(data), 200

    def handle_request(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        body: Optional[dict] = None,
        caller_ip: Optional[str] = None,
    ) -> tuple[dict, int]:
        """
        Handle an incoming HTTP request.

        Args:
            method     -- HTTP method (GET, POST, etc.)
            path       -- request path
            headers    -- request headers (lowercase keys)
            body       -- request body dict (for POST/PATCH)
            caller_ip  -- caller's IP address for rate limiting

        Returns:
            tuple[dict, int] of (response_body, http_status_code)
        """
        try:
            # Authenticate
            ctx = get_caller_context(headers)

            # Route lookup
            handler = self._get_handler(method, path)
            if handler is None:
                return {"code": "ERR_NOT_FOUND", "message": "Not found", "retryable": False}, 404

            # Extract path params
            path_params = {}
            for (m, p), h in self._routes.items():
                if m == method.upper():
                    params = self._extract_path_params(path, p)
                    if params:
                        path_params = params
                        break

            # Determine operation from handler name
            handler_name = getattr(handler, "__name__", "")

            # Check if this is a Niti handler
            _niti_handlers = {
                "handle_create_session", "handle_get_session",
                "handle_update_session", "handle_submit_session",
                "handle_deploy_scanner", "handle_scanner_status",
                "handle_scanner_results", "handle_retract_scanner",
                "handle_trigger_assessment", "handle_get_assessment",
                "handle_health",
            }

            if handler_name in _niti_handlers:
                operation = "niti_api"
            elif "submit" in handler_name:
                operation = "submit"
            elif "status" in handler_name:
                operation = "status"
            elif "violations" in handler_name:
                operation = "violations"
            elif "artifacts" in handler_name:
                operation = "artifacts"
            elif "audit" in handler_name:
                operation = "audit_log"
            else:
                operation = "submit"

            # Run middleware (raises on rejection)
            self._run_middleware(ctx, operation, caller_ip)

            # Check RBAC
            self._check_rbac(ctx, operation)

            # Call handler based on method
            from src.protocols.runtime.api.submissions import handle_submit as api_submit
            from src.protocols.runtime.api.status import handle_status as api_status
            from src.protocols.runtime.api.violations import handle_violations as api_violations
            from src.protocols.runtime.api.artifacts import handle_export as api_export
            from src.protocols.runtime.api.audit import handle_audit_log as api_audit

            def _dispatch() -> Any:
                if handler == api_submit:
                    request = SubmissionRequest.from_dict(body or {})
                    return api_submit(ctx, request, event_log=self._event_log)
                elif handler == api_status:
                    submission_id = path_params.get("submission_id", "")
                    return api_status(ctx, submission_id)
                elif handler == api_violations:
                    submission_id = path_params.get("submission_id", "")
                    type_filter = (body or {}).get("type", "all") if method == "POST" else "all"
                    severity_filter = (body or {}).get("severity", "all") if method == "POST" else "all"
                    return api_violations(ctx, submission_id, type_filter, severity_filter, event_log=self._event_log)
                elif handler == api_export:
                    type_param = (body or {}).get("type") or (path_params.get("type", "audit_trail") if path_params else "audit_trail")
                    submission_id = (body or {}).get("submission_id") or path_params.get("submission_id")
                    format_param = (body or {}).get("format", "json")
                    return api_export(ctx, type_param, submission_id, format_param, event_log=self._event_log)
                elif handler == api_audit:
                    trace_id = (body or {}).get("trace_id")
                    start_date = (body or {}).get("start_date")
                    end_date = (body or {}).get("end_date")
                    event_type = (body or {}).get("event_type")
                    return api_audit(ctx, trace_id, start_date, end_date, event_type, event_log=self._event_log)
                # WQ-UNI-486: Niti-facing API dispatch
                elif handler == handle_create_session:
                    request = SessionCreateRequest.from_dict(body or {})
                    return handle_create_session(ctx, request)
                elif handler == handle_get_session:
                    session_id = path_params.get("session_id", "")
                    return handle_get_session(ctx, session_id)
                elif handler == handle_update_session:
                    session_id = path_params.get("session_id", "")
                    request = SessionUpdateRequest.from_dict(body or {})
                    return handle_update_session(ctx, session_id, request, event_log=self._event_log)
                elif handler == handle_submit_session:
                    session_id = path_params.get("session_id", "")
                    return handle_submit_session(ctx, session_id, event_log=self._event_log)
                elif handler == handle_deploy_scanner:
                    request = ScannerDeployRequest.from_dict(body or {})
                    return handle_deploy_scanner(ctx, request, event_log=self._event_log)
                elif handler == handle_scanner_status:
                    deployment_id = path_params.get("deployment_id", "")
                    return handle_scanner_status(ctx, deployment_id)
                elif handler == handle_scanner_results:
                    deployment_id = path_params.get("deployment_id", "")
                    return handle_scanner_results(ctx, deployment_id)
                elif handler == handle_retract_scanner:
                    deployment_id = path_params.get("deployment_id", "")
                    return handle_retract_scanner(ctx, deployment_id, event_log=self._event_log)
                elif handler == handle_trigger_assessment:
                    request = AssessmentTriggerRequest.from_dict(body or {})
                    return handle_trigger_assessment(ctx, request, event_log=self._event_log)
                elif handler == handle_get_assessment:
                    assessment_id = path_params.get("assessment_id", "")
                    return handle_get_assessment(ctx, assessment_id)
                elif handler == handle_health:
                    return handle_health(ctx)
                else:
                    return handler(ctx, **path_params)

            # WQ-ARCH-05: enforcement interceptor (governed routes only). On a
            # governed body, routes _dispatch through inline_gate.enforce so the
            # handler runs exactly once iff allowed; deny raises before dispatch.
            result = self._run_enforcement(ctx, operation, body, _dispatch)

            return self._build_success_response(result)

        except APIError as e:
            return self._build_error_response(e)
        except Exception as e:
            schema, status = map_exception_to_response(e)
            return schema.to_dict(), status


# ---------------------------------------------------------------------------
# Module-level route handlers (for use with APIApp.add_route)
# ---------------------------------------------------------------------------

from src.protocols.runtime.api.submissions import handle_submit
from src.protocols.runtime.api.status import handle_status
from src.protocols.runtime.api.violations import handle_violations
from src.protocols.runtime.api.artifacts import handle_export
from src.protocols.runtime.api.audit import handle_audit_log


__all__ = [
    "APIApp",
    "CallerContext",
    "get_caller_context",
    "APIError",
    "InsufficientRoleError",
    "TierInsufficientError",
    "RateLimitExceededError",
    "MissingAPIKeyError",
    "map_exception_to_response",
    "handle_submit",
    "handle_status",
    "handle_violations",
    "handle_export",
    "handle_audit_log",
    "handle_create_session",
    "handle_get_session",
    "handle_update_session",
    "handle_submit_session",
    "handle_deploy_scanner",
    "handle_scanner_status",
    "handle_scanner_results",
    "handle_retract_scanner",
    "handle_trigger_assessment",
    "handle_get_assessment",
    "handle_health",
]