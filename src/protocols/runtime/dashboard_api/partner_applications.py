"""
WQ-UNI-512 — Partner applications endpoint.

POST /api/partner-applications — receive referral partner programme form submissions.
Stores in Supabase partner_applications table.
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

router = APIRouter()


# ── Request / Response models ───────────────────────────────────────────────

class PartnerApplicationRequest(BaseModel):
    organisation_name: str
    registered_address: str
    jurisdiction: str
    contact_name: str
    contact_email: str
    contact_phone: str
    partner_tier: str
    years_in_operation: int
    regulatory_specialisms: list[str]
    current_certifications: str | None = None
    referral_capacity: str | None = None

    @field_validator("organisation_name")
    @classmethod
    def name_min_length(cls, v: str) -> str:
        if len(v.strip()) < 2:
            raise ValueError("Organisation name must be at least 2 characters")
        return v.strip()

    @field_validator("registered_address")
    @classmethod
    def address_min_length(cls, v: str) -> str:
        if len(v.strip()) < 10:
            raise ValueError("Registered address must be at least 10 characters")
        return v.strip()

    @field_validator("contact_name")
    @classmethod
    def contact_min_length(cls, v: str) -> str:
        if len(v.strip()) < 2:
            raise ValueError("Contact name must be at least 2 characters")
        return v.strip()

    @field_validator("contact_email")
    @classmethod
    def valid_email(cls, v: str) -> str:
        v = v.strip()
        if "@" not in v or "." not in v:
            raise ValueError("Invalid email address")
        return v

    @field_validator("contact_phone")
    @classmethod
    def valid_phone(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 7:
            raise ValueError("Invalid phone number")
        return v

    @field_validator("jurisdiction")
    @classmethod
    def valid_jurisdiction(cls, v: str) -> str:
        allowed = {"EU", "UK", "US", "CA", "NZ", "AU", "Other"}
        if v not in allowed:
            raise ValueError(f"Jurisdiction must be one of: {', '.join(sorted(allowed))}")
        return v

    @field_validator("partner_tier")
    @classmethod
    def valid_tier(cls, v: str) -> str:
        allowed = {"Tier 1", "Tier 2", "Tier 3", "Tier 4"}
        if v not in allowed:
            raise ValueError(f"Partner tier must be one of: {', '.join(sorted(allowed))}")
        return v

    @field_validator("years_in_operation")
    @classmethod
    def min_years(cls, v: int) -> int:
        if v < 1:
            raise ValueError("Years in operation must be at least 1")
        return v

    @field_validator("regulatory_specialisms")
    @classmethod
    def at_least_one(cls, v: list[str]) -> list[str]:
        if not v or len(v) == 0:
            raise ValueError("At least one regulatory specialism required")
        return v


class PartnerApplicationResponse(BaseModel):
    success: bool
    application_id: str | None = None
    errors: list[str] | None = None


# ── Supabase client helper ──────────────────────────────────────────────────

def _get_supabase() -> Any:
    """Lazy-import SupabaseRESTBackend and return an insert-ready client."""
    from src.protocols.runtime.persistence.drivers.supabase_rest import SupabaseRESTBackend

    url = os.environ.get("SUPABASE_URL") or os.environ.get("SUPABASE_PUBLIC_URL")
    key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_KEY")
    if not url or not key:
        raise RuntimeError("Supabase credentials not configured")
    return SupabaseRESTBackend(url=url, service_key=key)


# ── Endpoint ────────────────────────────────────────────────────────────────

@router.post("/api/partner-applications")
def submit_partner_application(body: PartnerApplicationRequest) -> PartnerApplicationResponse:
    """Receive a partner programme application and persist to Supabase."""
    try:
        backend = _get_supabase()
        result = backend.insert(
            "partner_applications",
            [body.model_dump(mode="json")],
            returning=True,
        )
        rows = result.get("data") or result.get("result") or []
        if not rows:
            raise RuntimeError("Insert succeeded but no row returned")

        app_id = rows[0].get("id") if isinstance(rows[0], dict) else str(rows[0])
        return PartnerApplicationResponse(success=True, application_id=app_id)

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Internal server error: {exc}") from exc
