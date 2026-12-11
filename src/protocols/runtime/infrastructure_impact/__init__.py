"""
Infrastructure & Resource Impact Engine — WQ-UNI-055.

Classifies AI system compute, energy, and infrastructure externalities to
determine whether national policy obligations are triggered.

Distinct from src.protocols.runtime.resource_limits (WQ-364), which enforces execution
guardrails on the Orin runtime itself.
"""

from src.protocols.runtime.infrastructure_impact.schema import (
    InfrastructureImpactInput,
    InfrastructureImpactResult,
    InfrastructureImpactViolation,
)
from src.protocols.runtime.infrastructure_impact.engine import InfrastructureImpactEngine

__all__ = [
    "InfrastructureImpactInput",
    "InfrastructureImpactResult",
    "InfrastructureImpactViolation",
    "InfrastructureImpactEngine",
]
