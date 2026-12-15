"""
pydantic-settings schema for InnerLight runtime and dashboard env vars.

Consolidated from tools/config_schema.py (WQ-UNI-3205).

Sources / load order (pydantic-settings default):
    1. Init args (tests)
    2. OS environ (production CD)
    3. .env file (dev)
    4. Defaults

# WQ-UNI-XXXX — future: secrets-manager customise_sources hook
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class OrinSettings(BaseSettings):
    """Runtime env-config schema. All vars documented in .env.example."""

    model_config = SettingsConfigDict(
        env_file=None,
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # ── Supabase ────────────────────────────────────────────────────────────
    supabase_url: Annotated[str, Field(alias="SUPABASE_URL")]
    supabase_secret_key: Annotated[str, Field(alias="SUPABASE_SECRET_KEY")]

    # ── Notion (legacy; optional) ────────────────────────────────────────────
    notion_api_key: Annotated[Optional[str], Field(alias="NOTION_API_KEY")] = None

    # ── LLM providers ───────────────────────────────────────────────────────
    anthropic_api_key: Annotated[Optional[str], Field(alias="ANTHROPIC_API_KEY")] = None
    openai_api_key: Annotated[Optional[str], Field(alias="OPENAI_API_KEY")] = None
    innerlight_host: Annotated[str, Field(alias="INNERLIGHT_HOST")] = "claude"

    # ── Runtime engine ──────────────────────────────────────────────────────
    orin_csrf_secret: Annotated[str, Field(alias="ORIN_CSRF_SECRET", min_length=32)]
    orin_decision_artifact_signing_key: Annotated[
        str, Field(alias="ORIN_DECISION_ARTIFACT_SIGNING_KEY", min_length=64)
    ]

    # ── Dashboard API ───────────────────────────────────────────────────────
    innerlight_api_token: Annotated[Optional[str], Field(alias="INNERLIGHT_API_TOKEN")] = None

    # ── R2 upload storage ───────────────────────────────────────────────────
    r2_account_id: Annotated[str, Field(alias="R2_ACCOUNT_ID")]
    r2_access_key_id: Annotated[str, Field(alias="R2_ACCESS_KEY_ID")]
    r2_secret_access_key: Annotated[str, Field(alias="R2_SECRET_ACCESS_KEY")]
    r2_bucket: Annotated[str, Field(alias="R2_BUCKET")]
    r2_region: Annotated[str, Field(alias="R2_REGION")] = "auto"
    upload_jurisdiction: Annotated[Optional[str], Field(alias="UPLOAD_JURISDICTION")] = None

    # ── PDF backend ─────────────────────────────────────────────────────────
    pdfshift_api_key: Annotated[Optional[str], Field(alias="PDFSHIFT_API_KEY")] = None
    pdf_backend: Annotated[str, Field(alias="PDF_BACKEND")] = "pdfshift"
    gotenberg_url: Annotated[str, Field(alias="GOTENBERG_URL")] = "http://localhost:3000"

    # ── EVF Upload ──────────────────────────────────────────────────────────
    evf_upload_runtime_base_url: Annotated[
        str, Field(alias="EVF_UPLOAD_RUNTIME_BASE_URL")
    ] = "http://localhost:8010"
    evf_upload_internal_api_key: Annotated[
        Optional[str], Field(alias="EVF_UPLOAD_INTERNAL_API_KEY")
    ] = None

    # ── Service-trust HMAC + mTLS ───────────────────────────────────────────
    evf_upload_trust_secret: Annotated[
        Optional[str], Field(alias="EVF_UPLOAD_TRUST_SECRET")
    ] = None
    obexgate_internal_ca_bundle: Annotated[
        Optional[str], Field(alias="OBEXGATE_INTERNAL_CA_BUNDLE")
    ] = None
    obexgate_dashboard_client_cert: Annotated[
        Optional[str], Field(alias="OBEXGATE_DASHBOARD_CLIENT_CERT")
    ] = None
    obexgate_dashboard_client_key: Annotated[
        Optional[str], Field(alias="OBEXGATE_DASHBOARD_CLIENT_KEY")
    ] = None
    obexgate_fastapi_server_cert: Annotated[
        Optional[str], Field(alias="OBEXGATE_FASTAPI_SERVER_CERT")
    ] = None
    obexgate_fastapi_server_key: Annotated[
        Optional[str], Field(alias="OBEXGATE_FASTAPI_SERVER_KEY")
    ] = None

    # ── Stripe (production billing) ─────────────────────────────────────────
    stripe_account_id: Annotated[
        Optional[str], Field(alias="STRIPE_ACCOUNT_ID")
    ] = None
    stripe_secret_key: Annotated[
        Optional[str], Field(alias="STRIPE_SECRET_KEY")
    ] = None
    stripe_webhook_secret: Annotated[
        Optional[str], Field(alias="STRIPE_WEBHOOK_SECRET")
    ] = None

    # ── Database ────────────────────────────────────────────────────────────
    database_url: Annotated[
        Optional[str], Field(alias="DATABASE_URL")
    ] = None

    # ── Validators ──────────────────────────────────────────────────────────

    @field_validator("supabase_url")
    @classmethod
    def _valid_url(cls, v: str) -> str:
        if not v.startswith("https://"):
            raise ValueError("must start with https://")
        return v

    @field_validator("innerlight_host")
    @classmethod
    def _valid_host(cls, v: str) -> str:
        allowed = {"claude", "copilot", "vertex"}
        if v.lower() not in allowed:
            raise ValueError(f"must be one of {allowed}")
        return v.lower()

    @field_validator("stripe_account_id")
    @classmethod
    def _valid_stripe_acct(cls, v: str | None) -> str | None:
        if v and not v.startswith("acct_"):
            raise ValueError("must start with acct_")
        return v

    @field_validator("stripe_secret_key")
    @classmethod
    def _valid_stripe_secret(cls, v: str | None) -> str | None:
        if v and not v.startswith(("sk_live_", "sk_test_")):
            raise ValueError("must start with sk_live_ or sk_test_")
        return v

    @field_validator("stripe_webhook_secret")
    @classmethod
    def _valid_stripe_webhook(cls, v: str | None) -> str | None:
        if v and not v.startswith(("whsec_", "rk_live_")):
            raise ValueError("must start with whsec_ or rk_live_")
        return v

    @model_validator(mode="after")
    def _pdfshift_requires_key(self) -> "OrinSettings":
        if self.pdf_backend == "pdfshift" and not self.pdfshift_api_key:
            raise ValueError(
                "PDFSHIFT_API_KEY is required when PDF_BACKEND=pdfshift"
            )
        return self


class DashboardSettings(BaseSettings):
    """Dashboard env-config schema for VITE_* vars.

    Declared in Python so the same schema gates CD; dashboard runtime
    still reads import.meta.env directly.
    """

    model_config = SettingsConfigDict(
        env_prefix="VITE_",
        extra="ignore",
    )

    supabase_url: Annotated[str, Field(alias="VITE_SUPABASE_URL")]
    supabase_publishable_key: Annotated[str, Field(alias="VITE_SUPABASE_PUBLISHABLE_KEY")]
    api_base_url: Annotated[str, Field(alias="VITE_API_BASE_URL")] = "http://localhost:8000"
    obexgate_url: Annotated[str, Field(alias="VITE_OBEXGATE_URL")]
    obexgate_public_token: Annotated[str, Field(alias="VITE_OBEXGATE_PUBLIC_TOKEN")]
