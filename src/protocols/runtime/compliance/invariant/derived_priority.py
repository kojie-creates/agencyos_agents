"""
Derived Priority Computer
=========================
WQ-UNI-287 — Compute a suggested priority (P0/P1/P2/P3) from runtime signals.

This function is advisory — it never overrides the human-set priority on a
ticket. Callers consume the return value as a suggestion only.

Priority derivation rules (applied in order):
  1. Criticality tier (base): T1→P0, T2→P1, T3→P2, unknown→P3.
  2. Shadow modifier: if the control is still in SHADOW mode (not yet enforcing),
     bump one level higher (P3→P2, P2→P1, P1→P0; P0 stays P0).
  3. Regulatory deadline override: if the control maps to a regulation whose
     deadline falls within 90 days of today, force P0.

If the control_id is not in any registry, return "P3" (safest default).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    _REGISTRY_INDEX,
)
from src.protocols.runtime.compliance.invariant.shadow_control_registry import (
    EnforcementMode,
    get_shadow_registry,
)


# ---------------------------------------------------------------------------
# Regulatory deadlines
# ---------------------------------------------------------------------------

# Maps control_id → ISO date string of the relevant regulatory enforcement date.
# Only deadlines that are known and fixed are listed here.
_REGULATORY_DEADLINES: Dict[str, date] = {
    # EU AI Act — Art 6/7 high-risk system obligations (August 2026 full applicability)
    "UCL-011": date(2026, 8, 2),
    "UCL-013": date(2026, 8, 2),
    "UCL-014": date(2026, 8, 2),
    # eIDAS 2.0 — QES validity requirements
    "UCL-037": date(2026, 11, 8),
    # PQC NIST deadline (NIST post-quantum migration guidance)
    "UCL-031": date(2026, 12, 31),
}

_DEADLINE_WINDOW_DAYS = 90


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_TIER_TO_PRIORITY: Dict[CriticalityTier, str] = {
    CriticalityTier.T1: "P0",
    CriticalityTier.T2: "P1",
    CriticalityTier.T3: "P2",
}

_BUMP_UP: Dict[str, str] = {
    "P3": "P2",
    "P2": "P1",
    "P1": "P0",
    "P0": "P0",  # already highest
}


def _base_priority(control_id: str) -> str:
    """Return the base priority from the criticality tier."""
    entry = _REGISTRY_INDEX.get(control_id)
    if entry is None:
        return "P3"
    return _TIER_TO_PRIORITY.get(entry.tier, "P3")


def _is_in_shadow(control_id: str) -> bool:
    """Return True if the control is currently in SHADOW enforcement mode."""
    registry = get_shadow_registry()
    mode = registry.get_mode(control_id)
    return mode is EnforcementMode.SHADOW


def _deadline_forces_p0(control_id: str, today: date) -> bool:
    """Return True if a known regulatory deadline is within 90 days of today."""
    deadline = _REGULATORY_DEADLINES.get(control_id)
    if deadline is None:
        return False
    delta = (deadline - today).days
    return 0 <= delta <= _DEADLINE_WINDOW_DAYS


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compute_derived_priority(control_id: str, _today: date | None = None) -> str:
    """Compute a suggested priority string for *control_id*.

    Parameters
    ----------
    control_id:
        A UCL control identifier (e.g. "UCL-001").
    _today:
        Override today's date — used in tests to pin the clock.

    Returns
    -------
    str
        One of "P0", "P1", "P2", or "P3".
    """
    today = _today or date.today()

    # Step 1: base priority from tier
    priority = _base_priority(control_id)

    # Step 2: shadow modifier
    if _is_in_shadow(control_id):
        priority = _BUMP_UP[priority]

    # Step 3: regulatory deadline override
    if _deadline_forces_p0(control_id, today):
        priority = "P0"

    return priority
