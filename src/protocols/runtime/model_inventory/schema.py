"""
Model Inventory Schema — WQ-UNI-004.

Defines RiskTier, ModelStatus enumerations and the ModelRecord frozen
dataclass used throughout the model inventory layer.
"""
# WQ-UNI-004
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class RiskTier(str, Enum):
    """Risk classification for a registered model."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ModelStatus(str, Enum):
    """Lifecycle status of a registered model."""

    ACTIVE = "active"
    DEPRECATED = "deprecated"
    RETIRED = "retired"


@dataclass(frozen=True)
class ModelRecord:
    """
    Immutable record representing a registered AI model.

    Fields
    ------
    model_id : str
        Unique identifier for the model (e.g. ``"openai/gpt-4o"``).
    name : str
        Human-readable display name.
    provider : str
        Organisation or service that supplies the model.
    version : str
        Semantic or provider-assigned version string.
    registered_at : str
        ISO 8601 datetime string recording when the model was first
        registered in the inventory.
    risk_tier : RiskTier
        Governance risk classification.
    frameworks : list[str]
        Regulatory or compliance frameworks this model is bound to
        (e.g. ``["EU-AI-Act", "NIST-RMF"]``).
    status : ModelStatus
        Current lifecycle status.
    version_hash : Optional[str]
        Cryptographic digest identifying this exact model version. Set by
        ``runtime.reflect.model_refresh.ModelRefreshGovernance.attest`` when
        a new version is recorded. Defaults to ``None`` for records whose
        hash has not yet been attested. WQ-UNI-3151.
    """

    model_id: str
    name: str
    provider: str
    version: str
    registered_at: str          # ISO8601 datetime string
    risk_tier: RiskTier
    frameworks: list[str]
    status: ModelStatus
    version_hash: Optional[str] = None  # WQ-UNI-3151
