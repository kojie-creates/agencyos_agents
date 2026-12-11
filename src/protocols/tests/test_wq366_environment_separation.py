"""
Tests — WQ-366: Environment Separation.

Validates:
  1. INNERLIGHT_ENV_TIER field is declared in ConfigSchema/FIELD_DEFINITIONS
     with correct allowed_values and default.
  2. ConfigSchema.env_tier is populated correctly by load_config().
  3. Cross-field rule: INNERLIGHT_ENV_TIER=prod requires INNERLIGHT_ENV_ID
     to be set to a non-'default' value.
  4. TestDataGuard blocks test-flagged data in prod; passes it in dev/staging.
  5. TestDataGuard.from_config() constructs from a ConfigSchema instance.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.config.schema import FIELD_DEFINITIONS, ConfigSchema
from src.protocols.runtime.config.validator import (
    ConfigurationError,
    _validate_cross_field,
    load_config,
)
from src.protocols.runtime.config.test_data_guard import TestDataGuard, TestDataInProductionError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_field(env_var: str):
    return next((f for f in FIELD_DEFINITIONS if f.env_var == env_var), None)


# ---------------------------------------------------------------------------
# 1. Schema field declaration
# ---------------------------------------------------------------------------

class TestEnvTierFieldDeclaration:
    def test_env_tier_field_exists(self):
        field = _find_field("INNERLIGHT_ENV_TIER")
        assert field is not None, "INNERLIGHT_ENV_TIER must be declared in FIELD_DEFINITIONS"

    def test_env_tier_allowed_values(self):
        field = _find_field("INNERLIGHT_ENV_TIER")
        assert field.allowed_values == frozenset({"dev", "staging", "prod"})

    def test_env_tier_default_is_dev(self):
        field = _find_field("INNERLIGHT_ENV_TIER")
        assert field.default == "dev"

    def test_env_tier_not_required(self):
        field = _find_field("INNERLIGHT_ENV_TIER")
        assert not field.required

    def test_config_schema_has_env_tier_field(self):
        import dataclasses
        names = {f.name for f in dataclasses.fields(ConfigSchema)}
        assert "env_tier" in names


# ---------------------------------------------------------------------------
# 2. load_config populates env_tier
# ---------------------------------------------------------------------------

class TestLoadConfigEnvTier:
    def test_default_env_tier_is_dev(self, monkeypatch):
        monkeypatch.delenv("INNERLIGHT_ENV_TIER", raising=False)
        monkeypatch.delenv("INNERLIGHT_ENV_ID", raising=False)
        monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
        config = load_config()
        assert config.env_tier == "dev"

    def test_staging_tier_loaded(self, monkeypatch):
        monkeypatch.setenv("INNERLIGHT_ENV_TIER", "staging")
        monkeypatch.delenv("INNERLIGHT_ENV_ID", raising=False)
        monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
        config = load_config()
        assert config.env_tier == "staging"

    def test_prod_tier_with_explicit_env_id(self, monkeypatch):
        monkeypatch.setenv("INNERLIGHT_ENV_TIER", "prod")
        monkeypatch.setenv("INNERLIGHT_ENV_ID", "prod-us-east-1")
        monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
        config = load_config()
        assert config.env_tier == "prod"
        assert config.env_id == "prod-us-east-1"

    def test_env_tier_in_to_dict(self, monkeypatch):
        monkeypatch.setenv("INNERLIGHT_ENV_TIER", "staging")
        monkeypatch.delenv("INNERLIGHT_ENV_ID", raising=False)
        monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
        config = load_config()
        d = config.to_dict()
        assert "env_tier" in d
        assert d["env_tier"] == "staging"

    def test_invalid_tier_raises(self, monkeypatch):
        monkeypatch.setenv("INNERLIGHT_ENV_TIER", "production")
        monkeypatch.delenv("INNERLIGHT_ENV_ID", raising=False)
        monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
        with pytest.raises(ConfigurationError) as exc_info:
            load_config()
        assert exc_info.value.env_var == "INNERLIGHT_ENV_TIER"
        assert exc_info.value.reason == "invalid_env_var_value"


# ---------------------------------------------------------------------------
# 3. Cross-field prod rule
# ---------------------------------------------------------------------------

class TestProdTierCrossFieldRule:
    def test_prod_tier_with_default_env_id_raises(self):
        with pytest.raises(ConfigurationError) as exc_info:
            _validate_cross_field(
                deployment_mode="single-org",
                org_id=None,
                env_id="default",
                env_tier="prod",
            )
        assert exc_info.value.env_var == "INNERLIGHT_ENV_ID"
        assert "prod" in exc_info.value.detail

    def test_prod_tier_with_absent_env_id_raises(self):
        with pytest.raises(ConfigurationError) as exc_info:
            _validate_cross_field(
                deployment_mode="single-org",
                org_id=None,
                env_id=None,
                env_tier="prod",
            )
        assert exc_info.value.env_var == "INNERLIGHT_ENV_ID"

    def test_prod_tier_with_explicit_env_id_passes(self):
        # Must not raise.
        _validate_cross_field(
            deployment_mode="single-org",
            org_id=None,
            env_id="prod-us-east-1",
            env_tier="prod",
        )

    def test_dev_tier_with_default_env_id_passes(self):
        # Non-prod tiers do not require an explicit env_id.
        _validate_cross_field(
            deployment_mode="single-org",
            org_id=None,
            env_id="default",
            env_tier="dev",
        )

    def test_staging_tier_with_default_env_id_passes(self):
        _validate_cross_field(
            deployment_mode="single-org",
            org_id=None,
            env_id="default",
            env_tier="staging",
        )

    def test_prod_tier_raises_via_load_config(self, monkeypatch):
        monkeypatch.setenv("INNERLIGHT_ENV_TIER", "prod")
        monkeypatch.delenv("INNERLIGHT_ENV_ID", raising=False)
        monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
        with pytest.raises(ConfigurationError) as exc_info:
            load_config()
        assert exc_info.value.env_var == "INNERLIGHT_ENV_ID"


# ---------------------------------------------------------------------------
# 4. TestDataGuard behaviour
# ---------------------------------------------------------------------------

class TestTestDataGuard:
    def test_prod_rejects_test_data(self):
        guard = TestDataGuard(env_tier="prod")
        with pytest.raises(TestDataInProductionError) as exc_info:
            guard.check(is_test=True)
        assert exc_info.value.env_tier == "prod"

    def test_prod_allows_non_test_data(self):
        guard = TestDataGuard(env_tier="prod")
        guard.check(is_test=False)  # must not raise

    def test_dev_allows_test_data(self):
        guard = TestDataGuard(env_tier="dev")
        guard.check(is_test=True)  # must not raise

    def test_staging_allows_test_data(self):
        guard = TestDataGuard(env_tier="staging")
        guard.check(is_test=True)  # must not raise

    def test_error_message_mentions_env_tier(self):
        guard = TestDataGuard(env_tier="prod")
        with pytest.raises(TestDataInProductionError) as exc_info:
            guard.check(is_test=True)
        assert "prod" in str(exc_info.value)

    def test_guard_is_frozen(self):
        guard = TestDataGuard(env_tier="prod")
        with pytest.raises(Exception):
            guard.env_tier = "dev"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 5. TestDataGuard.from_config
# ---------------------------------------------------------------------------

class TestTestDataGuardFromConfig:
    def test_from_config_uses_env_tier(self, monkeypatch):
        monkeypatch.setenv("INNERLIGHT_ENV_TIER", "staging")
        monkeypatch.delenv("INNERLIGHT_ENV_ID", raising=False)
        monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
        from src.protocols.runtime.config.validator import load_config
        config = load_config()
        guard = TestDataGuard.from_config(config)
        assert guard.env_tier == "staging"

    def test_from_config_prod_rejects(self, monkeypatch):
        monkeypatch.setenv("INNERLIGHT_ENV_TIER", "prod")
        monkeypatch.setenv("INNERLIGHT_ENV_ID", "prod-eu-west-1")
        monkeypatch.delenv("INNERLIGHT_DEPLOYMENT_MODE", raising=False)
        from src.protocols.runtime.config.validator import load_config
        config = load_config()
        guard = TestDataGuard.from_config(config)
        with pytest.raises(TestDataInProductionError):
            guard.check(is_test=True)

    def test_from_config_falls_back_to_dev_when_attr_missing(self):
        class FakeConfig:
            pass
        guard = TestDataGuard.from_config(FakeConfig())
        assert guard.env_tier == "dev"
        guard.check(is_test=True)  # dev — must not raise
