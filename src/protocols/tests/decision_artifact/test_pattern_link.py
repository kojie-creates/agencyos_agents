"""WQ-LEARN-04 — tests for the decision-receipt -> PatternSignature link.

Covers REQ-LEARN-04-002..011. The two non-negotiable gates are:
  * REQ-LEARN-04-007 STABILITY — same receipt -> identical dimension_key + kind,
    including after a store.write_receipt / get_receipt round-trip.
  * REQ-LEARN-04-008 CHAIN-INTEGRITY — verify_chain() == [] after deriving
    signatures over a real store with real receipts.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.pattern_link import (
    classify_kind,
    resolve_signature,
)
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    LocalReceipt,
    ReceiptDecision,
    ReceiptStatus,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore
from src.protocols.runtime.governance.infrastructure.pattern_signature import (
    PatternKind,
    PatternSignature,
    compute_dimension_key,
)


# --------------------------------------------------------------------- builders
def make_receipt(rid: str = "r-1", **overrides) -> LocalReceipt:
    """A baseline well-formed receipt that classifies as the fallthrough
    (adapter_evidence_gap): system_observed evidence, consent present, no
    override, non-stale, decision != hold."""
    base = dict(
        receipt_id=rid,
        layer_id="layer-A",
        action_hash="ah-" + rid,
        action_type="email_send",
        decision=ReceiptDecision.allow,
        policy_version="v1",
        policy_hash="ph-1",
        evaluator_id="eval-1",
        device_site_id="site-1",
        evidence_origin="system_observed",
        consent_hash="consent-xyz",
        status=ReceiptStatus.local_provisional,
        user_override=False,
    )
    base.update(overrides)
    return LocalReceipt(**base)


@pytest.fixture()
def store(tmp_path):
    return LocalReceiptStore(tmp_path / "receipts.sqlite")


# --------------------------------------------------------------------- REQ-002
def test_classify_priority_model_derived_wins_over_consent_and_override():
    # Matches model_derived AND consent_gap AND override -> highest priority wins.
    r = make_receipt(
        evidence_origin="model_derived",
        consent_hash=None,
        user_override=True,
    )
    assert classify_kind(r) is PatternKind.model_derived_only_evidence


def test_classify_consent_gap_when_not_model_derived():
    r = make_receipt(consent_hash=None, user_override=True)
    assert classify_kind(r) is PatternKind.consent_gap


def test_classify_override_when_consent_present_and_not_model_derived():
    r = make_receipt(user_override=True)
    assert classify_kind(r) is PatternKind.override_frequency


def test_classify_stale_when_no_higher_predicate():
    r = make_receipt(status=ReceiptStatus.stale)
    assert classify_kind(r) is PatternKind.stale_lan_receipt


def test_classify_policy_pack_hold():
    r = make_receipt(decision=ReceiptDecision.hold)
    assert classify_kind(r) is PatternKind.policy_pack_hold


def test_classify_fallthrough_adapter_evidence_gap():
    assert classify_kind(make_receipt()) is PatternKind.adapter_evidence_gap


def test_classify_never_returns_rule_drift_across_all_decisions_and_status():
    for decision in ReceiptDecision:
        for status in ReceiptStatus:
            for origin in (
                "human_attested",
                "system_observed",
                "model_derived",
                "external_signed",
            ):
                for override in (True, False):
                    for consent in (None, "c"):
                        r = make_receipt(
                            decision=decision,
                            status=status,
                            evidence_origin=origin,
                            user_override=override,
                            consent_hash=consent,
                        )
                        assert classify_kind(r) is not PatternKind.rule_drift


# --------------------------------------------------------------------- REQ-003/004/005
def test_dimensions_use_compute_dimension_key_exactly():
    r = make_receipt()
    sig = resolve_signature(r)
    expected = compute_dimension_key(
        {
            "kind": PatternKind.adapter_evidence_gap.value,
            "action_type": "email_send",
            "decision": "allow",
            "evidence_origin": "system_observed",
            "policy_version": "v1",
        }
    )
    assert sig.dimension_key == expected


def test_labels_are_action_decision_evidence_only():
    r = make_receipt(decision=ReceiptDecision.deny, evidence_origin="human_attested")
    sig = resolve_signature(r)
    assert sig.dimension_labels == ("email_send", "deny", "human_attested")
    # decision_reason / consent_hash never appear in labels.
    assert "consent-xyz" not in sig.dimension_labels


def test_source_ref_prefix():
    sig = resolve_signature(make_receipt("abc"))
    assert sig.source_ref == "decision_receipt:abc"


# --------------------------------------------------------------------- REQ-007
def test_stability_same_receipt_same_signature_twice():
    r = make_receipt()
    a = resolve_signature(r)
    b = resolve_signature(r)
    assert a.dimension_key == b.dimension_key
    assert a.kind == b.kind


def test_stability_after_store_round_trip(store):
    r = make_receipt("rt-1", decision=ReceiptDecision.hold)
    direct = resolve_signature(r)
    store.write_receipt(r)
    round_tripped = resolve_signature("rt-1", store=store)
    assert round_tripped is not None
    assert round_tripped.dimension_key == direct.dimension_key
    assert round_tripped.kind == direct.kind is PatternKind.policy_pack_hold
    assert round_tripped.dimension_labels == direct.dimension_labels
    assert round_tripped.source_ref == direct.source_ref


# --------------------------------------------------------------------- REQ-008
def test_chain_integrity_intact_after_deriving_signatures(store):
    receipts = [
        make_receipt("c-1"),
        make_receipt("c-2", decision=ReceiptDecision.hold),
        make_receipt("c-3", evidence_origin="model_derived"),
        make_receipt("c-4", consent_hash=None),
        make_receipt("c-5", user_override=True),
    ]
    for r in receipts:
        store.write_receipt(r)
    for r in receipts:
        sig = resolve_signature(r.receipt_id, store=store)
        assert sig is not None
    assert store.verify_chain() == []


# --------------------------------------------------------------------- REQ-009
def test_null_path_missing_id_returns_none(store):
    assert resolve_signature("does-not-exist", store=store) is None


def test_null_path_str_id_without_store_returns_none():
    assert resolve_signature("any-id", store=None) is None


def test_localreceipt_input_always_resolves():
    assert resolve_signature(make_receipt()) is not None


# --------------------------------------------------------------------- REQ-010
def test_kind_coverage_six_derivable_kinds_reachable():
    cases = {
        PatternKind.model_derived_only_evidence: make_receipt(
            evidence_origin="model_derived"
        ),
        PatternKind.consent_gap: make_receipt(consent_hash=None),
        PatternKind.override_frequency: make_receipt(user_override=True),
        PatternKind.stale_lan_receipt: make_receipt(status=ReceiptStatus.stale),
        PatternKind.policy_pack_hold: make_receipt(decision=ReceiptDecision.hold),
        PatternKind.adapter_evidence_gap: make_receipt(),
    }
    for expected_kind, receipt in cases.items():
        sig = resolve_signature(receipt)
        assert sig.kind is expected_kind
        assert sig.kind is not PatternKind.rule_drift


# --------------------------------------------------------------------- REQ-011
def test_labels_pass_pii_guard_for_representative_action_types():
    for at in ("email_send", "payment_authorize", "data_export"):
        sig = resolve_signature(make_receipt(action_type=at))
        # Constructed without raising PiiLeakError; labels round-trip cleanly.
        assert isinstance(sig, PatternSignature)
        assert sig.dimension_labels[0] == at
