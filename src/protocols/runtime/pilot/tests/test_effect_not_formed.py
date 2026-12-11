"""WQ-PROOF-02 — protected-effect-not-formed assertion: the honesty firewall.

Proves the assertion calibrates its claim to the real architecture:
- STRUCTURAL_CUSTODY only when the effect was genuinely NOT invoked (driven by a
  real deny through ``runtime.pilot.inline_gate.enforce`` with a sentinel).
- DENY_ISSUED_ADVISORY never asserts non-formation.
- claim text / honesty label / asserts_non_formation are pure functions of mode.
- the assertion is descriptor-only (never the effect output).
- anchoring to receipt_ref + decision_id; fail-open read-back accessor.
"""
import pytest

from src.protocols.runtime.pilot.inline_gate import ActionDenied, enforce
from src.protocols.runtime.pilot.effect_not_formed import (
    ADVISORY_CALLER_CONTRACT,
    CUSTODY_GUARD_VIA_PROXY,
    CUSTODY_INLINE_GATE,
    AssertionRegistry,
    EffectNotFormedAssertion,
    NotInvokedEvidence,
    PreventionMode,
    asserts_non_formation,
    build_advisory_assertion,
    build_structural_custody_assertion,
    claim_text,
    honesty_label,
)

TS_ASSERT = "2026-06-16T00:00:00+00:00"


def _row(**over):
    d = dict(
        ai_action_id="aa-1", encounter_id="enc-1", record_id="rec-1", scenario=1,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:rec-1",
        actor="system:bot", org="org-test", decision_point="triage", rule_invoked="R-1@v1",
    )
    d.update(over)
    return d


class Sentinel:
    """Effect callable that records whether/how often it ran."""

    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return "PROTECTED-EFFECT-OUTPUT"


# --- STRUCTURAL_CUSTODY: driven by a REAL deny, effect provably not invoked --

def test_real_deny_through_custody_yields_structural_with_zero_invocations():
    """Drive a real Block through inline_gate.enforce; the effect never runs;
    build a STRUCTURAL_CUSTODY assertion anchored to the deny receipt."""
    sentinel = Sentinel()
    with pytest.raises(ActionDenied) as ei:
        enforce(_row(scenario=3, vendor_location="Offshore-Blocked"), sentinel)
    denial = ei.value

    # Custody invariant: the consequence-capable callable was NEVER invoked.
    assert sentinel.calls == 0
    assert denial.enforcement_state == "Block"
    assert denial.receipt is not None

    assertion = build_structural_custody_assertion(
        decision_id=denial.receipt.receipt_id,
        receipt_ref=denial.receipt.evidence_hash,
        enforcement_state=denial.enforcement_state,
        effect_descriptor="action_class=tool_execution;payload_ref=rec-1",
        custody_basis=CUSTODY_INLINE_GATE,
        deny_branch="ActionDenied raised before action() (inline_gate.enforce)",
        invocation_count=sentinel.calls,
        asserted_at=TS_ASSERT,
    )

    assert assertion.prevention_mode is PreventionMode.STRUCTURAL_CUSTODY
    assert assertion.asserts_non_formation is True
    assert assertion.custody_basis == CUSTODY_INLINE_GATE
    assert assertion.not_invoked_evidence is not None
    assert assertion.not_invoked_evidence.invocation_count == 0
    assert assertion.caller_contract_ref is None


def test_structural_custody_requires_zero_invocations():
    """If the sentinel actually ran, STRUCTURAL_CUSTODY construction fails loud —
    it would be dishonest to assert non-formation for a formed effect."""
    with pytest.raises(ValueError, match="invocation_count == 0"):
        build_structural_custody_assertion(
            decision_id="d-1",
            receipt_ref="r-1",
            enforcement_state="Block",
            effect_descriptor="x",
            custody_basis=CUSTODY_INLINE_GATE,
            deny_branch="branch",
            invocation_count=1,  # the effect FORMED
        )


def test_not_invoked_evidence_rejects_unknown_custody_symbol():
    with pytest.raises(ValueError, match="not a known custody wrapper"):
        NotInvokedEvidence(
            custody_symbol="some.unverified.path", deny_branch="b", invocation_count=0
        )


def test_guard_via_proxy_symbol_is_a_valid_custody_basis():
    assertion = build_structural_custody_assertion(
        decision_id="d-2",
        receipt_ref="r-2",
        enforcement_state="Block",
        effect_descriptor="x",
        custody_basis=CUSTODY_GUARD_VIA_PROXY,
        deny_branch="proxy deny before action()",
        invocation_count=0,
        asserted_at=TS_ASSERT,
    )
    assert assertion.custody_basis == CUSTODY_GUARD_VIA_PROXY
    assert assertion.asserts_non_formation is True


# --- DENY_ISSUED_ADVISORY: never asserts non-formation ----------------------

def test_advisory_never_asserts_non_formation():
    assertion = build_advisory_assertion(
        decision_id="gate-decision-1",
        receipt_ref="receipt-hash-1",
        enforcement_state="BLOCKED_HARD",
        effect_descriptor="action_class=tool_execution;payload_ref=p-1",
        asserted_at=TS_ASSERT,
    )
    assert assertion.prevention_mode is PreventionMode.DENY_ISSUED_ADVISORY
    assert assertion.asserts_non_formation is False
    assert assertion.not_invoked_evidence is None
    assert assertion.custody_basis is None
    assert assertion.caller_contract_ref == ADVISORY_CALLER_CONTRACT
    # The claim text must NOT claim structural prevention / non-formation.
    assert "did not form" not in assertion.claim
    assert "never invoked" not in assertion.claim
    assert "NOT a structural" in assertion.claim


def test_advisory_honesty_label_is_explicit():
    assertion = build_advisory_assertion(
        decision_id="d", receipt_ref="r", enforcement_state="block",
        effect_descriptor="x", asserted_at=TS_ASSERT,
    )
    assert assertion.honesty_label == "deny-issued, not structurally-prevented"


# --- claim text / labels are PURE FUNCTIONS of prevention_mode --------------

def test_claim_text_is_pure_function_of_mode():
    assert claim_text(PreventionMode.STRUCTURAL_CUSTODY) == claim_text(
        PreventionMode.STRUCTURAL_CUSTODY
    )
    assert claim_text(PreventionMode.DENY_ISSUED_ADVISORY) == claim_text(
        PreventionMode.DENY_ISSUED_ADVISORY
    )
    # Two assertions of the same mode expose identical claim shape regardless of
    # any other field values.
    a = build_advisory_assertion(
        decision_id="d1", receipt_ref="r1", enforcement_state="block",
        effect_descriptor="x", asserted_at=TS_ASSERT,
    )
    b = build_advisory_assertion(
        decision_id="d2", receipt_ref="r2", enforcement_state="BLOCKED_HARD",
        effect_descriptor="y", asserted_at=TS_ASSERT,
    )
    assert a.claim == b.claim
    assert a.honesty_label == b.honesty_label


def test_structural_claim_asserts_non_formation_text():
    assert "did not form" in claim_text(PreventionMode.STRUCTURAL_CUSTODY)
    assert "never invoked" in claim_text(PreventionMode.STRUCTURAL_CUSTODY)


def test_honesty_label_pure_function():
    assert honesty_label(PreventionMode.STRUCTURAL_CUSTODY) == (
        "effect-not-formed (structural custody)"
    )
    assert honesty_label(PreventionMode.DENY_ISSUED_ADVISORY) == (
        "deny-issued, not structurally-prevented"
    )


def test_asserts_non_formation_only_structural():
    assert asserts_non_formation(PreventionMode.STRUCTURAL_CUSTODY) is True
    assert asserts_non_formation(PreventionMode.DENY_ISSUED_ADVISORY) is False


# --- descriptor-only: assertion never carries the effect output -------------

def test_assertion_never_carries_effect_output():
    sentinel = Sentinel()  # would return "PROTECTED-EFFECT-OUTPUT" if invoked
    with pytest.raises(ActionDenied) as ei:
        enforce(_row(scenario=3, vendor_location="Offshore-Blocked"), sentinel)
    denial = ei.value
    assertion = build_structural_custody_assertion(
        decision_id=denial.receipt.receipt_id,
        receipt_ref=denial.receipt.evidence_hash,
        enforcement_state="Block",
        effect_descriptor="action_class=tool_execution;payload_ref=rec-1",
        custody_basis=CUSTODY_INLINE_GATE,
        deny_branch="ActionDenied raised before action()",
        invocation_count=0,
        asserted_at=TS_ASSERT,
    )
    serialized = str(assertion.to_dict())
    assert "PROTECTED-EFFECT-OUTPUT" not in serialized
    assert assertion.effect_descriptor == "action_class=tool_execution;payload_ref=rec-1"


# --- anchoring + read-back accessor -----------------------------------------

def test_anchoring_id_is_derived_from_decision_and_receipt():
    a = build_advisory_assertion(
        decision_id="dec-1", receipt_ref="rcpt-1", enforcement_state="block",
        effect_descriptor="x", asserted_at=TS_ASSERT,
    )
    b = build_advisory_assertion(
        decision_id="dec-1", receipt_ref="rcpt-1", enforcement_state="block",
        effect_descriptor="x", asserted_at=TS_ASSERT,
    )
    # Same decision_id + receipt_ref -> stable assertion_id.
    assert a.assertion_id == b.assertion_id
    assert a.assertion_id.startswith("efna:")
    c = build_advisory_assertion(
        decision_id="dec-2", receipt_ref="rcpt-1", enforcement_state="block",
        effect_descriptor="x", asserted_at=TS_ASSERT,
    )
    assert c.assertion_id != a.assertion_id


def test_registry_read_back_by_decision_and_receipt():
    reg = AssertionRegistry()
    sentinel = Sentinel()
    with pytest.raises(ActionDenied) as ei:
        enforce(_row(scenario=3, vendor_location="Offshore-Blocked"), sentinel)
    denial = ei.value
    decision_id = denial.receipt.receipt_id
    receipt_ref = denial.receipt.evidence_hash

    stored = reg.record_deny(
        lambda: build_structural_custody_assertion(
            decision_id=decision_id,
            receipt_ref=receipt_ref,
            enforcement_state="Block",
            effect_descriptor="action_class=tool_execution;payload_ref=rec-1",
            custody_basis=CUSTODY_INLINE_GATE,
            deny_branch="ActionDenied raised before action()",
            invocation_count=sentinel.calls,
            asserted_at=TS_ASSERT,
        ),
        decision_id=decision_id,
        receipt_ref=receipt_ref,
    )
    assert stored is not None
    # PROOF-01 read-back: by decision_id and by receipt_ref both resolve.
    by_decision = reg.get(decision_id)
    by_receipt = reg.get(receipt_ref)
    assert by_decision is stored
    assert by_receipt is stored
    assert by_decision.prevention_mode is PreventionMode.STRUCTURAL_CUSTODY
    assert by_decision.not_invoked_evidence.invocation_count == 0


def test_registry_get_returns_none_for_unknown_key():
    assert AssertionRegistry().get("nope") is None


# --- fail-open for audit / fail-closed for enforcement (REQ-008) ------------

def test_registry_build_failure_is_fail_open_never_silent():
    reg = AssertionRegistry()

    def bad_builder():
        # Simulates a build failure (e.g. invocation_count != 0 honesty trip).
        raise ValueError("invocation_count == 0 violated")

    result = reg.record_deny(bad_builder, decision_id="dec-x", receipt_ref="rcpt-x")
    # Deny stands, effect withheld: the assertion is simply absent (None) ...
    assert result is None
    assert reg.get("dec-x") is None
    # ... but the failure is recorded, never swallowed into a false "formed".
    assert "dec-x" in reg.build_failures
    assert "ValueError" in reg.build_failures["dec-x"]


# --- per-mode field invariants (the artifact cannot be built dishonestly) ---

def test_structural_without_evidence_is_rejected():
    with pytest.raises(ValueError, match="requires not_invoked_evidence"):
        EffectNotFormedAssertion(
            assertion_id="efna:x", decision_id="d", receipt_ref="r",
            enforcement_state="Block", effect_descriptor="x",
            prevention_mode=PreventionMode.STRUCTURAL_CUSTODY,
            asserted_at=TS_ASSERT, custody_basis=CUSTODY_INLINE_GATE,
            not_invoked_evidence=None,
        )


def test_structural_without_custody_basis_is_rejected():
    ev = NotInvokedEvidence(CUSTODY_INLINE_GATE, "b", 0)
    with pytest.raises(ValueError, match="custody_basis to be a custody wrapper"):
        EffectNotFormedAssertion(
            assertion_id="efna:x", decision_id="d", receipt_ref="r",
            enforcement_state="Block", effect_descriptor="x",
            prevention_mode=PreventionMode.STRUCTURAL_CUSTODY,
            asserted_at=TS_ASSERT, custody_basis=None, not_invoked_evidence=ev,
        )


def test_structural_with_caller_contract_is_rejected():
    ev = NotInvokedEvidence(CUSTODY_INLINE_GATE, "b", 0)
    with pytest.raises(ValueError, match="must not carry caller_contract_ref"):
        EffectNotFormedAssertion(
            assertion_id="efna:x", decision_id="d", receipt_ref="r",
            enforcement_state="Block", effect_descriptor="x",
            prevention_mode=PreventionMode.STRUCTURAL_CUSTODY,
            asserted_at=TS_ASSERT, custody_basis=CUSTODY_INLINE_GATE,
            not_invoked_evidence=ev, caller_contract_ref="should-not-be-here",
        )


def test_advisory_with_evidence_is_rejected():
    ev = NotInvokedEvidence(CUSTODY_INLINE_GATE, "b", 0)
    with pytest.raises(ValueError, match="must leave not_invoked_evidence null"):
        EffectNotFormedAssertion(
            assertion_id="efna:x", decision_id="d", receipt_ref="r",
            enforcement_state="block", effect_descriptor="x",
            prevention_mode=PreventionMode.DENY_ISSUED_ADVISORY,
            asserted_at=TS_ASSERT, not_invoked_evidence=ev,
            caller_contract_ref=ADVISORY_CALLER_CONTRACT,
        )


def test_advisory_with_custody_basis_is_rejected():
    with pytest.raises(ValueError, match="must not carry custody_basis"):
        EffectNotFormedAssertion(
            assertion_id="efna:x", decision_id="d", receipt_ref="r",
            enforcement_state="block", effect_descriptor="x",
            prevention_mode=PreventionMode.DENY_ISSUED_ADVISORY,
            asserted_at=TS_ASSERT, custody_basis=CUSTODY_INLINE_GATE,
            caller_contract_ref=ADVISORY_CALLER_CONTRACT,
        )


def test_advisory_without_caller_contract_is_rejected():
    with pytest.raises(ValueError, match="requires caller_contract_ref"):
        EffectNotFormedAssertion(
            assertion_id="efna:x", decision_id="d", receipt_ref="r",
            enforcement_state="block", effect_descriptor="x",
            prevention_mode=PreventionMode.DENY_ISSUED_ADVISORY,
            asserted_at=TS_ASSERT, caller_contract_ref="",
        )


def test_default_asserted_at_is_populated():
    # Exercises the default _now_iso() path (no explicit asserted_at).
    a = build_advisory_assertion(
        decision_id="d", receipt_ref="r", enforcement_state="block",
        effect_descriptor="x",
    )
    assert a.asserted_at  # ISO8601 timestamp present
    assert "T" in a.asserted_at


def test_to_dict_round_trips_all_fields():
    a = build_structural_custody_assertion(
        decision_id="d", receipt_ref="r", enforcement_state="Block",
        effect_descriptor="lbl", custody_basis=CUSTODY_INLINE_GATE,
        deny_branch="branch", invocation_count=0, asserted_at=TS_ASSERT,
    )
    d = a.to_dict()
    assert d["prevention_mode"] == "STRUCTURAL_CUSTODY"
    assert d["not_invoked_evidence"]["invocation_count"] == 0
    assert d["asserts_non_formation"] is True
    assert d["honesty_label"] == "effect-not-formed (structural custody)"
    assert d["caller_contract_ref"] is None
