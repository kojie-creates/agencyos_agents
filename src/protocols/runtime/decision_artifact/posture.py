"""
Sovereignty and resource-pressure posture primitives.

Defines SovereigntyPosture and ResourcePressurePosture enums plus helpers
that produce trust-receipt-compatible kwargs. Unknown is always explicit.
"""

from __future__ import annotations

from enum import Enum


class SovereigntyPosture(str, Enum):
    """Data sovereignty posture for one governed action.

    Values:
        verified:           Sovereignty constraints confirmed satisfied.
        unknown:            Sovereignty state not determined (default, never converted).
        violated:           Sovereignty constraint was violated.
        exception_approved: Sovereignty exception granted via override.
        not_applicable:     Sovereignty constraints do not apply to this action.
    """

    verified = "verified"
    unknown = "unknown"
    violated = "violated"
    exception_approved = "exception_approved"
    not_applicable = "not_applicable"


class ResourcePressurePosture(str, Enum):
    """Resource pressure posture for one governed action.

    Values:
        normal:      Resources within normal operating thresholds.
        degraded:    Resources degraded but action may proceed.
        constrained: Resources constrained; action should be held or escalated.
        denied:      Resources insufficient; action must be blocked.
        unknown:     Resource pressure not determined (default, never converted).
        emergency:   Emergency resource state; highest severity.
    """

    normal = "normal"
    degraded = "degraded"
    constrained = "constrained"
    denied = "denied"
    unknown = "unknown"
    emergency = "emergency"


def build_sovereignty_kwargs(posture: SovereigntyPosture) -> dict:
    """Return trust-receipt kwargs for a sovereignty posture.

    sovereignty_status remains as str for TrustReceipt compatibility.
    Unknown posture is passed explicitly, never silently upgraded.
    """
    return {"sovereignty_status": posture.value}


def build_resource_pressure_kwargs(posture: ResourcePressurePosture) -> dict:
    """Return trust-receipt kwargs for a resource-pressure posture.

    resource_pressure_status remains as str for TrustReceipt compatibility.
    Unknown posture is passed explicitly, never silently upgraded.
    """
    return {"resource_pressure_status": posture.value}


def build_posture_kwargs(
    sovereignty: SovereigntyPosture = SovereigntyPosture.unknown,
    resource_pressure: ResourcePressurePosture = ResourcePressurePosture.unknown,
) -> dict:
    """Return combined trust-receipt kwargs for sovereignty and resource pressure.

    Defaults to explicit unknown for both. Pass result as **kwargs to
    generate_trust_receipt or build_tca_receipt.
    """
    return {
        **build_sovereignty_kwargs(sovereignty),
        **build_resource_pressure_kwargs(resource_pressure),
    }
