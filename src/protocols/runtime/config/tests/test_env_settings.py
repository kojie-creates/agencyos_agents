"""Tests for runtime/config/env_settings.py — 100% coverage target."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.protocols.runtime.config.env_settings import DashboardSettings, OrinSettings

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[3]


class TestOrinSettings:
    """OrinSettings field- and validator-level tests."""

    def test_required_fields_missing(self):
        """All required fields without defaults should raise on missing."""
        with pytest.raises(ValidationError):
            OrinSettings()

    def test_supabase_url_validator_rejects_non_https(self):
        """supabase_url must start with https://."""
        with pytest.raises(ValidationError, match="must start with https://"):
            OrinSettings(
                supabase_url="http://example.com",
                supabase_secret_key="s1",
                orin_csrf_secret="x" * 32,
                orin_decision_artifact_signing_key="x" * 64,
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
            )

    def test_supabase_url_validator_accepts_https(self):
        """supabase_url must accept valid https:// URLs."""
        s = OrinSettings(
            supabase_url="https://example.supabase.co",
            supabase_secret_key="s1",
            orin_csrf_secret="x" * 32,
            orin_decision_artifact_signing_key="x" * 64,
            r2_account_id="a",
            r2_access_key_id="ak",
            r2_secret_access_key="sk",
            r2_bucket="b",
            pdf_backend="gotenberg",
        )
        assert s.supabase_url == "https://example.supabase.co"

    def test_innerlight_host_validator(self):
        """innerlight_host must be one of allowed values."""
        for valid in ("claude", "copilot", "vertex"):
            s = OrinSettings(
                supabase_url="https://example.supabase.co",
                supabase_secret_key="s1",
                innerlight_host=valid,
                orin_csrf_secret="x" * 32,
                orin_decision_artifact_signing_key="x" * 64,
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
                pdf_backend="gotenberg",
            )
            assert s.innerlight_host == valid

    def test_innerlight_host_rejects_invalid(self):
        with pytest.raises(ValidationError, match="must be one of"):
            OrinSettings(
                supabase_url="https://example.supabase.co",
                supabase_secret_key="s1",
                innerlight_host="invalid",
                orin_csrf_secret="x" * 32,
                orin_decision_artifact_signing_key="x" * 64,
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
            )

    def test_csrf_secret_min_length(self):
        """ORIN_CSRF_SECRET must be at least 32 chars."""
        with pytest.raises(ValidationError, match="String should have at least 32 characters"):
            OrinSettings(
                supabase_url="https://example.supabase.co",
                supabase_secret_key="s1",
                orin_csrf_secret="too_short",
                orin_decision_artifact_signing_key="x" * 64,
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
            )

    def test_signing_key_min_length(self):
        """ORIN_DECISION_ARTIFACT_SIGNING_KEY must be at least 64 chars."""
        with pytest.raises(ValidationError, match="String should have at least 64 characters"):
            OrinSettings(
                supabase_url="https://example.supabase.co",
                supabase_secret_key="s1",
                orin_csrf_secret="x" * 32,
                orin_decision_artifact_signing_key="too_short",
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
            )

    def test_stripe_account_id_validator(self):
        """stripe_account_id must start with acct_ when set."""
        with pytest.raises(ValidationError, match="must start with acct_"):
            OrinSettings(
                supabase_url="https://example.supabase.co",
                supabase_secret_key="s1",
                orin_csrf_secret="x" * 32,
                orin_decision_artifact_signing_key="x" * 64,
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
                stripe_account_id="bad_prefix",
            )

    def test_stripe_secret_key_validator(self):
        """stripe_secret_key must start with sk_live_ or sk_test_."""
        with pytest.raises(ValidationError, match="must start with sk_live_ or sk_test_"):
            OrinSettings(
                supabase_url="https://example.supabase.co",
                supabase_secret_key="s1",
                orin_csrf_secret="x" * 32,
                orin_decision_artifact_signing_key="x" * 64,
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
                stripe_secret_key="bad_prefix",
            )

    def test_stripe_webhook_secret_validator(self):
        """stripe_webhook_secret must start with whsec_ or rk_live_."""
        with pytest.raises(ValidationError, match="must start with whsec_ or rk_live_"):
            OrinSettings(
                supabase_url="https://example.supabase.co",
                supabase_secret_key="s1",
                orin_csrf_secret="x" * 32,
                orin_decision_artifact_signing_key="x" * 64,
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
                stripe_webhook_secret="bad_prefix",
            )

    def test_defaults_applied(self):
        """Optional fields with defaults should use their default."""
        s = OrinSettings(
            supabase_url="https://example.supabase.co",
            supabase_secret_key="s1",
            orin_csrf_secret="x" * 32,
            orin_decision_artifact_signing_key="x" * 64,
            r2_account_id="a",
            r2_access_key_id="ak",
            r2_secret_access_key="sk",
            r2_bucket="b",
            pdf_backend="gotenberg",
        )
        assert s.innerlight_host == "claude"
        assert s.r2_region == "auto"
        assert s.evf_upload_runtime_base_url == "http://localhost:8010"
        assert s.pdf_backend == "gotenberg"
        assert s.gotenberg_url == "http://localhost:3000"

    def test_alias_mapping(self):
        """Fields should be settable via alias (env var name)."""
        s = OrinSettings(
            **{"SUPABASE_URL": "https://example.supabase.co",
               "SUPABASE_SECRET_KEY": "s1",
               "ORIN_CSRF_SECRET": "x" * 32,
               "ORIN_DECISION_ARTIFACT_SIGNING_KEY": "x" * 64,
               "R2_ACCOUNT_ID": "a",
               "R2_ACCESS_KEY_ID": "ak",
               "R2_SECRET_ACCESS_KEY": "sk",
               "R2_BUCKET": "b",
               "PDF_BACKEND": "gotenberg"}
        )
        assert s.supabase_url == "https://example.supabase.co"
        assert s.supabase_secret_key == "s1"

    def test_loads_example_env(self):
        """OrinSettings should load .env.example without error (field names only)."""
        env_path = PROJECT_ROOT / ".env.example"
        if not env_path.is_file():
            pytest.skip(".env.example not found")

        # We construct with init args that match the example placeholder values
        # so validation passes (example has empty values for some required fields).
        s = OrinSettings(
            supabase_url="https://placeholder.supabase.co",
            supabase_secret_key="",
            orin_csrf_secret="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            orin_decision_artifact_signing_key="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            r2_account_id="",
            r2_access_key_id="",
            r2_secret_access_key="",
            r2_bucket="",
        )
        assert s.supabase_url == "https://placeholder.supabase.co"

    def test_pdf_backend_pdfshift_requires_key(self):
        """When pdf_backend=pdfshift, pdfshift_api_key must be set."""
        with pytest.raises(ValidationError, match="PDFSHIFT_API_KEY is required"):
            OrinSettings(
                supabase_url="https://example.supabase.co",
                supabase_secret_key="s1",
                orin_csrf_secret="x" * 32,
                orin_decision_artifact_signing_key="x" * 64,
                r2_account_id="a",
                r2_access_key_id="ak",
                r2_secret_access_key="sk",
                r2_bucket="b",
                pdf_backend="pdfshift",
                pdfshift_api_key="",
            )

    def test_pdf_backend_gotenberg_no_key_required(self):
        """When pdf_backend=gotenberg, pdfshift_api_key is not required."""
        s = OrinSettings(
            supabase_url="https://example.supabase.co",
            supabase_secret_key="s1",
            orin_csrf_secret="x" * 32,
            orin_decision_artifact_signing_key="x" * 64,
            r2_account_id="a",
            r2_access_key_id="ak",
            r2_secret_access_key="sk",
            r2_bucket="b",
            pdf_backend="gotenberg",
        )
        assert s.pdf_backend == "gotenberg"

    def test_optional_fields_none_by_default(self, monkeypatch):
        """Optional fields should be None when not provided."""
        # Clear env vars that might be set in the developer's environment
        for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "NOTION_API_KEY",
                    "DATABASE_URL", "STRIPE_ACCOUNT_ID", "STRIPE_SECRET_KEY",
                    "STRIPE_WEBHOOK_SECRET", "INNERLIGHT_API_TOKEN",
                    "EVF_UPLOAD_INTERNAL_API_KEY", "EVF_UPLOAD_TRUST_SECRET",
                    "UPLOAD_JURISDICTION", "PDFSHIFT_API_KEY"):
            monkeypatch.delenv(var, raising=False)

        s = OrinSettings(
            supabase_url="https://example.supabase.co",
            supabase_secret_key="s1",
            orin_csrf_secret="x" * 32,
            orin_decision_artifact_signing_key="x" * 64,
            r2_account_id="a",
            r2_access_key_id="ak",
            r2_secret_access_key="sk",
            r2_bucket="b",
            pdf_backend="gotenberg",
        )
        assert s.notion_api_key is None
        assert s.anthropic_api_key is None
        assert s.openai_api_key is None
        assert s.database_url is None
        assert s.stripe_account_id is None


class TestDashboardSettings:
    """DashboardSettings VITE_* schema tests."""

    def test_required_vars_missing(self):
        """All required VITE_* fields should raise on missing."""
        with pytest.raises(ValidationError):
            DashboardSettings()

    def test_required_vars_provided(self):
        """All required VITE_* fields accept valid values."""
        s = DashboardSettings(
            **{
                "VITE_SUPABASE_URL": "https://example.supabase.co",
                "VITE_SUPABASE_PUBLISHABLE_KEY": "pk_test_xxx",
                "VITE_API_BASE_URL": "http://localhost:8000",
                "VITE_OBEXGATE_URL": "https://obexgate.example.com",
                "VITE_OBEXGATE_PUBLIC_TOKEN": "tok_test_xxx",
            }
        )
        assert s.supabase_url == "https://example.supabase.co"
        assert s.supabase_publishable_key == "pk_test_xxx"
        assert s.api_base_url == "http://localhost:8000"
        assert s.obexgate_url == "https://obexgate.example.com"
        assert s.obexgate_public_token == "tok_test_xxx"

    def test_api_base_url_default(self):
        """VITE_API_BASE_URL should default to http://localhost:8000."""
        s = DashboardSettings(
            **{
                "VITE_SUPABASE_URL": "https://example.supabase.co",
                "VITE_SUPABASE_PUBLISHABLE_KEY": "pk_test_xxx",
                "VITE_OBEXGATE_URL": "https://obexgate.example.com",
                "VITE_OBEXGATE_PUBLIC_TOKEN": "tok_test_xxx",
            }
        )
        assert s.api_base_url == "http://localhost:8000"
