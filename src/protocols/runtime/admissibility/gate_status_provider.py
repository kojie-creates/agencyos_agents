"""Standing gate-status provider for the admissibility gate set.

WQ-WIRE-01 (OPTION A): replaces the hardcoded SEED_GATES stub behind
GET /api/admissibility/status with a real, importability-derived standing
status for each gate. This reports the configured standing posture of the
real gate symbols WITHOUT requiring a per-turn AppState / evaluation context.

Standing status is derived honestly: for each gate we attempt to import its
real symbol from runtime/admissibility/. If the symbol is present, the gate
reports its default configured posture (active | monitoring). If the symbol
cannot be imported, the gate reports "unavailable" rather than a fabricated
"active". No gate class is bare-instantiated here (e.g. CapEnforcer's __init__
requires metering_store + tier_mapper), so availability is symbol-presence only.

Each entry cites a verified-real symbol (confirmed importable, WQ-WIRE-01):
  pre_routing / commit_boundary -> admissibility_gate.AdmissibilityGate
  adversarial_input            -> adversarial_input_gate.AdversarialInputGate
  external_action_hold         -> external_action_hold.ExternalActionHoldRegistry
  execution_boundary           -> execution_boundary_gate.install_execution_boundary
  cap_enforcer                 -> cap_enforcer.CapEnforcer
  queue_ingestion              -> queue_ingestion_gate.QueueIngestionGate
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass


@dataclass(frozen=True)
class GateSpec:
    """A single standing gate: its public name, the real symbol that backs it,
    and the default posture reported when that symbol is importable."""

    name: str
    module: str
    symbol: str
    default_status: str  # "active" | "monitoring"


# Registry of the 7 real admissibility gates. Each module/symbol pair was
# verified importable under WQ-WIRE-01. Do not add a gate here without a real
# backing symbol.
GATE_REGISTRY: list[GateSpec] = [
    GateSpec("pre_routing", "runtime.admissibility.admissibility_gate", "AdmissibilityGate", "active"),
    GateSpec("commit_boundary", "runtime.admissibility.admissibility_gate", "AdmissibilityGate", "active"),
    GateSpec("adversarial_input", "runtime.admissibility.adversarial_input_gate", "AdversarialInputGate", "monitoring"),
    GateSpec("external_action_hold", "runtime.admissibility.external_action_hold", "ExternalActionHoldRegistry", "monitoring"),
    GateSpec("execution_boundary", "runtime.admissibility.execution_boundary_gate", "install_execution_boundary", "active"),
    GateSpec("cap_enforcer", "runtime.admissibility.cap_enforcer", "CapEnforcer", "active"),
    GateSpec("queue_ingestion", "runtime.admissibility.queue_ingestion_gate", "QueueIngestionGate", "active"),
]


def _is_available(spec: GateSpec) -> bool:
    """Return True iff the gate's real backing symbol can be imported.

    Availability is symbol presence only -- no instantiation, since some gate
    ctors require dependencies (e.g. CapEnforcer)."""
    try:
        module = importlib.import_module(spec.module)
    except Exception:
        return False
    return hasattr(module, spec.symbol)


def gate_status() -> dict:
    """Return the standing status of every admissibility gate.

    Shape mirrors the prior endpoint contract ({"gates": [...]}) so the
    dashboard renders unchanged, but each status is now derived from the real
    gate symbol rather than a hardcoded constant."""
    gates = []
    for spec in GATE_REGISTRY:
        available = _is_available(spec)
        gates.append(
            {
                "name": spec.name,
                "status": spec.default_status if available else "unavailable",
                "symbol": f"{spec.module}.{spec.symbol}",
                "available": available,
            }
        )
    return {"gates": gates}
