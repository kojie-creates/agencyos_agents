"""
WQ-325 — Governance Isolation Boundary.

Public surface:
  - GovernanceInput            (frozen envelope dataclass)
  - make_envelope              (envelope factory)
  - admit                      (input-gate validation)
  - GovernanceIsolationViolation (rejection exception)
  - compute_hash, verify_hash  (integrity helpers)
  - Output façade getters for governed-system consumers.
"""

from .envelope import GovernanceInput, make_envelope
from .integrity import compute_hash, verify_hash, canonical_payload_bytes
from .input_gate import admit, GovernanceIsolationViolation
from .output_facade import (
    FrozenPolicy,
    FrozenOverride,
    FrozenKillSwitchState,
    active_policies,
    overrides_in_effect,
    kill_switch_state,
    current_rule_version,
)

__all__ = [
    "GovernanceInput",
    "make_envelope",
    "admit",
    "GovernanceIsolationViolation",
    "compute_hash",
    "verify_hash",
    "canonical_payload_bytes",
    "FrozenPolicy",
    "FrozenOverride",
    "FrozenKillSwitchState",
    "active_policies",
    "overrides_in_effect",
    "kill_switch_state",
    "current_rule_version",
]
