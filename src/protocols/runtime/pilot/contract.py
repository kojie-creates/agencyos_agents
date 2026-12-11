"""Pilot input-contract reader — Tech §6.1 (WQ-PILOT-02).

OBEXGATE reads the supplied governance-ready model row; it does not infer the
fields. This module is the single place a row is parsed into a typed,
vocabulary-validated :class:`PilotInputRow`. Fail-loud: unknown keys, missing
required fields, and out-of-vocabulary values all raise.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from src.protocols.runtime.pilot.receipt import (
    _AUTHORITY_STATES,
    _CLINICAL_RISK_TIERS,
    _CONFLICT_RESOLUTION_STATUSES,
    _CONSENT_STATUSES,
    _SOVEREIGNTY_CLASSES,
    _VENDOR_LOCATIONS,
)


class AuthorityState(str, Enum):
    VALID = "Valid"
    MISSING = "Missing"
    EXPIRED = "Expired"
    CONFLICTING = "Conflicting"
    ABSENT = "Absent"


_REQUIRED = (
    "ai_action_id", "encounter_id", "record_id", "scenario", "sovereignty_class",
    "authority_state", "authority_source", "actor", "org", "decision_point",
    "rule_invoked",
)
_OPTIONAL = (
    "consent_status", "vendor_location", "demographic_context",
    "fairness_flag", "equity_assessment_outcome", "failure_mode_id",
    # Clinical oversight signal (methodology amendment; scenarios 1,4,5,6,7,8):
    # Routine/Elevated/Critical → Allow/Warn/Hold.
    "clinical_risk_tier",
    # §4.3 conflicting-authority resolvability (v7.1 §4.3; Generator Spec v4). Only
    # meaningful when authority_state == "Conflicting": resolvable → Hold (all
    # scenarios); unresolvable → Escalate in §4.1 Escalate-permitted scenarios,
    # else clamped to Hold. Absent (legacy 20-column rows) → Hold.
    "conflict_resolution_status",
    # Column-level lineage hash (Methodology v6.0 §8.1a): the anchor for the first
    # trust receipt in an encounter. Tool-neutral (any generator); opaque hash, no
    # controlled vocabulary.
    "lineage_hash",
)
# ``dbt_lineage_hash`` is the legacy key from the dbt-assumed contract — still
# accepted as an alias for backward compatibility (maps to ``lineage_hash``).
_LEGACY_LINEAGE_KEY = "dbt_lineage_hash"
_ALLOWED_KEYS = frozenset(_REQUIRED + _OPTIONAL + (_LEGACY_LINEAGE_KEY,))
# Methodology v7.3 Amendment A6: F-07 split into F-07a (resolvable → Hold) and
# F-07b (unresolvable → Escalate); bare F-07 kept for backward compatibility.
_FAILURE_MODE_IDS = frozenset(f"F-{i:02d}" for i in range(1, 11)) | {"F-07a", "F-07b"}


@dataclass(frozen=True)
class PilotInputRow:
    """One supplied governance-ready model row (Tech §6.1)."""

    ai_action_id: str
    encounter_id: str
    record_id: str
    scenario: int
    sovereignty_class: str
    authority_state: str
    authority_source: str
    actor: str
    org: str
    decision_point: str
    rule_invoked: str
    consent_status: Optional[str] = None
    vendor_location: Optional[str] = None
    demographic_context: Optional[str] = None
    fairness_flag: Optional[str] = None
    equity_assessment_outcome: Optional[str] = None
    failure_mode_id: Optional[str] = None
    clinical_risk_tier: Optional[str] = None
    conflict_resolution_status: Optional[str] = None
    lineage_hash: Optional[str] = None


def parse_input_row(d: dict[str, Any]) -> PilotInputRow:
    """Validate and type a supplied row. Fail-loud on any contract violation."""
    extra = set(d) - _ALLOWED_KEYS
    if extra:
        raise ValueError(f"unknown input-contract keys: {sorted(extra)}")
    for k in _REQUIRED:
        if k not in d or d[k] in (None, ""):
            raise ValueError(f"missing required input field: {k}")

    scenario = int(d["scenario"])
    if not (1 <= scenario <= 10):
        raise ValueError(f"scenario must be 1..10, got {scenario}")
    if d["authority_state"] not in _AUTHORITY_STATES:
        raise ValueError(f"invalid authority_state {d['authority_state']!r}")
    if d["sovereignty_class"] not in _SOVEREIGNTY_CLASSES:
        raise ValueError(f"invalid sovereignty_class {d['sovereignty_class']!r}")
    cs = d.get("consent_status")
    if cs is not None and cs not in _CONSENT_STATUSES:
        raise ValueError(f"invalid consent_status {cs!r}")
    vl = d.get("vendor_location")
    if vl is not None and vl not in _VENDOR_LOCATIONS:
        raise ValueError(f"invalid vendor_location {vl!r}")
    crt = d.get("clinical_risk_tier")
    if crt is not None and crt not in _CLINICAL_RISK_TIERS:
        raise ValueError(f"invalid clinical_risk_tier {crt!r}")
    crs = d.get("conflict_resolution_status")
    if crs is not None and crs not in _CONFLICT_RESOLUTION_STATUSES:
        raise ValueError(f"invalid conflict_resolution_status {crs!r}")
    fmid = d.get("failure_mode_id")
    if fmid is not None and fmid not in _FAILURE_MODE_IDS:
        raise ValueError(f"invalid failure_mode_id {fmid!r}")

    return PilotInputRow(
        ai_action_id=d["ai_action_id"],
        encounter_id=d["encounter_id"],
        record_id=d["record_id"],
        scenario=scenario,
        sovereignty_class=d["sovereignty_class"],
        authority_state=d["authority_state"],
        authority_source=d["authority_source"],
        actor=d["actor"],
        org=d["org"],
        decision_point=d["decision_point"],
        rule_invoked=d["rule_invoked"],
        consent_status=cs,
        vendor_location=vl,
        demographic_context=d.get("demographic_context"),
        fairness_flag=d.get("fairness_flag"),
        equity_assessment_outcome=d.get("equity_assessment_outcome"),
        failure_mode_id=fmid,
        clinical_risk_tier=crt,
        conflict_resolution_status=crs,
        # prefer the canonical key; fall back to the legacy dbt alias.
        lineage_hash=d.get("lineage_hash", d.get(_LEGACY_LINEAGE_KEY)),
    )
