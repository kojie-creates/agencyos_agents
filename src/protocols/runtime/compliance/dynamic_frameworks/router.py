"""
Dynamic Frameworks REST API -- WQ-UNI-3122.

FastAPI CRUD router for regulatory frameworks and articles.

Endpoints:
  GET    /api/v1/frameworks              -- list frameworks
  POST   /api/v1/frameworks              -- create a framework
  GET    /api/v1/frameworks/{framework_id}    -- get a single framework
  PUT    /api/v1/frameworks/{framework_id}    -- update a framework
  GET    /api/v1/frameworks/{framework_id}/articles        -- list articles
  PUT    /api/v1/frameworks/{framework_id}/articles/{article_ref}   -- update article
  GET    /api/v1/frameworks/{framework_id}/articles/{article_ref}/versions  -- version history

No auth in MVP -- org_id defaults to "default" with optional X-Org-Id override.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

from fastapi import APIRouter, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.protocols.runtime.compliance.dynamic_frameworks.exceptions import (
    DynamicFrameworkError,
    FrameworkNotFoundError,
    ArticleNotFoundError,
)
from src.protocols.runtime.compliance.dynamic_frameworks.tier_resolver import severity_to_tier
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import CriticalityTier


# WQ-ARCH-08: elevated scope a caller's API key must hold to mint a T1
# (severity "high") dynamic control. Baseline {"evaluate","submit"} tenants
# do NOT hold it, so an authenticated-but-unscoped tenant cannot mint a T1.
SCOPE_WRITE_T1 = "frameworks:write_t1"

# Distinct error code for a T1 write rejected at the scope layer (vs ARCH-09's
# 401 missing/invalid key). Lets callers tell "not a tenant" from "tenant lacks
# the T1-minting scope".
ERR_FRAMEWORKS_T1_FORBIDDEN = "ERR_FRAMEWORKS_T1_FORBIDDEN"


# A T1 authorizer is Callable[[Request], bool]: returns True when the caller's
# credential holds SCOPE_WRITE_T1. Injected at the evf mount site so the
# compliance router never imports monitor.org / evf internals (no circular
# coupling — mirrors ARCH-09's auth-agnostic router design).
T1Authorizer = Callable[[Request], bool]


def _resolves_to_t1(severity: Optional[str]) -> bool:
    """True iff a severity string would resolve to CriticalityTier.T1 ("high")."""
    if severity is None:
        return False
    return severity_to_tier(severity) is CriticalityTier.T1


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------


class CreateFrameworkRequest(BaseModel):
    """POST /api/v1/frameworks -- request body."""
    framework_id: str
    name: str
    jurisdiction: str
    version: str = "1.0"
    description: str | None = None
    category: str = "regulation"


class UpdateFrameworkRequest(BaseModel):
    """PUT /api/v1/frameworks/{framework_id} -- request body."""
    name: str | None = None
    jurisdiction: str | None = None
    version: str | None = None
    description: str | None = None
    category: str | None = None


class UpdateArticleRequest(BaseModel):
    """PUT /api/v1/frameworks/{framework_id}/articles/{article_ref} -- request body."""
    title: str | None = None
    body: str | None = None
    severity: str | None = None
    change_summary: str = "Updated"


# ---------------------------------------------------------------------------
# Router factory
# ---------------------------------------------------------------------------


def create_router(t1_authorizer: Optional[T1Authorizer] = None) -> APIRouter:
    """Build an APIRouter exposing CRUD endpoints for dynamic frameworks.

    WQ-ARCH-08: ``t1_authorizer`` is an injected ``Callable[[Request], bool]``
    that returns True when the caller's credential holds ``SCOPE_WRITE_T1``. A
    write whose severity resolves to T1 ("high") is rejected with 403
    (ERR_FRAMEWORKS_T1_FORBIDDEN) unless the authorizer approves it; approved
    T1 writes persist ``t1_approved=True``. When no authorizer is supplied
    (e.g. router unit tests / non-evf mounts) T1 writes are denied — fail-closed.
    """
    router = APIRouter()

    def _authorize_t1(request: Request) -> bool:
        """Return True iff this caller may mint a T1 control. Fail-closed."""
        if t1_authorizer is None:
            return False
        return bool(t1_authorizer(request))

    def _get_store(org_id: str = "default"):
        """Lazy-load store per request. Import inside handler to avoid
        module-level side effects.

        WQ-FWL-02-PERSIST-WIRE: Phase 1 is GLOBAL — every request resolves to
        the single global framework set, regardless of the request-supplied
        X-Org-Id. The ``org_id`` arg is ignored here (kept for signature
        stability); the store is always fetched for ``GLOBAL_ORG_ID``.
        """
        from src.protocols.runtime.compliance.dynamic_frameworks.factory import (
            GLOBAL_ORG_ID,
            get_framework_store,
        )
        return get_framework_store(GLOBAL_ORG_ID)

    # -- helpers -----------------------------------------------------------

    def _serialize_framework(fw: Any) -> dict[str, Any]:
        return {
            "framework_id": fw.framework_id,
            "name": fw.name,
            "jurisdiction": fw.jurisdiction,
            "version": fw.version,
            "description": fw.description,
            "category": fw.category,
            "effective_date": str(fw.effective_date) if fw.effective_date else None,
            "status": fw.status,
            "requires_evaluator": fw.requires_evaluator,
            "id": str(fw.id) if fw.id else None,
            "created_at": fw.created_at.isoformat() if fw.created_at else None,
            "updated_at": fw.updated_at.isoformat() if fw.updated_at else None,
        }

    def _serialize_article(art: Any) -> dict[str, Any]:
        return {
            "framework_id": art.framework_id,
            "article_ref": art.article_ref,
            "title": art.title,
            "body": art.body,
            "severity": art.severity,
            "status": art.status,
            "version": art.version,
            "sort_order": art.sort_order,
            "id": str(art.id) if art.id else None,
            "created_at": art.created_at.isoformat() if art.created_at else None,
            "updated_at": art.updated_at.isoformat() if art.updated_at else None,
        }

    def _serialize_version(v: Any) -> dict[str, Any]:
        return {
            "article_id": v.article_id,
            "article_ref": v.article_ref,
            "title": v.title,
            "version": v.version,
            "body": v.body,
            "severity": v.severity,
            "change_summary": v.change_summary,
            "changed_by": v.changed_by,
            "id": str(v.id) if v.id else None,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }

    # -- endpoints ---------------------------------------------------------

    @router.get(
        "/api/v1/frameworks",
        summary="List regulatory frameworks",
    )
    def list_frameworks(
        jurisdiction: str | None = None,
        x_org_id: str = Header(default="default", alias="X-Org-Id"),
    ):
        """Return all frameworks, optionally filtered by jurisdiction."""
        store = _get_store(x_org_id)
        frameworks = store.list_frameworks(x_org_id, jurisdiction=jurisdiction)
        return [_serialize_framework(fw) for fw in frameworks]

    @router.post(
        "/api/v1/frameworks",
        status_code=status.HTTP_201_CREATED,
        summary="Create a regulatory framework",
    )
    def create_framework(
        request: CreateFrameworkRequest,
        x_org_id: str = Header(default="default", alias="X-Org-Id"),
    ):
        """Create a new regulatory framework.

        Returns 201 on success, 409 if framework_id already exists.
        """
        store = _get_store(x_org_id)

        # Check for duplicate
        existing = store.get_framework(x_org_id, request.framework_id)
        if existing is not None:
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content={
                    "code": "ERR_FRAMEWORK_DUPLICATE",
                    "message": f"Framework '{request.framework_id}' already exists.",
                    "retryable": False,
                },
            )

        try:
            fw = store.create_framework(
                x_org_id,
                framework_id=request.framework_id,
                name=request.name,
                jurisdiction=request.jurisdiction,
                version=request.version,
                description=request.description,
                category=request.category,
            )
        except DynamicFrameworkError as exc:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "code": "ERR_FRAMEWORK_CREATE_FAILED",
                    "message": str(exc),
                    "retryable": False,
                },
            )

        return _serialize_framework(fw)

    @router.get(
        "/api/v1/frameworks/{framework_id}",
        summary="Get a single regulatory framework",
    )
    def get_framework(
        framework_id: str,
        x_org_id: str = Header(default="default", alias="X-Org-Id"),
    ):
        """Return a framework by ID. 404 if not found."""
        store = _get_store(x_org_id)
        fw = store.get_framework(x_org_id, framework_id)
        if fw is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Framework '{framework_id}' not found.",
            )
        return _serialize_framework(fw)

    @router.put(
        "/api/v1/frameworks/{framework_id}",
        summary="Update a regulatory framework",
    )
    def update_framework(
        framework_id: str,
        request: UpdateFrameworkRequest,
        x_org_id: str = Header(default="default", alias="X-Org-Id"),
    ):
        """Update fields on an existing framework. 404 if not found."""
        store = _get_store(x_org_id)

        # Check existence first
        existing = store.get_framework(x_org_id, framework_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Framework '{framework_id}' not found.",
            )

        # Build kwargs from non-None fields
        kwargs: dict[str, Any] = {}
        for field in ("name", "jurisdiction", "version", "description", "category"):
            val = getattr(request, field, None)
            if val is not None:
                kwargs[field] = val

        try:
            fw = store.update_framework(x_org_id, framework_id, **kwargs)
        except DynamicFrameworkError as exc:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "code": "ERR_FRAMEWORK_UPDATE_FAILED",
                    "message": str(exc),
                    "retryable": False,
                },
            )

        return _serialize_framework(fw)

    @router.get(
        "/api/v1/frameworks/{framework_id}/articles",
        summary="List articles for a framework",
    )
    def list_articles(
        framework_id: str,
        x_org_id: str = Header(default="default", alias="X-Org-Id"),
    ):
        """Return all articles for the given framework. 404 if framework not found."""
        store = _get_store(x_org_id)

        # Verify framework exists
        fw = store.get_framework(x_org_id, framework_id)
        if fw is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Framework '{framework_id}' not found.",
            )

        articles = store.get_articles(x_org_id, framework_id)
        return [_serialize_article(a) for a in articles]

    @router.put(
        "/api/v1/frameworks/{framework_id}/articles/{article_ref}",
        summary="Update an article (creates a new version)",
    )
    def update_article(
        framework_id: str,
        article_ref: str,
        body_request: UpdateArticleRequest,
        request: Request,
        x_org_id: str = Header(default="default", alias="X-Org-Id"),
    ):
        """Update an article's fields. Creates a new version snapshot.

        Returns 404 if framework or article not found. WQ-ARCH-08: a write that
        escalates severity to T1 ("high") requires SCOPE_WRITE_T1 -> 403 +
        ERR_FRAMEWORKS_T1_FORBIDDEN otherwise, and the T1 write does NOT persist.
        """
        store = _get_store(x_org_id)

        # Verify framework exists
        fw = store.get_framework(x_org_id, framework_id)
        if fw is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Framework '{framework_id}' not found.",
            )

        # WQ-ARCH-08 Layer 1: a severity escalation to T1 requires the elevated
        # scope. Checked BEFORE any persist so a rejected T1 write never lands.
        t1_write = _resolves_to_t1(body_request.severity)
        t1_approved = False
        if t1_write:
            if not _authorize_t1(request):
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={
                        "code": ERR_FRAMEWORKS_T1_FORBIDDEN,
                        "message": (
                            "Minting a T1 (severity='high') control requires the "
                            f"'{SCOPE_WRITE_T1}' scope."
                        ),
                        "retryable": False,
                    },
                )
            t1_approved = True

        try:
            article = store.update_article(
                x_org_id,
                framework_id,
                article_ref,
                title=body_request.title,
                body=body_request.body,
                severity=body_request.severity,
                change_summary=body_request.change_summary,
                t1_approved=(True if t1_approved else None),
            )
        except DynamicFrameworkError as exc:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "code": "ERR_ARTICLE_UPDATE_FAILED",
                    "message": str(exc),
                    "retryable": False,
                },
            )

        if article is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Article '{article_ref}' not found in framework '{framework_id}'.",
            )

        return _serialize_article(article)

    @router.get(
        "/api/v1/frameworks/{framework_id}/articles/{article_ref}/versions",
        summary="Get version history for an article",
    )
    def get_article_versions(
        framework_id: str,
        article_ref: str,
        x_org_id: str = Header(default="default", alias="X-Org-Id"),
    ):
        """Return all version snapshots for an article. 404 if not found."""
        store = _get_store(x_org_id)

        versions = store.get_article_versions(x_org_id, framework_id, article_ref)
        if not versions:
            # Check whether framework exists to distinguish 404 reasons
            fw = store.get_framework(x_org_id, framework_id)
            if fw is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Framework '{framework_id}' not found.",
                )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Article '{article_ref}' not found in framework '{framework_id}'.",
            )

        return [_serialize_version(v) for v in versions]

    @router.get(
        "/api/v1/frameworks/_diagnostic/backend",
        summary="Report the resolved DB backend (no credentials)",
    )
    def diagnostic_backend():
        """WQ-FWL-03 — report which DB backend the framework store resolves to,
        so an operator can confirm the app persists to Supabase Postgres rather
        than the ephemeral in-memory fallback. Returns the url SCHEME + a
        persistence flag ONLY — never the connection string or credentials.
        Authed (mounted under the same X-API-Key dependency as the rest of the
        router)."""
        from src.protocols.runtime.compliance.dynamic_frameworks.factory import (
            GLOBAL_ORG_ID,
            resolve_backend,
        )

        return resolve_backend(GLOBAL_ORG_ID)

    return router
