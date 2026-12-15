"""
InfrastructureImpactEngine — WQ-UNI-055.

Responsibilities:
  - Validate all fields of InfrastructureImpactInput against their declared
    enumerations before any classification takes place.
  - Derive impact_level deterministically from compute_scale and energy_tier
    using a lookup table — no heuristics, no inference.
  - Elevate impact_level by one step when infrastructure_sectors contains any
    of the designated elevation sectors.
  - Derive triggered_policy_domains and national_policy_flags from the final
    impact_level and the sectors present in the input.
  - Assign a unique trace_id to every result for auditability and replay.
  - Propagate evaluated_at from input to output to preserve temporal validity.

Design decisions:
  - evaluate() never raises — unknown/invalid inputs return impact_level
    "critical" as a conservative fail-safe rather than silently succeeding.
    This differs from check(), which raises InfrastructureImpactViolation on
    any invalid input so callers that require strict validation can use it.
  - Classification is entirely table-driven. Adding a new compute_scale or
    energy_tier requires only a table update, not logic changes.
  - The engine is stateless: no mutable fields, safe for concurrent use.
  - trace_id is derived deterministically from system_id + evaluated_at +
    a hash of the classified fields so replaying identical inputs yields
    identical trace_ids.
"""

from __future__ import annotations

import hashlib
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.infrastructure_impact.schema import (
    ELEVATION_SECTORS,
    VALID_COMPUTE_SCALES,
    VALID_ENERGY_TIERS,
    VALID_IMPACT_LEVELS,
    VALID_INFRASTRUCTURE_SECTORS,
    InfrastructureImpactInput,
    InfrastructureImpactResult,
    InfrastructureImpactViolation,
)


# ---------------------------------------------------------------------------
# Impact classification table
# Maps (compute_scale, energy_tier) -> base impact_level index
# Indices correspond to VALID_IMPACT_LEVELS: 0=none, 1=low, 2=significant, 3=critical
# ---------------------------------------------------------------------------

_BASE_IMPACT_TABLE: Dict[Tuple[str, str], int] = {
    ("small",      "negligible"): 0,  # none
    ("small",      "low"):        0,  # none
    ("small",      "moderate"):   1,  # low
    ("small",      "high"):       1,  # low
    ("small",      "critical"):   1,  # low
    ("medium",     "negligible"): 1,  # low
    ("medium",     "low"):        1,  # low
    ("medium",     "moderate"):   1,  # low
    ("medium",     "high"):       1,  # low
    ("medium",     "critical"):   1,  # low
    ("large",      "negligible"): 2,  # significant
    ("large",      "low"):        2,  # significant
    ("large",      "moderate"):   2,  # significant
    ("large",      "high"):       3,  # critical
    ("large",      "critical"):   3,  # critical
    ("hyperscale", "negligible"): 3,  # critical
    ("hyperscale", "low"):        3,  # critical
    ("hyperscale", "moderate"):   3,  # critical
    ("hyperscale", "high"):       3,  # critical
    ("hyperscale", "critical"):   3,  # critical
}

# ---------------------------------------------------------------------------
# Policy domain and flag derivation
# ---------------------------------------------------------------------------

_POLICY_DOMAINS_BY_IMPACT: Dict[str, List[str]] = {
    "none":        [],
    "low":         ["resource_efficiency"],
    "significant": ["resource_efficiency", "national_infrastructure_policy"],
    "critical":    ["resource_efficiency", "national_infrastructure_policy",
                    "strategic_asset_oversight"],
}

_SECTOR_POLICY_FLAGS: Dict[str, List[str]] = {
    "energy":    ["energy_security_act", "critical_energy_infrastructure"],
    "transport": ["transport_resilience_policy"],
    "health":    ["health_infrastructure_protection"],
    "finance":   ["financial_system_resilience"],
    "water":     ["water_security_regulation"],
    "telecom":   ["telecommunications_resilience_framework"],
    "defence":   ["defence_critical_systems_policy", "national_security_review"],
}

_IMPACT_LEVEL_BASE_FLAGS: Dict[str, List[str]] = {
    "none":        [],
    "low":         ["resource_impact_disclosure"],
    "significant": ["resource_impact_disclosure", "infrastructure_impact_notification"],
    "critical":    ["resource_impact_disclosure", "infrastructure_impact_notification",
                    "strategic_review_required"],
}


def _derive_trace_id(
    system_id: str,
    impact_level: str,
    evaluated_at: str,
    sectors: List[str],
) -> str:
    """Deterministic trace_id derived from evaluation inputs and result."""
    raw = f"{system_id}|{impact_level}|{evaluated_at}|{','.join(sorted(sectors))}"
    return "iie-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _validate_input(inp: InfrastructureImpactInput) -> Optional[str]:
    """
    Validate all fields of inp. Returns None if valid, or an error reason string.
    """
    if not inp.system_id or not inp.system_id.strip():
        return "system_id must be a non-empty string"
    if inp.compute_scale not in VALID_COMPUTE_SCALES:
        return (
            f"compute_scale '{inp.compute_scale}' is not recognised; "
            f"valid values: {sorted(VALID_COMPUTE_SCALES)}"
        )
    if inp.energy_tier not in VALID_ENERGY_TIERS:
        return (
            f"energy_tier '{inp.energy_tier}' is not recognised; "
            f"valid values: {sorted(VALID_ENERGY_TIERS)}"
        )
    unknown_sectors = [
        s for s in inp.infrastructure_sectors
        if s not in VALID_INFRASTRUCTURE_SECTORS
    ]
    if unknown_sectors:
        return (
            f"infrastructure_sectors contains unrecognised values: {unknown_sectors}; "
            f"valid values: {sorted(VALID_INFRASTRUCTURE_SECTORS)}"
        )
    if not inp.evaluated_at or not inp.evaluated_at.strip():
        return "evaluated_at must be a non-empty ISO-8601 timestamp string"
    return None


def _classify(inp: InfrastructureImpactInput) -> InfrastructureImpactResult:
    """
    Core classification logic. Caller is responsible for ensuring inp is valid.
    """
    # Base impact index from table
    base_idx = _BASE_IMPACT_TABLE[(inp.compute_scale, inp.energy_tier)]

    # Sector elevation: elevate by one step if any elevation sector is present
    elevation_sectors_present = [
        s for s in inp.infrastructure_sectors if s in ELEVATION_SECTORS
    ]
    if elevation_sectors_present:
        base_idx = min(base_idx + 1, len(VALID_IMPACT_LEVELS) - 1)

    impact_level = VALID_IMPACT_LEVELS[base_idx]

    # Policy domains
    triggered_policy_domains = list(_POLICY_DOMAINS_BY_IMPACT[impact_level])

    # National policy flags: base flags + sector-specific flags
    national_policy_flags: List[str] = list(_IMPACT_LEVEL_BASE_FLAGS[impact_level])
    seen_flags = set(national_policy_flags)
    for sector in sorted(inp.infrastructure_sectors):  # sorted for determinism
        for flag in _SECTOR_POLICY_FLAGS.get(sector, []):
            if flag not in seen_flags:
                national_policy_flags.append(flag)
                seen_flags.add(flag)

    trace_id = _derive_trace_id(
        inp.system_id, impact_level, inp.evaluated_at, inp.infrastructure_sectors
    )

    return InfrastructureImpactResult(
        system_id=inp.system_id,
        impact_level=impact_level,
        triggered_policy_domains=triggered_policy_domains,
        national_policy_flags=national_policy_flags,
        evaluated_at=inp.evaluated_at,
        trace_id=trace_id,
    )


class InfrastructureImpactEngine:
    """
    Stateless governance classification engine for AI system infrastructure
    externalities.

    Usage (non-raising path):
        engine = InfrastructureImpactEngine()
        result = engine.evaluate(inp)
        if result.impact_level == "critical":
            trigger_strategic_review(result)

    Usage (raising path):
        engine = InfrastructureImpactEngine()
        try:
            result = engine.check(inp)
        except InfrastructureImpactViolation as exc:
            return error_response(exc.reason)
    """

    def evaluate(self, inp: InfrastructureImpactInput) -> InfrastructureImpactResult:
        """
        Evaluate infrastructure impact and return a result.

        Never raises. Unknown or invalid field values in inp are treated as a
        conservative critical impact to avoid silent under-classification.

        Args:
          inp -- InfrastructureImpactInput describing the AI system

        Returns:
          InfrastructureImpactResult with deterministic classification
        """
        error = _validate_input(inp)
        if error:
            # Conservative fail-safe: invalid inputs classify as critical
            trace_id = _derive_trace_id(
                inp.system_id if inp.system_id else "unknown",
                "critical",
                inp.evaluated_at if inp.evaluated_at else "unknown",
                inp.infrastructure_sectors if isinstance(inp.infrastructure_sectors, list) else [],
            )
            return InfrastructureImpactResult(
                system_id=inp.system_id if inp.system_id else "unknown",
                impact_level="critical",
                triggered_policy_domains=list(
                    _POLICY_DOMAINS_BY_IMPACT["critical"]
                ),
                national_policy_flags=list(
                    _IMPACT_LEVEL_BASE_FLAGS["critical"]
                ),
                evaluated_at=inp.evaluated_at if inp.evaluated_at else "unknown",
                trace_id=trace_id,
            )
        return _classify(inp)

    def check(self, inp: InfrastructureImpactInput) -> InfrastructureImpactResult:
        """
        Validate inputs and evaluate infrastructure impact.

        Raises InfrastructureImpactViolation if any field is missing,
        unrecognised, or results in an indeterminate state.

        Args:
          inp -- InfrastructureImpactInput describing the AI system

        Returns:
          InfrastructureImpactResult with deterministic classification

        Raises:
          InfrastructureImpactViolation -- if inp fails validation
        """
        error = _validate_input(inp)
        if error:
            raise InfrastructureImpactViolation(error)
        return _classify(inp)
