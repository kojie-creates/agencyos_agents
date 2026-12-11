"""
ConfigValidator — WQ-354, WQ-366.

Validates environment variables against the ConfigSchema at startup.
Raises ConfigurationError immediately on the first missing or invalid
required variable, preventing silent misconfiguration.

Design constraints:
    - Never silently swallows missing or invalid required config.
    - Infrastructure-agnostic: only os.environ reads, no I/O, no network.
    - validate_config() is idempotent and safe to call multiple times.
    - load_config() is the primary public entry point; validate then return.

WQ-366 additions:
    - Cross-field rule: if INNERLIGHT_ENV_TIER=prod, INNERLIGHT_ENV_ID must
      not be 'default'.  Prod deployments require an explicit identity to
      prevent environment bleed.
"""

from __future__ import annotations

import os
from typing import Optional

from src.protocols.runtime.config.schema import (
    FIELD_DEFINITIONS,
    ConfigSchema,
    EnvField,
)


# ---------------------------------------------------------------------------
# Exception
# ---------------------------------------------------------------------------

class ConfigurationError(RuntimeError):
    """
    Raised when a required env var is absent or holds an invalid value.

    Attributes:
        env_var:   The environment variable that triggered the error.
        reason:    Short machine-readable reason tag.
        detail:    Human-readable description of the violation.
    """

    def __init__(self, env_var: str, reason: str, detail: str) -> None:
        self.env_var = env_var
        self.reason = reason
        self.detail = detail
        super().__init__(
            f"[config] {env_var}: {reason} — {detail}"
        )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_ENV_TRUE = frozenset({"1", "true", "yes", "on"})


def _read_env(env_var: str) -> Optional[str]:
    """Return stripped env-var value, or None when absent/empty."""
    raw = os.environ.get(env_var, "")
    stripped = raw.strip()
    return stripped if stripped else None


def _validate_field(field_def: EnvField) -> Optional[str]:
    """
    Validate a single env-var field against its EnvField definition.

    Returns the effective value (env var or default) as a string,
    or None when the field is optional and not set.

    Raises ConfigurationError on constraint violation.
    """
    value = _read_env(field_def.env_var)

    if value is None:
        if field_def.required:
            raise ConfigurationError(
                env_var=field_def.env_var,
                reason="missing_required_env_var",
                detail=(
                    f"'{field_def.env_var}' must be set. "
                    f"{field_def.description}"
                ),
            )
        return field_def.default  # may be None for optional fields with no default

    # Value is present — check against allowed_values if defined.
    if field_def.allowed_values:
        normalised = value.lower()
        if normalised not in field_def.allowed_values:
            raise ConfigurationError(
                env_var=field_def.env_var,
                reason="invalid_env_var_value",
                detail=(
                    f"'{field_def.env_var}' has value '{value}' which is not "
                    f"in the allowed set: {sorted(field_def.allowed_values)}. "
                    f"{field_def.description}"
                ),
            )
        return normalised  # return normalised (lower-cased) form

    return value


# ---------------------------------------------------------------------------
# Cross-field validation
# ---------------------------------------------------------------------------

def _validate_cross_field(
    deployment_mode: Optional[str],
    org_id: Optional[str],
    env_id: Optional[str],
    env_tier: Optional[str] = None,
) -> None:
    """
    Enforce constraints that span multiple env vars.

    - multi-org deployments must have INNERLIGHT_ORG_ID set.
    - multi-org deployments must not leave INNERLIGHT_ENV_ID as 'default'.
    - prod-tier deployments must not leave INNERLIGHT_ENV_ID as 'default'
      (WQ-366: prevents prod environment bleed).

    Raises ConfigurationError on violation.
    """
    if deployment_mode == "multi-org":
        if not org_id:
            raise ConfigurationError(
                env_var="INNERLIGHT_ORG_ID",
                reason="missing_required_env_var",
                detail=(
                    "'INNERLIGHT_ORG_ID' must be set when "
                    "INNERLIGHT_DEPLOYMENT_MODE=multi-org. "
                    "Multi-org deployments require an org_id to scope memory access."
                ),
            )

        effective_env_id = env_id if env_id else "default"
        if effective_env_id == "default":
            raise ConfigurationError(
                env_var="INNERLIGHT_ENV_ID",
                reason="invalid_env_var_value",
                detail=(
                    "'INNERLIGHT_ENV_ID' must be set to a unique deployment identifier "
                    "(not 'default') when INNERLIGHT_DEPLOYMENT_MODE=multi-org. "
                    "Using the 'default' sentinel in multi-org mode risks environment bleed "
                    "between staging and production."
                ),
            )

    # WQ-366: prod-tier deployments must have an explicit INNERLIGHT_ENV_ID.
    # This applies regardless of deployment_mode (single-org prod also needs a
    # stable identity to prevent cross-environment data contamination).
    effective_tier = env_tier if env_tier else "dev"
    if effective_tier == "prod":
        effective_env_id = env_id if env_id else "default"
        if effective_env_id == "default":
            raise ConfigurationError(
                env_var="INNERLIGHT_ENV_ID",
                reason="invalid_env_var_value",
                detail=(
                    "'INNERLIGHT_ENV_ID' must be set to a unique deployment identifier "
                    "(not 'default') when INNERLIGHT_ENV_TIER=prod. "
                    "Prod-tier deployments require an explicit environment identity to "
                    "prevent cross-environment data contamination."
                ),
            )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def validate_config() -> None:
    """
    Read every declared env var and validate against its EnvField constraints.

    Raises ConfigurationError immediately on the first violation.
    Returns None when all constraints are satisfied.

    This function is safe to call at module import time.
    """
    resolved: dict[str, Optional[str]] = {}
    for field_def in FIELD_DEFINITIONS:
        resolved[field_def.env_var] = _validate_field(field_def)

    _validate_cross_field(
        deployment_mode=resolved.get("INNERLIGHT_DEPLOYMENT_MODE"),
        org_id=resolved.get("INNERLIGHT_ORG_ID"),
        env_id=resolved.get("INNERLIGHT_ENV_ID"),
        env_tier=resolved.get("INNERLIGHT_ENV_TIER"),
    )


def load_config() -> ConfigSchema:
    """
    Validate env vars and return a fully resolved ConfigSchema.

    Raises ConfigurationError on the first constraint violation so
    startup halts with a clear, actionable error message.

    Usage at server startup:
        from src.protocols.runtime.config import load_config
        _CONFIG = load_config()   # raises on bad config — fail fast
    """
    resolved: dict[str, Optional[str]] = {}
    for field_def in FIELD_DEFINITIONS:
        resolved[field_def.env_var] = _validate_field(field_def)

    _validate_cross_field(
        deployment_mode=resolved.get("INNERLIGHT_DEPLOYMENT_MODE"),
        org_id=resolved.get("INNERLIGHT_ORG_ID"),
        env_id=resolved.get("INNERLIGHT_ENV_ID"),
        env_tier=resolved.get("INNERLIGHT_ENV_TIER"),
    )

    # Resolve bool flag for visible_path
    raw_visible = _read_env("INNERLIGHT_VISIBLE_PATH_IS_USER_VISIBLE")
    visible_path = (raw_visible or "").lower() in _ENV_TRUE

    return ConfigSchema(
        env_id=resolved["INNERLIGHT_ENV_ID"] or "default",
        deployment_mode=resolved["INNERLIGHT_DEPLOYMENT_MODE"] or "single-org",
        host=resolved["INNERLIGHT_HOST"] or "gpt",
        staging_root=resolved.get("INNERLIGHT_STAGING_ROOT"),
        delivery_mode=resolved["INNERLIGHT_DELIVERY_MODE"] or "none",
        visible_path_is_user_visible=visible_path,
        api_token=resolved.get("INNERLIGHT_API_TOKEN"),
        org_id=resolved.get("INNERLIGHT_ORG_ID"),
        env_tier=resolved.get("INNERLIGHT_ENV_TIER") or "dev",
    )
