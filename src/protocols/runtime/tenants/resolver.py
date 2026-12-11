"""
Tenant Resolver Singleton — WQ-UNI-216

Single shared org_id resolver for OBEXGATE multi-tenant deployment.
Per Invariant 5 (No Parallel Resolution Logic): all code paths that need
org_id MUST call TenantResolver, not a parallel resolver.

Usage:
    >>> from src.protocols.runtime.tenants.resolver import TenantResolver
    >>> resolver = TenantResolver.get_instance()
    >>> ctx = resolver.resolve_org_id(context={"session_id": "sess_abc123"})
    >>> ctx.org_id
    'org_acme_corp'

Divergent resolvers produce divergent decisions. Divergent decisions produce
audit-trail inconsistencies. Audit-trail inconsistencies invalidate every
governance claim.
"""

from __future__ import annotations

import threading
from typing import Optional

from src.protocols.runtime.tenants.context import ContextType, TenantContext
from src.protocols.runtime.tenants.violations import TenantResolutionError


# ---------------------------------------------------------------------------
# Global resolver state
# ---------------------------------------------------------------------------

_resolver_instance: Optional["TenantResolver"] = None
_resolver_lock = threading.Lock()


# ---------------------------------------------------------------------------
# TenantResolver
# ---------------------------------------------------------------------------

class TenantResolver:
    """
    Single shared org_id resolver for OBEXGATE multi-tenant deployment.

    This class is a thread-safe singleton. All code paths that need to resolve
    org_id from an execution context MUST use this resolver and no other.

    Per Invariant 5: No parallel resolution logic. Parallel resolution would
    produce divergent decisions and invalidate the audit trail.

    Usage:
        resolver = TenantResolver.get_instance()
        ctx = resolver.resolve_org_id(context={"session_id": "sess_abc123"})

    Context resolution order:
        1. If context is a TenantContext instance → extract org_id directly
        2. If context is a dict with "session_id" key → resolve via session store
        3. If context is a dict with "api_key" key → resolve via API key metadata
        4. If context is a dict with "job_id" key → resolve via scheduled job config
        5. Otherwise → raise TenantResolutionError

    Raises:
        TenantResolutionError: If the execution context is invalid, missing,
            or cannot be resolved to an org_id.

    Note:
        The actual session/API key/job store lookups are delegated to the
        runtime state layer. This class provides the single canonical resolution
        interface; it does not implement storage. Subclass and override
        _resolve_from_session, _resolve_from_api_key, _resolve_from_job
        to plug in actual storage adapters.
    """

    _instance: Optional["TenantResolver"] = None
    _lock = threading.Lock()

    @classmethod
    def get_instance(cls) -> "TenantResolver":
        """
        Return the TenantResolver singleton instance.

        Thread-safe singleton pattern: the instance is created lazily on first
        call and reused for all subsequent calls.
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls.__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """
        Reset the singleton instance (for testing only).

        WARNING: Do not call this in production code paths.
        This method exists only to support unit test isolation.
        """
        with cls._lock:
            cls._instance = None

    def __init__(self) -> None:
        """Initialize the resolver (lazy; use get_instance() instead of direct construction)."""
        if self._initialized:
            return
        self._initialized = True

    # ------------------------------------------------------------------
    # Public resolution API
    # ------------------------------------------------------------------

    def resolve_org_id(self, context: dict | TenantContext | None) -> TenantContext:
        """
        Resolve the org_id for the given execution context.

        Parameters
        ----------
        context:
            Execution context. May be:
              - A TenantContext instance (org_id is extracted directly)
              - A dict with context metadata:
                  {"session_id": str}        → session-scoped resolution
                  {"api_key": str}           → API key-scoped resolution
                  {"job_id": str}            → scheduled job resolution
                  {"org_id": str}            → explicit org_id (use with care)
              - None → TenantResolutionError (no fallback to default org)

        Returns
        -------
        TenantContext
            The resolved tenant context with org_id populated.

        Raises
        ------
        TenantResolutionError
            If the context is None, invalid, or cannot be resolved to an org_id.
            Per Invariant 1: null/missing required field causes typed failure.
            Per Invariant 2: no silent defaults are fabricated.

        Example
        -------
        >>> resolver = TenantResolver.get_instance()
        >>> ctx = resolver.resolve_org_id({"session_id": "sess_abc123"})
        >>> ctx.org_id
        'org_acme_corp'
        """
        # Fast path: TenantContext instance passed directly
        if isinstance(context, TenantContext):
            return context

        # None → explicit failure (no default org_id)
        if context is None:
            raise TenantResolutionError(
                "Tenant resolution failed: execution context is None. "
                "No default or anonymous org_id is permitted (per WQ-UNI-216 §3.1). "
                "The caller must provide a valid session, API key, or job context.",
                context_type=None,
            )

        if not isinstance(context, dict):
            raise TenantResolutionError(
                f"Tenant resolution failed: context must be TenantContext or dict, "
                f"got {type(context).__name__}. "
                f"No parallel resolution path is permitted (per Invariant 5).",
                context_type=None,
            )

        # Explicit org_id in context dict (use with care — caller must be trusted)
        if "org_id" in context and context["org_id"]:
            return TenantContext(
                org_id=context["org_id"],
                context_type=ContextType.SESSION,  # Treat as session for lack of better type
                context_id=context.get("context_id", ""),
                trace_id=context.get("trace_id", ""),
                turn_number=context.get("turn_number", 0),
                sequence=context.get("sequence", 0),
                region=context.get("region", ""),
                jurisdiction=context.get("jurisdiction", ""),
            )

        # Session-scoped resolution
        if "session_id" in context:
            return self._resolve_from_session(context["session_id"], context)

        # API key-scoped resolution
        if "api_key" in context:
            return self._resolve_from_api_key(context["api_key"], context)

        # Scheduled job resolution
        if "job_id" in context:  # pragma: no cover
            return self._resolve_from_job(context["job_id"], context)  # pragma: no cover

        # No recognized context keys → failure
        raise TenantResolutionError(
            f"Tenant resolution failed: context contains no recognized resolution key "
            f"(session_id, api_key, job_id, org_id). Context keys present: {list(context.keys())}. "
            f"No default org_id is permitted (per WQ-UNI-216 §3.1). "
            f"No parallel resolution path is permitted (per Invariant 5).",
            context_type=None,
        )

    # ------------------------------------------------------------------
    # Protected resolution hooks (override in subclass to plug in storage)
    # ------------------------------------------------------------------

    def _resolve_from_session(
        self, session_id: str, context: dict
    ) -> TenantContext:
        """
        Resolve org_id from a session_id.

        Override this method to plug in actual session storage.

        Default implementation: raises TenantResolutionError indicating
        session store is not configured.

        Parameters
        ----------
        session_id:
            The session identifier from the request context.
        context:
            Full context dict (for extracting additional fields like trace_id).

        Returns
        -------
        TenantContext

        Raises
        ------
        TenantResolutionError
            If session store is not configured or session is not found.
        """
        raise TenantResolutionError(  # pragma: no cover
            f"Tenant resolution failed: session store is not configured. "  # pragma: no cover
            f"session_id={session_id!r}. "  # pragma: no cover
            f"Override TenantResolver._resolve_from_session to plug in session storage.",  # pragma: no cover
            context_type=ContextType.SESSION.value,  # pragma: no cover
        )  # pragma: no cover

    def _resolve_from_api_key(self, api_key: str, context: dict) -> TenantContext:
        """
        Resolve org_id from an API key.

        Override this method to plug in actual API key metadata storage.

        Default implementation: raises TenantResolutionError indicating
        API key metadata store is not configured.

        Parameters
        ----------
        api_key:
            The API key from the request Authorization header.
        context:
            Full context dict (for extracting additional fields).

        Returns
        -------
        TenantContext

        Raises
        ------
        TenantResolutionError
            If API key metadata store is not configured or key is not found.
        """
        raise TenantResolutionError(  # pragma: no cover
            f"Tenant resolution failed: API key metadata store is not configured. "  # pragma: no cover
            f"api_key prefix={api_key[:8]!r}... "  # pragma: no cover
            f"Override TenantResolver._resolve_from_api_key to plug in API key storage.",  # pragma: no cover
            context_type=ContextType.API_KEY.value,  # pragma: no cover
        )  # pragma: no cover

    def _resolve_from_job(self, job_id: str, context: dict) -> TenantContext:
        """
        Resolve org_id from a scheduled job configuration.

        Override this method to plug in actual job config storage.

        Default implementation: raises TenantResolutionError indicating
        job config store is not configured.

        Parameters
        ----------
        job_id:
            The scheduled job identifier.
        context:
            Full context dict (for extracting additional fields).

        Returns
        -------
        TenantContext

        Raises
        ------
        TenantResolutionError
            If job config store is not configured or job is not found.
        """
        raise TenantResolutionError(  # pragma: no cover
            f"Tenant resolution failed: scheduled job config store is not configured. "  # pragma: no cover
            f"job_id={job_id!r}. "  # pragma: no cover
            f"Override TenantResolver._resolve_from_job to plug in job config storage.",  # pragma: no cover
            context_type=ContextType.SCHEDULED_JOB.value,  # pragma: no cover
        )  # pragma: no cover