"""
Tests for WQ-354 — Configuration Management & Validation.

Covers:
    - load_config() returns a ConfigSchema with correct defaults
    - Valid env var values are accepted
    - Invalid allowed_values raise ConfigurationError
    - multi-org without INNERLIGHT_ORG_ID raises ConfigurationError
    - multi-org with INNERLIGHT_ENV_ID='default' raises ConfigurationError
    - ConfigSchema.to_dict() redacts api_token
    - validate_config() is consistent with load_config() on same env
"""

from __future__ import annotations

import os
import pytest

from src.protocols.runtime.config import ConfigSchema, ConfigurationError, load_config, validate_config


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clean_env(*keys: str):
    """Context manager — temporarily remove env vars, restore on exit."""
    import contextlib

    @contextlib.contextmanager
    def _ctx():
        saved = {k: os.environ.pop(k, None) for k in keys}
        try:
            yield
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    return _ctx()


# ---------------------------------------------------------------------------
# Default happy-path
# ---------------------------------------------------------------------------

def test_load_config_defaults():
    """load_config() succeeds with no env vars set (single-org defaults)."""
    env_keys = [
        "INNERLIGHT_ENV_ID",
        "INNERLIGHT_DEPLOYMENT_MODE",
        "INNERLIGHT_HOST",
        "INNERLIGHT_STAGING_ROOT",
        "INNERLIGHT_DELIVERY_MODE",
        "INNERLIGHT_VISIBLE_PATH_IS_USER_VISIBLE",
        "INNERLIGHT_API_TOKEN",
        "INNERLIGHT_ORG_ID",
    ]
    with _clean_env(*env_keys):
        cfg = load_config()

    assert isinstance(cfg, ConfigSchema)
    assert cfg.env_id == "default"
    assert cfg.deployment_mode == "single-org"
    assert cfg.host == "gpt"
    assert cfg.delivery_mode == "none"
    assert cfg.visible_path_is_user_visible is False
    assert cfg.api_token is None
    assert cfg.org_id is None


def test_load_config_explicit_valid_values(monkeypatch):
    """load_config() accepts all valid enum values."""
    monkeypatch.setenv("INNERLIGHT_ENV_ID", "prod-us-east-1")
    monkeypatch.setenv("INNERLIGHT_DEPLOYMENT_MODE", "single-org")
    monkeypatch.setenv("INNERLIGHT_HOST", "claude")
    monkeypatch.setenv("INNERLIGHT_DELIVERY_MODE", "host_attachment")
    monkeypatch.setenv("INNERLIGHT_VISIBLE_PATH_IS_USER_VISIBLE", "1")
    monkeypatch.setenv("INNERLIGHT_API_TOKEN", "secret-token")

    cfg = load_config()

    assert cfg.env_id == "prod-us-east-1"
    assert cfg.deployment_mode == "single-org"
    assert cfg.host == "claude"
    assert cfg.delivery_mode == "host_attachment"
    assert cfg.visible_path_is_user_visible is True
    assert cfg.api_token == "secret-token"


# ---------------------------------------------------------------------------
# Invalid values — allowed_values enforcement
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad_mode", ["distributed", "cluster"])
def test_invalid_deployment_mode_raises(monkeypatch, bad_mode):
    """An unrecognised INNERLIGHT_DEPLOYMENT_MODE must raise ConfigurationError."""
    monkeypatch.setenv("INNERLIGHT_DEPLOYMENT_MODE", bad_mode)
    with pytest.raises(ConfigurationError) as exc_info:
        load_config()
    err = exc_info.value
    assert err.env_var == "INNERLIGHT_DEPLOYMENT_MODE"
    assert err.reason == "invalid_env_var_value"


def test_deployment_mode_case_insensitive_accepted(monkeypatch):
    """INNERLIGHT_DEPLOYMENT_MODE is normalised to lowercase before validation."""
    # 'MULTI-ORG' normalises to 'multi-org' which is valid.
    # Cross-field check then requires ORG_ID and non-default ENV_ID.
    monkeypatch.setenv("INNERLIGHT_DEPLOYMENT_MODE", "MULTI-ORG")
    monkeypatch.setenv("INNERLIGHT_ORG_ID", "acme")
    monkeypatch.setenv("INNERLIGHT_ENV_ID", "prod-1")
    cfg = load_config()
    assert cfg.deployment_mode == "multi-org"


@pytest.mark.parametrize("bad_host", ["openai", "mistral"])
def test_invalid_host_raises(monkeypatch, bad_host):
    """An unrecognised INNERLIGHT_HOST must raise ConfigurationError."""
    monkeypatch.setenv("INNERLIGHT_HOST", bad_host)
    with pytest.raises(ConfigurationError) as exc_info:
        load_config()
    err = exc_info.value
    assert err.env_var == "INNERLIGHT_HOST"
    assert err.reason == "invalid_env_var_value"


def test_host_case_insensitive_accepted(monkeypatch):
    """INNERLIGHT_HOST is normalised to lowercase before validation."""
    monkeypatch.setenv("INNERLIGHT_HOST", "CLAUDE")
    cfg = load_config()
    assert cfg.host == "claude"


@pytest.mark.parametrize("bad_mode", ["push", "ftp"])
def test_invalid_delivery_mode_raises(monkeypatch, bad_mode):
    """An unrecognised INNERLIGHT_DELIVERY_MODE must raise ConfigurationError."""
    monkeypatch.setenv("INNERLIGHT_DELIVERY_MODE", bad_mode)
    with pytest.raises(ConfigurationError) as exc_info:
        load_config()
    err = exc_info.value
    assert err.env_var == "INNERLIGHT_DELIVERY_MODE"
    assert err.reason == "invalid_env_var_value"


def test_delivery_mode_case_insensitive_accepted(monkeypatch):
    """INNERLIGHT_DELIVERY_MODE is normalised to lowercase before validation."""
    monkeypatch.setenv("INNERLIGHT_DELIVERY_MODE", "VISIBLE_PATH")
    cfg = load_config()
    assert cfg.delivery_mode == "visible_path"


# ---------------------------------------------------------------------------
# Cross-field constraints — multi-org mode
# ---------------------------------------------------------------------------

def test_multi_org_without_org_id_raises(monkeypatch):
    """multi-org deployment without INNERLIGHT_ORG_ID must raise."""
    monkeypatch.setenv("INNERLIGHT_DEPLOYMENT_MODE", "multi-org")
    monkeypatch.setenv("INNERLIGHT_ENV_ID", "prod-eu-1")
    monkeypatch.delenv("INNERLIGHT_ORG_ID", raising=False)

    with pytest.raises(ConfigurationError) as exc_info:
        load_config()
    err = exc_info.value
    assert err.env_var == "INNERLIGHT_ORG_ID"
    assert err.reason == "missing_required_env_var"


def test_multi_org_with_default_env_id_raises(monkeypatch):
    """multi-org deployment with env_id='default' must raise."""
    monkeypatch.setenv("INNERLIGHT_DEPLOYMENT_MODE", "multi-org")
    monkeypatch.setenv("INNERLIGHT_ORG_ID", "acme-corp")
    monkeypatch.delenv("INNERLIGHT_ENV_ID", raising=False)  # defaults to 'default'

    with pytest.raises(ConfigurationError) as exc_info:
        load_config()
    err = exc_info.value
    assert err.env_var == "INNERLIGHT_ENV_ID"
    assert err.reason == "invalid_env_var_value"


def test_multi_org_valid(monkeypatch):
    """multi-org deployment with all required vars set must succeed."""
    monkeypatch.setenv("INNERLIGHT_DEPLOYMENT_MODE", "multi-org")
    monkeypatch.setenv("INNERLIGHT_ORG_ID", "acme-corp")
    monkeypatch.setenv("INNERLIGHT_ENV_ID", "prod-us-east-1")

    cfg = load_config()
    assert cfg.deployment_mode == "multi-org"
    assert cfg.org_id == "acme-corp"
    assert cfg.env_id == "prod-us-east-1"


# ---------------------------------------------------------------------------
# ConfigurationError attributes
# ---------------------------------------------------------------------------

def test_config_error_attributes(monkeypatch):
    """ConfigurationError carries env_var, reason, and detail."""
    monkeypatch.setenv("INNERLIGHT_HOST", "unknown-host")
    with pytest.raises(ConfigurationError) as exc_info:
        load_config()
    err = exc_info.value
    assert hasattr(err, "env_var")
    assert hasattr(err, "reason")
    assert hasattr(err, "detail")
    assert "unknown-host" in err.detail or "INNERLIGHT_HOST" in str(err)


# ---------------------------------------------------------------------------
# to_dict() redaction
# ---------------------------------------------------------------------------

def test_config_schema_to_dict_redacts_api_token(monkeypatch):
    """ConfigSchema.to_dict() must never expose the raw api_token value."""
    monkeypatch.setenv("INNERLIGHT_API_TOKEN", "super-secret")
    cfg = load_config()
    d = cfg.to_dict()
    assert d["api_token"] == "<redacted>"
    assert "super-secret" not in str(d)


def test_config_schema_to_dict_null_api_token():
    """ConfigSchema.to_dict() returns None for api_token when not set."""
    env_keys = ["INNERLIGHT_API_TOKEN"]
    with _clean_env(*env_keys):
        cfg = load_config()
    d = cfg.to_dict()
    assert d["api_token"] is None


# ---------------------------------------------------------------------------
# validate_config() consistency
# ---------------------------------------------------------------------------

def test_validate_config_passes_on_valid_env(monkeypatch):
    """validate_config() does not raise when env vars are valid."""
    monkeypatch.setenv("INNERLIGHT_HOST", "grok")
    monkeypatch.setenv("INNERLIGHT_DELIVERY_MODE", "none")
    # Should not raise
    validate_config()


def test_validate_config_raises_on_invalid(monkeypatch):
    """validate_config() raises ConfigurationError on invalid values."""
    monkeypatch.setenv("INNERLIGHT_HOST", "totally-unknown")
    with pytest.raises(ConfigurationError):
        validate_config()


# ---------------------------------------------------------------------------
# Fail-fast guarantee: system exits on bad config (integration-style)
# ---------------------------------------------------------------------------

def test_config_error_is_runtime_error():
    """ConfigurationError must be a subclass of RuntimeError for fail-fast."""
    assert issubclass(ConfigurationError, RuntimeError)
