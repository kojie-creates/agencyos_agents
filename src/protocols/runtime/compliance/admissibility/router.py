"""WQ-SEC-013 -- Unified admissibility router.

Mounts dynamic_path.router under /v1/admissibility with router-level
CallingSystemAuth dependency and deprecation middleware.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware

from src.protocols.runtime.compliance.admissibility import dynamic_path, deprecation

router = APIRouter()

# Mount sub-router (dynamic_path.router carries /v1/admissibility prefix)
router.include_router(dynamic_path.router)

# Router-level auth guard
router.dependencies = [Depends(dynamic_path._auth)]


class DeprecationMiddleware(BaseHTTPMiddleware):
    """RFC 8594 deprecation headers for non-canonical paths.

    Mount on the consumer FastAPI() app alongside the unified router:
        app.add_middleware(DeprecationMiddleware)
    """

    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        path = request.url.path
        if not path.startswith("/v1/admissibility"):
            canonical = "/v1/admissibility" + path
            headers = deprecation.get_deprecation_headers(path, canonical)
            for name, value in headers.items():
                if not name.startswith("_"):
                    response.headers[name] = value
        return response
