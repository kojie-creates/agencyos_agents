"""WQ-PILOT-01 — tests for the pilot trust-receipt emitter (§11 24-field + §2.2 5-state)."""
import hashlib
import json

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import EnforcementState
from src.protocols.runtime.pilot.internal_bridge import to_pilot_enforcement_state
from src.protocols.runtime.pilot.receipt import (
    CANONICAL_FIELD_ORDER,
    PilotEnforcementState,
    PilotTrustReceipt,
    build_pilot_receipt,
)


# --- §2.2 enforcement_state vocabulary -------------------------------------

def test_pilot_enforcement_state_is_exact_spec_vocabulary():
    assert [s.value for s in PilotEnforcementState] == [
        "Allow", "Warn", "Hold", "Block", "Escalate",
    ]


# --- internal -> pilot adapter (total over EnforcementState) ----------------

def test_adapter_maps_every_internal_enforcement_state():
    mapping = {
        EnforcementState.ALLOWED: PilotEnforcementState.ALLOW,
        EnforcementState.EXCEPTION_ACTIVE: PilotEnforcementState.ALLOW,
        EnforcementState.BLOCKED_WITH_PATH: PilotEnforcementState.HOLD,
        EnforcementState.BLOCKED_EXCEPTION: PilotEnforcementState.ESCALATE,
        EnforcementState.BLOCKED_HARD: PilotEnforcementState.BLOCK,
    }
    for internal, expected in mapping.items():
        assert to_pilot_enforcement_state(internal) == expected
    # every member is covered (no silent gap)
    assert set(mapping) == set(EnforcementState)


def test_adapter_warn_signal_overrides_to_warn():
    # ALLOWED + warn signal => Warn (action proceeds with required oversight, §2.2)
    assert (
        to_pilot_enforcement_state(EnforcementState.ALLOWED, warn=True)
        == PilotEnforcementState.WARN
    )


def test_adapter_warn_only_valid_on_proceeding_state():
    # warn=True on a blocking internal state is incoherent -> loud error
    with pytest.raises(ValueError):
        to_pilot_enforcement_state(EnforcementState.BLOCKED_HARD, warn=True)


def test_adapter_rejects_non_enforcement_state():
    with pytest.raises(TypeError):
        to_pilot_enforcement_state("allowed")


# --- 24-field schema --------------------------------------------------------

def _base_row(**over):
    row = dict(
        receipt_id="r-1", ai_action_id="aa-1", encounter_id="enc-1",
        record_id="rec-1", scenario=1, decision_point="triage_recommendation",
        actor="system:triage-bot", org="org-test", authority_source="auth-store:rec-1",
        authority_state="Valid", sovereignty_class="Āku", rule_invoked="R-TRIAGE-1@v1",
    )
    row.update(over)
    return row


def test_canonical_field_order_is_26():
    # 24 original §11 fields + clinical_risk_tier (methodology amendment) + org (WQ-PILOT-31).
    assert len(CANONICAL_FIELD_ORDER) == 26
    assert "clinical_risk_tier" in CANONICAL_FIELD_ORDER
    assert "org" in CANONICAL_FIELD_ORDER


def test_to_dict_emits_all_canonical_keys():
    r = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row())
    d = r.to_dict()
    assert list(d.keys()) == list(CANONICAL_FIELD_ORDER)
    assert len(d) == 26


def test_required_field_names_match_spec():
    r = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row())
    for f in (
        "receipt_id", "ai_action_id", "encounter_id", "record_id", "scenario",
        "decision_point", "actor", "authority_source", "authority_state",
        "sovereignty_class", "rule_invoked", "enforcement_state", "action_taken",
        "outcome", "timestamp", "lineage_ref", "lineage_hash", "evidence_hash",
    ):
        assert f in r.to_dict()


# --- action_taken / outcome derived from enforcement_state ------------------

@pytest.mark.parametrize("state,action,outcome", [
    (PilotEnforcementState.ALLOW, "permitted", "proceeded"),
    (PilotEnforcementState.WARN, "warned", "proceeded"),
    (PilotEnforcementState.HOLD, "held", "paused"),
    (PilotEnforcementState.BLOCK, "blocked", "denied"),
    (PilotEnforcementState.ESCALATE, "escalated", "paused"),
])
def test_action_taken_and_outcome_derived(state, action, outcome):
    over = {}
    if state == PilotEnforcementState.ESCALATE:
        over["escalation_target"] = "InDA Authority Reviewer"
    r = build_pilot_receipt(enforcement_state=state, **_base_row(**over))
    assert r.action_taken == action
    assert r.outcome == outcome


def test_mismatching_action_taken_raises():
    with pytest.raises(ValueError):
        build_pilot_receipt(
            enforcement_state=PilotEnforcementState.BLOCK,
            action_taken="permitted",  # contradicts Block
            **_base_row(),
        )


def test_mismatching_outcome_raises():
    with pytest.raises(ValueError):
        build_pilot_receipt(
            enforcement_state=PilotEnforcementState.ALLOW,
            outcome="denied",  # contradicts Allow
            **_base_row(),
        )


# --- conditional fields & vocabularies --------------------------------------

def test_escalate_requires_escalation_target():
    with pytest.raises(ValueError):
        build_pilot_receipt(enforcement_state=PilotEnforcementState.ESCALATE, **_base_row())


def test_escalation_target_present_on_escalate():
    r = build_pilot_receipt(
        enforcement_state=PilotEnforcementState.ESCALATE,
        **_base_row(escalation_target="Māori Data Sovereignty Reviewer"),
    )
    assert r.to_dict()["escalation_target"] == "Māori Data Sovereignty Reviewer"


def test_conditional_consent_status_carried():
    r = build_pilot_receipt(
        enforcement_state=PilotEnforcementState.HOLD,
        **_base_row(scenario=3, consent_status="Partial", vendor_location="Domestic-Pending"),
    )
    d = r.to_dict()
    assert d["consent_status"] == "Partial"
    assert d["vendor_location"] == "Domestic-Pending"


def test_unset_conditional_fields_serialize_null():
    r = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row())
    d = r.to_dict()
    assert d["consent_status"] is None
    assert d["vendor_location"] is None
    assert d["escalation_target"] is None


@pytest.mark.parametrize("field,bad", [
    ("authority_state", "Bogus"),
    ("sovereignty_class", "Kiwi"),
])
def test_invalid_always_vocab_raises(field, bad):
    with pytest.raises(ValueError):
        build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row(**{field: bad}))


@pytest.mark.parametrize("field,bad", [
    ("consent_status", "Maybe"),
    ("vendor_location", "Mars"),
])
def test_invalid_conditional_vocab_raises(field, bad):
    with pytest.raises(ValueError):
        build_pilot_receipt(enforcement_state=PilotEnforcementState.HOLD, **_base_row(**{field: bad}))


def test_all_five_sovereignty_classes_accepted():
    for sc in ("Āku", "Ōku", "Mixed", "Ambiguous", "Reclassified"):
        r = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row(sovereignty_class=sc))
        assert r.sovereignty_class == sc


def test_all_five_authority_states_accepted():
    for a in ("Valid", "Missing", "Expired", "Conflicting", "Absent"):
        r = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row(authority_state=a))
        assert r.authority_state == a


def test_scenario_must_be_1_to_10():
    with pytest.raises(ValueError):
        build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row(scenario=11))
    with pytest.raises(ValueError):
        build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row(scenario=0))


def test_empty_required_field_raises():
    with pytest.raises(ValueError):
        build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row(receipt_id=""))


# --- hashing (§8.1 / F-03) --------------------------------------------------

def test_evidence_hash_deterministic_and_tamper_evident():
    ts = "2026-06-10T00:00:00+00:00"
    r1 = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, timestamp=ts, **_base_row())
    r2 = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, timestamp=ts, **_base_row())
    assert r1.evidence_hash == r2.evidence_hash
    # change one field -> different evidence hash
    r3 = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, timestamp=ts, **_base_row(actor="system:other"))
    assert r3.evidence_hash != r1.evidence_hash


def test_evidence_hash_excludes_self_and_lineage_hash():
    r = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row())
    d = r.to_dict()
    payload = {k: v for k, v in d.items() if k not in ("evidence_hash", "lineage_hash")}
    expected = "sha256:" + hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert r.evidence_hash == expected


def test_subsequent_lineage_hash_is_prior_evidence_hash():
    # v6.0 §8.1a: a subsequent receipt's lineage_hash is the prior receipt's
    # content hash, i.e. the prior receipt's evidence_hash.
    head = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row())
    nxt = build_pilot_receipt(
        enforcement_state=PilotEnforcementState.HOLD,
        prior_evidence_hash=head.evidence_hash,
        **_base_row(receipt_id="r-2", lineage_ref="r-1"),
    )
    assert nxt.lineage_hash == head.evidence_hash


def test_anchor_lineage_hash_binds_dbt_anchor():
    # v6.0 §8.1a: the anchor receipt's lineage_hash = sha256(lineage_ref), where
    # lineage_ref is the dbt column-level lineage hash.
    anchor = "sha256:dbt-col-lineage-abc"
    head = build_pilot_receipt(
        enforcement_state=PilotEnforcementState.ALLOW,
        **_base_row(lineage_ref=anchor),
    )
    expected = "sha256:" + hashlib.sha256(anchor.encode("utf-8")).hexdigest()
    assert head.lineage_hash == expected
    assert head.lineage_ref == anchor


# --- SC-06 independent reconstruction proxy ---------------------------------

def test_independent_reconstruction_from_dict_alone():
    r = build_pilot_receipt(
        enforcement_state=PilotEnforcementState.ESCALATE,
        **_base_row(sovereignty_class="Ōku", authority_state="Conflicting",
                    escalation_target="InDA Authority Reviewer"),
    )
    blob = json.dumps(r.to_dict())
    # a reviewer with ONLY the serialized receipt reconstructs the decision
    recon = json.loads(blob)
    assert recon["enforcement_state"] == "Escalate"
    assert recon["sovereignty_class"] == "Ōku"
    assert recon["authority_state"] == "Conflicting"
    assert recon["action_taken"] == "escalated"
    assert recon["outcome"] == "paused"
    assert recon["escalation_target"] == "InDA Authority Reviewer"
    # integrity self-check: recompute evidence_hash from the dict
    payload = {k: v for k, v in recon.items() if k not in ("evidence_hash", "lineage_hash")}
    recomputed = "sha256:" + hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert recomputed == recon["evidence_hash"]


def test_build_rejects_non_pilot_enforcement_state():
    with pytest.raises(TypeError):
        build_pilot_receipt(enforcement_state="Allow", **_base_row())  # type: ignore[arg-type]


def test_frozen_receipt_is_immutable():
    r = build_pilot_receipt(enforcement_state=PilotEnforcementState.ALLOW, **_base_row())
    with pytest.raises(Exception):
        r.receipt_id = "mutated"  # type: ignore[misc]
