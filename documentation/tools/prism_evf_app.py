"""
Production entry point for the event FastAPI app with PRISM auth wiring.

Standalone: separate FastAPI deployment entry point. Run via:
    uvicorn tools.prism_event_app:app
Not wired into the main runtime. Intentional standalone.

Exposes ``app`` for uvicorn::

    uvicorn tools.prism_event_app:app

Wires:
  - ``SupabasePersistenceAdapter`` backed by ``SUPABASE_URL`` /
    ``SUPABASE_SECRET_KEY`` from the secret store.
  - Bearer-token key verification via ``monitor.org.resolve_credential``,
    matching the same API key store that ``tools/mcp/server/main.py`` uses.
  - ``prism_principal_provider`` returning a principal with ``org_id`` and
    ``roles`` populated from the resolved key record.
  - ``prism_org_id_resolver`` extracting org_id from the loaded IntakeSession.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Header, HTTPException, status

from monitor.org import resolve_credential
from src.protocols.runtime.event.intake.session import IntakeSession
from src.protocols.runtime.event.intake.supabase_persistence import SupabasePersistenceAdapter
from src.protocols.runtime.event.rest_api import create_app
from tools.secret_loader import get_secret

_log = logging.getLogger("tools.prism_event_app")


# ---------------------------------------------------------------------------
# Bearer-token principal provider
# ---------------------------------------------------------------------------


class _PrismPrincipal:
    """Auth principal for the PRISM endpoint.

    Carries ``org_id`` and ``roles`` as expected by
    ``runtime.prism.api.report_generator._principal_org_id`` and
    ``_principal_roles``.
    """

    __slots__ = ("org_id", "roles", "key_id")

    def __init__(self, org_id: str, roles: tuple[str, ...], key_id: str) -> None:
        self.org_id = org_id
        self.roles = roles
        self.key_id = key_id


def _prism_principal_provider(
    authorization: str | None = Header(default=None),
) -> _PrismPrincipal:
    """FastAPI dependency: verify Bearer token and return a PRISM principal.

    Reads ``Authorization: Bearer <token>``, resolves through the same
    ``monitor.org.resolve_credential`` API key store used by the InnerLight
    MCP server.

    Returns
    -------
    _PrismPrincipal with org_id and roles populated.

    Raises
    ------
    HTTPException 401
        If the token is missing, invalid, or revoked.
    HTTPException 403
        If the token lacks the ``submit`` scope.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "ERR_PRISM_MISSING_TOKEN",
                "message": "Authorization: Bearer <token> header is required.",
                "retryable": False,
            },
        )

    raw_key = authorization[len("Bearer ") :].strip()
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "ERR_PRISM_MISSING_TOKEN",
                "message": "Bearer token is empty.",
                "retryable": False,
            },
        )

    resolved = resolve_credential(raw_key)
    if resolved is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "ERR_PRISM_INVALID_TOKEN",
                "message": "Bearer token is not a valid API key.",
                "retryable": False,
            },
        )

    org, key_rec = resolved

    if "submit" not in key_rec.scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ERR_PRISM_SCOPE_DENIED",
                "message": "API key does not have the 'submit' scope required for PRISM reports.",
                "retryable": False,
                "context": {"key_id": key_rec.key_id, "scopes": list(key_rec.scopes)},
            },
        )

    return _PrismPrincipal(
        org_id=org.org_id,
        roles=("submit",),
        key_id=key_rec.key_id,
    )


# ---------------------------------------------------------------------------
# Org ID resolver: extract org from the loaded IntakeSession
# ---------------------------------------------------------------------------


def _prism_org_id_resolver(session: IntakeSession) -> str | None:
    """Resolve org_id from a loaded IntakeSession.

    Checks ``field_values`` for an ``org_id`` key first, then falls back
    to a ``metadata`` dict if present.
    """
    if not session:
        return None
    field_org = (
        str(session.field_values.get("org_id", ""))
        if isinstance(session.field_values, dict)
        else ""
    )
    if field_org:
        return field_org

    metadata = getattr(session, "metadata", None)
    if isinstance(metadata, dict):
        meta_org = metadata.get("org_id")
        if meta_org:
            return str(meta_org)

    return None


# ---------------------------------------------------------------------------
# Persistence wiring (lazy — avoids secret lookup at import time)
# ---------------------------------------------------------------------------

_persistence_instance: SupabasePersistenceAdapter | None = None


def _get_persistence() -> SupabasePersistenceAdapter:
    """Return a singleton SupabasePersistenceAdapter, built lazily."""
    global _persistence_instance
    if _persistence_instance is None:
        url = get_secret("SUPABASE_URL")
        # WQ-UNI-3137: canonical env name is SUPABASE_SECRET_KEY (matches .env,
        # ticketing client, supabase_rest driver). Fall back to the legacy
        # SUPABASE_SERVICE_KEY name for backward compatibility.
        service_key = get_secret("SUPABASE_SECRET_KEY") or get_secret(
            "SUPABASE_SERVICE_KEY"
        )
        if not url or not service_key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_SECRET_KEY must be set in the secret "
                "store to use the production event app entry point."
            )
        _persistence_instance = SupabasePersistenceAdapter(
            url=url,
            service_key=service_key,
        )
    return _persistence_instance


# ---------------------------------------------------------------------------
# App factory (lazy — avoids secret lookup at import time)
# ---------------------------------------------------------------------------

_app: FastAPI | None = None


def get_app() -> FastAPI:
    """Return the singleton production event app with PRISM auth wired."""
    global _app
    if _app is None:
        # WQ-UNI-3137: same SupabasePersistenceAdapter instance is wired into
        # BOTH the PRISM router (prism_persistence) and the event intake
        # instrument (event_persistence) so submit() durably writes to
        # event_sessions + event_question_responses.
        _adapter = _get_persistence()
        _app = create_app(
            prism_persistence=_adapter,
            prism_principal_provider=_prism_principal_provider,
            prism_org_id_resolver=_prism_org_id_resolver,
            event_persistence=_adapter,
        )
    return _app


# Uvicorn entry point: ``uvicorn tools.prism_event_app:get_app``
# (Using a factory function avoids secret-lookup at import time, which
# would fail in environments without Supabase credentials configured.)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "tools.prism_event_app:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
    )
