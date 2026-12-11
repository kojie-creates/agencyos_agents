"""
EnvironmentMetadata - WQ-305.

Collects environment context at startup from environment variables.
Infrastructure-agnostic: no cloud SDKs, no provider-specific imports.

Environment variables read:
    INNERLIGHT_ENV_ID         - unique identifier for this deployment instance
                                (e.g. "prod-us-east-1", "staging-eu"). Defaults
                                to "default" when not set.
    INNERLIGHT_DEPLOYMENT_MODE - "single-org" or "multi-org". Defaults to
                                "single-org" when not set.
    INNERLIGHT_ORG_ID         - primary org identifier for this deployment.
                                Required in multi-org mode; optional otherwise.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from src.protocols.runtime.deployment.contract import DeploymentMode


@dataclass(frozen=True)
class EnvironmentMetadata:
    """
    Captured deployment environment context.

    Fields:
        environment_id:    Unique identifier for this deployment instance.
        deployment_mode:   DeploymentMode enum value.
        org_id:            Primary org_id for this deployment, or None when
                           not set (allowed in single-org mode).
    """

    environment_id: str
    deployment_mode: DeploymentMode
    org_id: str | None

    def to_dict(self) -> dict:
        return {
            "environment_id": self.environment_id,
            "deployment_mode": self.deployment_mode.value,
            "org_id": self.org_id,
        }


def collect_environment_metadata() -> EnvironmentMetadata:
    """
    Read deployment environment variables and return an EnvironmentMetadata.

    Never raises - missing or unrecognised values are substituted with safe
    defaults so that startup is not blocked by misconfigured env vars. The
    validator (validate_deployment) is responsible for rejecting invalid
    configurations after metadata is collected.
    """
    env_id = os.environ.get("INNERLIGHT_ENV_ID", "").strip() or "default"

    raw_mode = os.environ.get("INNERLIGHT_DEPLOYMENT_MODE", "").strip().lower()
    try:
        mode = DeploymentMode(raw_mode)
    except ValueError:
        mode = DeploymentMode.single_org

    org_id_raw = os.environ.get("INNERLIGHT_ORG_ID", "").strip()
    org_id = org_id_raw if org_id_raw else None

    return EnvironmentMetadata(
        environment_id=env_id,
        deployment_mode=mode,
        org_id=org_id,
    )
