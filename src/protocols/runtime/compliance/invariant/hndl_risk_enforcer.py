"""HNDL Risk Enforcement — WQ-UNI-020.

Harvest-Now-Decrypt-Later risk identification and policy enforcement surface.
Flag long-lived data with quantum-vulnerable encryption.

This is a policy-level flagging module — it does not encrypt, decrypt, or block.
Consumes WQ-UNI-018 (lifecycle tracker) and WQ-UNI-019 (agility state).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class RiskLevel(str, Enum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# Quantum-vulnerable algorithms by risk multiplier.
# Higher multiplier = quantum computer weakens this algorithm more severely.
# AES-128/AES-256 are excluded: Grover halves effective security but
# 2^64 and 2^128 brute force remain infeasible on quantum hardware.
_QUANTUM_VULNERABLE = {
    "RSA-2048": 3,
    "RSA-4096": 2,
    "EC-P256": 3,
    "EC-P384": 2,
    "X25519": 3,
}


@dataclass(frozen=True)
class RiskCheckResult:
    data_id: str
    algorithm: str
    retention_period_days: int
    risk_level: RiskLevel
    is_quantum_vulnerable: bool
    vulnerability_multiplier: int
    recommendation: str
    flagged_at: str


def _classify_vulnerability(
    algorithm: str,
    retention_period_days: int,
) -> tuple[RiskLevel, bool, int]:
    """Return (risk_level, is_vulnerable, multiplier) for quantum-vulnerable algorithm."""
    mult = _QUANTUM_VULNERABLE[algorithm]
    ret = retention_period_days

    # Risk tiers driven by effective_days = retention_period_days * multiplier.
    # Tier boundaries are calibrated against retention × multiplier for each algorithm.
    effective = ret * mult
    if effective >= 1825:
        return RiskLevel.NONE, True, mult
    elif effective >= 1095:
        return RiskLevel.LOW, True, mult
    elif effective >= 365:
        return RiskLevel.MEDIUM, True, mult
    elif effective >= 30:
        return RiskLevel.HIGH, True, mult
    else:
        return RiskLevel.CRITICAL, True, mult


def check_encryption_risk(
    data_id: str,
    algorithm: str,
    retention_period_days: int,
) -> RiskCheckResult:
    """
    Check HNDL risk for a specific data item using a given encryption algorithm.

    Risk is driven by effective_days = retention_period_days × vulnerability_multiplier.

    Risk levels:
      CRITICAL — effective_days < 30 (immediate action required)
      HIGH     — effective_days 30–365 (urgent rollover)
      MEDIUM   — effective_days 365–1095 (begin planning)
      LOW      — effective_days 1095–1825 (monitor, 3yr rollover)
      NONE     — effective_days >= 1825 (acceptable)

    Args:
      data_id               -- identifier for the data item
      algorithm             -- encryption algorithm name (e.g., "RSA-2048", "AES-256")
      retention_period_days -- how long the data is retained

    Returns:
      RiskCheckResult with risk_level, vulnerability flags, and recommendation.
    """
    if algorithm not in _QUANTUM_VULNERABLE:
        risk_level = RiskLevel.NONE
        mult = 0
        is_vulnerable = False
    else:
        risk_level, is_vulnerable, mult = _classify_vulnerability(
            algorithm, retention_period_days
        )

    # Build recommendation
    if risk_level == RiskLevel.NONE:
        recommendation = "No action required."
    elif risk_level == RiskLevel.LOW:
        recommendation = f"Monitor {algorithm} usage. Plan PQC rollover within 3 years."
    elif risk_level == RiskLevel.MEDIUM:
        recommendation = f"Begin {algorithm} rollover planning. Prioritize high-value data."
    elif risk_level == RiskLevel.HIGH:
        recommendation = f"Urgent: {algorithm} rollover required. Consider hybrid mode now."
    else:
        recommendation = (
            f"CRITICAL: {algorithm} on long-lived data requires immediate action. "
            "Enable hybrid encryption."
        )

    return RiskCheckResult(
        data_id=data_id,
        algorithm=algorithm,
        retention_period_days=retention_period_days,
        risk_level=risk_level,
        is_quantum_vulnerable=is_vulnerable,
        vulnerability_multiplier=mult,
        recommendation=recommendation,
        flagged_at=datetime.now(timezone.utc).isoformat(),
    )


def flag_long_lived_quantum_vulnerable_data(
    inventory: list[dict],
) -> list[RiskCheckResult]:
    """
    Scan an encryption inventory for long-lived quantum-vulnerable data.

    Args:
      inventory -- list of dicts with keys: data_id (str), algorithm (str),
                   retention_period_days (int). Items missing keys are skipped.

    Returns:
      list of RiskCheckResult for items with risk_level >= MEDIUM.
    """
    results: list[RiskCheckResult] = []
    for item in inventory:
        try:
            data_id = item.get("data_id")
            algorithm = item.get("algorithm")
            retention = item.get("retention_period_days")
            if data_id is None or algorithm is None or retention is None:
                continue
            result = check_encryption_risk(data_id, algorithm, int(retention))
            if result.risk_level not in (RiskLevel.NONE, RiskLevel.LOW):
                results.append(result)
        except Exception:
            continue
    return results
