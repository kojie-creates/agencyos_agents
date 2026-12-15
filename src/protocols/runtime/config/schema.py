"""
ConfigSchema — WQ-354.

Declares every environment variable the InnerLight runtime consumes,
whether each is required or optional, expected type, and allowed values
where applicable.

Design constraints:
    - No cloud SDKs, no network calls, no I/O.
    - All fields are plain Python types; no third-party schema libraries.
    - This module may be imported at any point before startup completes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Field-level metadata
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EnvField:
    """
    Metadata for a single environment variable.

    Fields:
        env_var:        Exact environment variable name.
        required:       Whether absence of this variable is a hard error.
        allowed_values: If non-empty, the value must be one of these strings
                        (case-insensitive comparison after stripping whitespace).
                        Empty set means any non-empty value is accepted.
        description:    Human-readable description of the variable's purpose.
        default:        Default value used when not required and not set.
                        Ignored when required=True.
    """

    env_var: str
    required: bool
    description: str
    allowed_values: frozenset = field(default_factory=frozenset)
    default: Optional[str] = None


# ---------------------------------------------------------------------------
# Schema definition
# ---------------------------------------------------------------------------

#: Canonical list of all env vars consumed by the InnerLight runtime.
#: Validators iterate this sequence in declaration order.
FIELD_DEFINITIONS: tuple[EnvField, ...] = (
    EnvField(
        env_var="INNERLIGHT_ENV_ID",
        required=False,
        description=(
            "Unique identifier for this deployment instance "
            "(e.g. 'prod-us-east-1', 'staging-eu'). "
            "Required to be set to a non-'default' value in multi-org deployments. "
            "Defaults to 'default' when absent."
        ),
        default="default",
    ),
    EnvField(
        env_var="INNERLIGHT_DEPLOYMENT_MODE",
        required=False,
        description=(
            "Deployment isolation mode. "
            "Accepted values: 'single-org', 'multi-org'. "
            "Defaults to 'single-org' when absent."
        ),
        allowed_values=frozenset({"single-org", "multi-org"}),
        default="single-org",
    ),
    EnvField(
        env_var="INNERLIGHT_HOST",
        required=False,
        description=(
            "Model host shim to activate. "
            "Accepted values: 'gpt', 'grok', 'claude', 'gemini', 'llama'. "
            "Defaults to 'gpt' when absent."
        ),
        allowed_values=frozenset({"gpt", "grok", "claude", "gemini", "llama"}),
        default="gpt",
    ),
    EnvField(
        env_var="INNERLIGHT_STAGING_ROOT",
        required=False,
        description=(
            "Filesystem path used as the staging root for artifact delivery. "
            "When absent the runtime auto-detects a writable location."
        ),
    ),
    EnvField(
        env_var="INNERLIGHT_DELIVERY_MODE",
        required=False,
        description=(
            "Artifact delivery strategy. "
            "Accepted values: 'none', 'visible_path', 'host_attachment', 'download_link'. "
            "Defaults to 'none' when absent."
        ),
        allowed_values=frozenset(
            {"none", "visible_path", "host_attachment", "download_link"}
        ),
        default="none",
    ),
    EnvField(
        env_var="INNERLIGHT_VISIBLE_PATH_IS_USER_VISIBLE",
        required=False,
        description=(
            "Set to '1', 'true', 'yes', or 'on' to assert that paths under "
            "the staging root are user-visible in the current host environment."
        ),
    ),
    EnvField(
        env_var="INNERLIGHT_API_TOKEN",
        required=False,
        description=(
            "Bearer token that protects the /api/events/export endpoint. "
            "When absent, the endpoint returns 401 for all requests."
        ),
    ),
    EnvField(
        env_var="INNERLIGHT_ORG_ID",
        required=False,
        description=(
            "Primary organisation identifier for this deployment. "
            "Required at the deployment-contract level when "
            "INNERLIGHT_DEPLOYMENT_MODE=multi-org."
        ),
    ),
    EnvField(
        env_var="INNERLIGHT_ENV_TIER",
        required=False,
        description=(
            "Deployment tier for environment separation. "
            "Accepted values: 'dev', 'staging', 'prod'. "
            "Defaults to 'dev' when absent. "
            "When set to 'prod', INNERLIGHT_ENV_ID must not be 'default' and "
            "test-flagged data is rejected by TestDataGuard."
        ),
        allowed_values=frozenset({"dev", "staging", "prod"}),
        default="dev",
    ),
)


# ---------------------------------------------------------------------------
# ConfigSchema dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ConfigSchema:
    """
    Resolved configuration values after env-var validation.

    All fields hold the effective value (env var or default).
    Optional fields are None when not set and not required.
    """

    env_id: str
    deployment_mode: str
    host: str
    staging_root: Optional[str]
    delivery_mode: str
    visible_path_is_user_visible: bool
    api_token: Optional[str]
    org_id: Optional[str]
    env_tier: str = "dev"

    def to_dict(self) -> dict:
        return {
            "env_id": self.env_id,
            "deployment_mode": self.deployment_mode,
            "host": self.host,
            "staging_root": self.staging_root,
            "delivery_mode": self.delivery_mode,
            "visible_path_is_user_visible": self.visible_path_is_user_visible,
            "api_token": "<redacted>" if self.api_token else None,
            "org_id": self.org_id,
            "env_tier": self.env_tier,
        }
