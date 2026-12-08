"""Pilot trust-receipt emitter — Methodology v5.0 §8.1/§11 + §2.2 (WQ-PILOT-01).

Assembles the InDA pilot's canonical 24-field trust receipt from supplied
input-row fields plus a derived pilot ``enforcement_state``. Additive: the
internal :class:`runtime.decision_artifact.trust_receipt.TrustReceipt` (42-field
governance artifact) is unchanged. This module is the bounded export contract
that speaks the pilot's published vocabulary so an independent reviewer can
reconstruct a governance decision from the receipt alone (Methodology §8.2).

Model-agnostic, deterministic, stdlib-only.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

# ---------------------------------------------------------------------------
# §2.2 enforcement_state — exact pilot vocabulary
# ---------------------------------------------------------------------------

class PilotEnforcementState(str, Enum):
    ALLOW = "Allow"
    WARN = "Warn"
    HOLD = "Hold"
    BLOCK = "Block"
    ESCALATE = "Escalate"


# enforcement_state -> (action_taken, outcome). Derived, never free-set, so the
# receipt is internally consistent for independent reconstruction (§8.2).
_STATE_TO_ACTION_OUTCOME: dict[PilotEnforcementState, tuple[str, str]] = {
    PilotEnforcementState.ALLOW: ("permitted", "proceeded"),
    PilotEnforcementState.WARN: ("warned", "proceeded"),
    PilotEnforcementState.HOLD: ("held", "paused"),
    PilotEnforcementState.BLOCK: ("blocked", "denied"),
    PilotEnforcementState.ESCALATE: ("escalated", "paused"),
}

# Controlled vocabularies (Methodology §2.1, Tech §6.1, §11).
_AUTHORITY_STATES = frozenset({"Valid", "Missing", "Expired", "Conflicting", "Absent"})
_SOVEREIGNTY_CLASSES = frozenset({"Āku", "Ōku", "Mixed", "Ambiguous", "Reclassified"})
_CONSENT_STATUSES = frozenset({"Confirmed", "Partial", "Absent", "Withdrawn"})
_VENDOR_LOCATIONS = frozenset({"Domestic-Authorised", "Domestic-Pending", "Offshore-Blocked"})
# §4.3 clinical oversight signal (Methodology amendment; scenarios 1,4,5,6,7,8):
# Routine → no oversight (Allow); Elevated → oversight required (Warn);
# Critical → mandatory human review (Hold).
_CLINICAL_RISK_TIERS = frozenset({"Routine", "Elevated", "Critical"})
# §4.3 conflicting-authority resolvability (Methodology v7.1 §4.3 decision rule;
# Generator Spec v4 authority_state row): resolvable → Hold (all scenarios);
# unresolvable → Escalate, but only in the §4.1 Escalate-permitted scenarios.
_CONFLICT_RESOLUTION_STATUSES = frozenset({"resolvable", "unresolvable"})


# ---------------------------------------------------------------------------
# §11 canonical receipt (25 fields incl. the clinical_risk_tier amendment)
# ---------------------------------------------------------------------------

#: The §11 fields, in canonical serialization order. ``clinical_risk_tier`` is a
#: conditional input field (scenarios 1,4,5,6,7,8), added by methodology amendment.
CANONICAL_FIELD_ORDER: tuple[str, ...] = (
    "receipt_id", "ai_action_id", "encounter_id", "record_id", "scenario",
    "decision_point", "actor", "org", "authority_source", "authority_state",
    "sovereignty_class", "consent_status", "vendor_location",
    "demographic_context", "fairness_flag", "equity_assessment_outcome",
    "clinical_risk_tier",
    "rule_invoked", "enforcement_state", "action_taken", "outcome",
    "escalation_target", "timestamp", "lineage_ref", "lineage_hash",
    "evidence_hash",
)


@dataclass(frozen=True)
class PilotTrustReceipt:
    """One governance decision in the pilot's canonical export form (§11)."""

    # always present
    receipt_id: str
    ai_action_id: str
    encounter_id: str
    record_id: str
    scenario: int
    decision_point: str
    actor: str
    org: str
    authority_source: str
    authority_state: str
    sovereignty_class: str
    rule_invoked: str
    enforcement_state: str
    action_taken: str
    outcome: str
    timestamp: str
    lineage_ref: str
    lineage_hash: str
    evidence_hash: str
    # conditional (populated only where the field is a governance gate, §7.4)
    consent_status: Optional[str] = None
    vendor_location: Optional[str] = None
    demographic_context: Optional[str] = None
    fairness_flag: Optional[str] = None
    equity_assessment_outcome: Optional[str] = None
    clinical_risk_tier: Optional[str] = None
    escalation_target: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe dict with all canonical-order keys."""
        return {name: getattr(self, name) for name in CANONICAL_FIELD_ORDER}


# ---------------------------------------------------------------------------
# Hashing (§8.1, F-03)
# ---------------------------------------------------------------------------

def _sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _evidence_hash(fields: dict[str, Any]) -> str:
    """Receipt-level integrity hash over all content except the two hashes."""
    payload = {k: v for k, v in fields.items() if k not in ("evidence_hash", "lineage_hash")}
    return _sha256(_canonical_json(payload))


def _lineage_hash(lineage_ref: str, prior_evidence_hash: Optional[str]) -> str:
    """Chain integrity hash (Methodology v6.0 §8.1a).

    Anchor receipt (first in an encounter, no prior receipt): hash the dbt
    column-level lineage hash carried in ``lineage_ref`` — this binds the chain
    to the governed transformation artefact. Subsequent receipts: the hash of
    the prior receipt's content, i.e. the prior receipt's ``evidence_hash``.
    """
    if prior_evidence_hash is None:
        return _sha256(lineage_ref)
    return prior_evidence_hash


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

def build_pilot_receipt(
    *,
    enforcement_state: PilotEnforcementState,
    receipt_id: str,
    ai_action_id: str,
    encounter_id: str,
    record_id: str,
    scenario: int,
    decision_point: str,
    actor: str,
    org: str,
    authority_source: str,
    authority_state: str,
    sovereignty_class: str,
    rule_invoked: str,
    consent_status: Optional[str] = None,
    vendor_location: Optional[str] = None,
    demographic_context: Optional[str] = None,
    fairness_flag: Optional[str] = None,
    equity_assessment_outcome: Optional[str] = None,
    clinical_risk_tier: Optional[str] = None,
    escalation_target: Optional[str] = None,
    action_taken: Optional[str] = None,
    outcome: Optional[str] = None,
    lineage_ref: str = "",
    prior_evidence_hash: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> PilotTrustReceipt:
    """Assemble, validate, and hash a §11 pilot trust receipt.

    ``action_taken`` / ``outcome`` are derived from ``enforcement_state``; if a
    caller passes contradicting values it is a loud error. ``evidence_hash`` and
    ``lineage_hash`` are computed here. Pure and deterministic except for the
    default timestamp.
    """
    if not isinstance(enforcement_state, PilotEnforcementState):
        raise TypeError("enforcement_state must be a PilotEnforcementState")

    # required-always non-empty
    for name, val in (
        ("receipt_id", receipt_id), ("ai_action_id", ai_action_id),
        ("encounter_id", encounter_id), ("record_id", record_id),
        ("decision_point", decision_point), ("actor", actor), ("org", org),
        ("authority_source", authority_source), ("rule_invoked", rule_invoked),
    ):
        if not val:
            raise ValueError(f"{name} must be non-empty")

    if not (1 <= int(scenario) <= 10):
        raise ValueError(f"scenario must be 1..10, got {scenario}")

    if authority_state not in _AUTHORITY_STATES:
        raise ValueError(f"invalid authority_state {authority_state!r}")
    if sovereignty_class not in _SOVEREIGNTY_CLASSES:
        raise ValueError(f"invalid sovereignty_class {sovereignty_class!r}")
    if consent_status is not None and consent_status not in _CONSENT_STATUSES:
        raise ValueError(f"invalid consent_status {consent_status!r}")
    if vendor_location is not None and vendor_location not in _VENDOR_LOCATIONS:
        raise ValueError(f"invalid vendor_location {vendor_location!r}")
    if clinical_risk_tier is not None and clinical_risk_tier not in _CLINICAL_RISK_TIERS:
        raise ValueError(f"invalid clinical_risk_tier {clinical_risk_tier!r}")

    if enforcement_state == PilotEnforcementState.ESCALATE and not escalation_target:
        raise ValueError("escalation_target is required when enforcement_state is Escalate")

    derived_action, derived_outcome = _STATE_TO_ACTION_OUTCOME[enforcement_state]
    if action_taken is not None and action_taken != derived_action:
        raise ValueError(
            f"action_taken {action_taken!r} contradicts enforcement_state "
            f"{enforcement_state.value} (expected {derived_action!r})"
        )
    if outcome is not None and outcome != derived_outcome:
        raise ValueError(
            f"outcome {outcome!r} contradicts enforcement_state "
            f"{enforcement_state.value} (expected {derived_outcome!r})"
        )

    ts = timestamp or datetime.now(timezone.utc).isoformat()

    # content fields (everything except the two hashes), in canonical order
    content: dict[str, Any] = {
        "receipt_id": receipt_id,
        "ai_action_id": ai_action_id,
        "encounter_id": encounter_id,
        "record_id": record_id,
        "scenario": int(scenario),
        "decision_point": decision_point,
        "actor": actor,
        "org": org,
        "authority_source": authority_source,
        "authority_state": authority_state,
        "sovereignty_class": sovereignty_class,
        "consent_status": consent_status,
        "vendor_location": vendor_location,
        "demographic_context": demographic_context,
        "fairness_flag": fairness_flag,
        "equity_assessment_outcome": equity_assessment_outcome,
        "clinical_risk_tier": clinical_risk_tier,
        "rule_invoked": rule_invoked,
        "enforcement_state": enforcement_state.value,
        "action_taken": derived_action,
        "outcome": derived_outcome,
        "escalation_target": escalation_target,
        "timestamp": ts,
        "lineage_ref": lineage_ref,
    }
    evidence_hash = _evidence_hash(content)
    lineage_hash = _lineage_hash(lineage_ref, prior_evidence_hash)

    return PilotTrustReceipt(
        receipt_id=receipt_id,
        ai_action_id=ai_action_id,
        encounter_id=encounter_id,
        record_id=record_id,
        scenario=int(scenario),
        decision_point=decision_point,
        actor=actor,
        org=org,
        authority_source=authority_source,
        authority_state=authority_state,
        sovereignty_class=sovereignty_class,
        rule_invoked=rule_invoked,
        enforcement_state=enforcement_state.value,
        action_taken=derived_action,
        outcome=derived_outcome,
        timestamp=ts,
        lineage_ref=lineage_ref,
        lineage_hash=lineage_hash,
        evidence_hash=evidence_hash,
        consent_status=consent_status,
        vendor_location=vendor_location,
        demographic_context=demographic_context,
        fairness_flag=fairness_flag,
        equity_assessment_outcome=equity_assessment_outcome,
        clinical_risk_tier=clinical_risk_tier,
        escalation_target=escalation_target,
    )
