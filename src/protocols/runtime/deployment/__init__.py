# coding: utf-8
"""
runtime.deployment -- Infrastructure-Agnostic Deployment Guarantees (WQ-305).

Exports:
    DeploymentContract           -- frozen dataclass: declared isolation guarantees
    DeploymentMode               -- enum: single_org | multi_org
    EnvironmentMetadata          -- frozen dataclass: captured env context
    DeploymentValidationResult   -- result of startup validation
    collect_environment_metadata -- reads env vars, returns EnvironmentMetadata
    validate_deployment          -- runs all startup checks, returns result

Design constraints (must not be violated):
    - Do NOT enforce a specific infrastructure technology
    - Remain environment-agnostic: read from env vars, never from cloud SDKs
    - All checks are advisory-by-default; callers decide whether to halt
"""

from src.protocols.runtime.deployment.contract import DeploymentContract, DeploymentMode
from src.protocols.runtime.deployment.metadata import EnvironmentMetadata, collect_environment_metadata
from src.protocols.runtime.deployment.validator import DeploymentValidationResult, validate_deployment

__all__ = [
    "DeploymentContract",
    "DeploymentMode",
    "EnvironmentMetadata",
    "DeploymentValidationResult",
    "collect_environment_metadata",
    "validate_deployment",
]
