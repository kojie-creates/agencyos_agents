"""
Operating Model Dashboard — WQ-UNI-286
=======================================
Reports the state of the 6 SITG Level 4 operational functions.

All queries are read-only. Any module that raises on import or query
returns {"status": "error", "reason": <str>} for that function.
"""
from __future__ import annotations

from typing import Any, Dict


def _discovery_operations() -> Dict[str, Any]:
    """
    Count admission gates registered in runtime/admissibility/.

    Uses the construction_gates module gate classes as a proxy for the
    number of distinct gate types in the admissibility layer.
    """
    try:
        import importlib
        cg = importlib.import_module("runtime.admissibility.construction_gates")

        gate_classes = [
            name for name in dir(cg)
            if name.endswith("Gate") and isinstance(getattr(cg, name), type)
        ]
        # Also count the core AdmissibilityGate itself from admissibility_gate module
        count = len(gate_classes) + 1  # +1 for AdmissibilityGate in admissibility_gate.py
        return {"status": "active", "count": count}
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def _risk_control() -> Dict[str, Any]:
    """Count tier entries in the UCL Criticality Registry."""
    try:
        from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
            UCL_CRITICALITY_REGISTRY,
            CriticalityTier,
        )
        tier_counts: Dict[str, int] = {}
        for entry in UCL_CRITICALITY_REGISTRY:
            key = entry.tier.value
            tier_counts[key] = tier_counts.get(key, 0) + 1
        total = len(UCL_CRITICALITY_REGISTRY)
        return {"status": "active", "count": total, "tiers": tier_counts}
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def _lifecycle_management() -> Dict[str, Any]:
    """
    Count controls in each enforcement mode from the ShadowControlRegistry.

    shadow_graduation.GraduatedControls is not instantiated here (requires
    a live registry + event_log); instead the shadow_control_registry
    singleton is queried read-only to count per-mode controls.
    """
    try:
        from src.protocols.runtime.compliance.invariant.shadow_control_registry import (
            get_shadow_registry,
            EnforcementMode,
        )
        registry = get_shadow_registry()
        all_controls = registry.get_all_shadow_controls()  # only SHADOW-mode entries
        # For a full picture query the internal _entries dict read-only
        with registry._lock:  # noqa: SLF001 — read-only snapshot
            entries = tuple(registry._entries.values())  # noqa: SLF001

        mode_counts: Dict[str, int] = {m.value: 0 for m in EnforcementMode}
        for entry in entries:
            mode_counts[entry.mode.value] = mode_counts.get(entry.mode.value, 0) + 1

        total = len(entries)
        return {
            "status": "active",
            "count": total,
            "modes": mode_counts,
        }
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def _cryptographic_agility() -> Dict[str, Any]:
    """Return the number of cryptographic primitives from the CBOM generator."""
    try:
        from src.protocols.runtime.compliance.cbom_generator import CBOMGenerator
        gen = CBOMGenerator()
        cbom = gen.generate()
        count = len(cbom.get("components", []))
        return {"status": "active", "count": count}
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def _incident_response() -> Dict[str, Any]:
    """Count registered transports in the alert delivery transport registry."""
    try:
        from src.protocols.runtime.compliance.invariant.alert_delivery_transport import (
            load_alert_transport_registry,
        )
        entries = load_alert_transport_registry()
        return {"status": "active", "count": len(entries)}
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def _monitoring_telemetry() -> Dict[str, Any]:
    """
    Count active controls/rules in the invariant layer.

    Uses the UCL Criticality Registry as the authoritative count of
    active controls tracked in the invariant enforcement system.
    """
    try:
        from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
            UCL_CRITICALITY_REGISTRY,
        )
        count = len(UCL_CRITICALITY_REGISTRY)
        return {"status": "active", "count": count}
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def get_operating_model_status() -> Dict[str, Any]:
    """
    Return the state of the 6 SITG Level 4 operational functions.

    Returns
    -------
    dict with keys:
        discovery_operations, risk_control, lifecycle_management,
        cryptographic_agility, incident_response, monitoring_telemetry

    Each value is one of:
        {"status": "active", "count": N, ...}
        {"status": "error", "reason": "<str>"}
        {"status": "unknown"}
    """
    return {
        "discovery_operations": _discovery_operations(),
        "risk_control": _risk_control(),
        "lifecycle_management": _lifecycle_management(),
        "cryptographic_agility": _cryptographic_agility(),
        "incident_response": _incident_response(),
        "monitoring_telemetry": _monitoring_telemetry(),
    }
