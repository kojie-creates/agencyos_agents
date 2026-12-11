"""
Shadow discovery activation subpackage (WQ-UNI-3106).

Provides the activation form schema and intake function for scoped
discovery engagements. Follows the confirm-commit pattern established
in runtime.evf.intake_commit — practitioner confirmation is MANDATORY
and enforced fail-closed before any config is returned.
"""

from src.protocols.runtime.discovery.activation.schema import (
    EnvironmentScope,
    AIRuntimeInventory,
    ScanAuthorization,
    LogSources,
    IdentityFabric,
    ExistingGovernance,
    DeploymentContext,
    DiscoveryActivationConfig,
)
from src.protocols.runtime.discovery.activation.intake import submit_activation

__all__ = [
    "EnvironmentScope",
    "AIRuntimeInventory",
    "ScanAuthorization",
    "LogSources",
    "IdentityFabric",
    "ExistingGovernance",
    "DeploymentContext",
    "DiscoveryActivationConfig",
    "submit_activation",
]
