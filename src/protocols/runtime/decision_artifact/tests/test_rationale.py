"""WQ-UNI-3561 REQ-3561-001/-002/-010 — plain-language rationale derivation.

Covers totality over BOTH governance vocabularies:
  - internal BoundaryState (runtime/decision_artifact/trust_receipt.py:18-25)
  - pilot PilotEnforcementState (runtime/pilot/receipt.py:26-31)
plus unknown-state fallback, determinism, and clause incorporation
(reason_code / rule_ref / escalation_target / decision_outcome).
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.rationale import derive_rationale
from src.protocols.runtime.decision_artifact.trust_receipt import BoundaryState
from src.protocols.runtime.pilot.receipt import PilotEnforcementState

ADVERSE_STATES = {"hold", "block", "escalate", "deny"}
CONTEST_SENTENCE = "You may contest this decision."


# ── REQ-3561-001: totality over both vocabularies ───────────────────────────


class TestBoundaryStateTotality:
    @pytest.mark.parametrize("state", list(BoundaryState))
    def test_every_member_yields_non_empty_text(self, state):
        text = derive_rationale(state=state.value)
        assert isinstance(text, str)
        assert text.strip()

    def test_all_seven_templates_are_distinct(self):
        texts = {s.value: derive_rationale(state=s.value) for s in BoundaryState}
        assert len(set(texts.values())) == len(BoundaryState)

    @pytest.mark.parametrize("state", list(BoundaryState))
    def test_no_fallback_used_for_known_states(self, state):
        text = derive_rationale(state=state.value)
        assert "A governance decision was recorded" not in text

    @pytest.mark.parametrize("state", list(BoundaryState))
    def test_contest_sentence_only_for_adverse_states(self, state):
        text = derive_rationale(state=state.value)
        if state.value in ADVERSE_STATES:
            assert CONTEST_SENTENCE in text
        else:
            assert CONTEST_SENTENCE not in text


class TestPilotEnforcementStateTotality:
    @pytest.mark.parametrize("state", list(PilotEnforcementState))
    def test_every_member_yields_non_empty_text(self, state):
        text = derive_rationale(state=state.value)
        assert isinstance(text, str)
        assert text.strip()

    def test_all_five_templates_are_distinct(self):
        texts = {
            s.value: derive_rationale(state=s.value) for s in PilotEnforcementState
        }
        assert len(set(texts.values())) == len(PilotEnforcementState)

    @pytest.mark.parametrize("state", list(PilotEnforcementState))
    def test_no_fallback_used_for_pilot_states(self, state):
        text = derive_rationale(state=state.value)
        assert "A governance decision was recorded" not in text

    def test_pilot_vocabulary_is_case_insensitive(self):
        # Pilot values are capitalized ("Block"); internal are lowercase.
        assert derive_rationale(state="Block") == derive_rationale(state="block")
        assert derive_rationale(state="ESCALATE") == derive_rationale(state="escalate")

    def test_str_enum_member_accepted_directly(self):
        # BoundaryState is a str Enum — callers may pass the member itself.
        assert derive_rationale(state=BoundaryState.block) == derive_rationale(
            state="block"
        )


# ── REQ-3561-002: total function — fallback, never raises, deterministic ────


class TestFallbackAndTotality:
    @pytest.mark.parametrize("state", ["nonsense", "", "   ", None])
    def test_unknown_or_empty_state_returns_generic_fallback(self, state):
        text = derive_rationale(state=state)
        assert "A governance decision was recorded" in text

    def test_unknown_state_incorporates_decision_outcome(self):
        text = derive_rationale(state="mystery", decision_outcome="denied")
        assert "denied" in text

    def test_unknown_state_without_outcome_omits_outcome_clause(self):
        text = derive_rationale(state="mystery")
        assert "Recorded outcome" not in text

    def test_never_raises_on_non_string_state(self):
        text = derive_rationale(state=42)  # type: ignore[arg-type]
        assert "A governance decision was recorded" in text

    def test_deterministic_repeat_calls_are_equal(self):
        kwargs = dict(
            state="block",
            reason_code="consent_withdrawn",
            rule_ref="access-rule-v2",
            decision_outcome="denied",
        )
        assert derive_rationale(**kwargs) == derive_rationale(**kwargs)


# ── REQ-3561-001: clause incorporation ───────────────────────────────────────


class TestClauseIncorporation:
    def test_reason_code_is_humanized(self):
        text = derive_rationale(state="block", reason_code="consent_withdrawn")
        assert "consent withdrawn" in text
        assert "consent_withdrawn" not in text

    def test_reason_code_and_rule_ref_combined(self):
        text = derive_rationale(
            state="block", reason_code="consent_withdrawn", rule_ref="access-rule-v2"
        )
        assert "Reason: consent withdrawn (rule access-rule-v2)." in text

    def test_rule_ref_alone_still_included(self):
        text = derive_rationale(state="hold", rule_ref="v1.0.0")
        assert "Rule: v1.0.0." in text

    def test_no_reason_clause_when_both_empty(self):
        text = derive_rationale(state="approve")
        assert "Reason:" not in text
        assert "Rule:" not in text

    def test_escalation_target_appended_for_escalate(self):
        text = derive_rationale(state="escalate", escalation_target="clinical-lead")
        assert "Escalated to clinical-lead." in text

    def test_escalation_target_ignored_for_non_escalate_states(self):
        text = derive_rationale(state="block", escalation_target="clinical-lead")
        assert "clinical-lead" not in text

    def test_escalate_without_target_omits_target_clause(self):
        text = derive_rationale(state="escalate")
        assert "Escalated to" not in text

    def test_design_example_block_sentence_shape(self):
        text = derive_rationale(
            state="Block",
            reason_code="consent_withdrawn",
            rule_ref="access-rule-v2",
        )
        assert "blocked" in text
        assert "Reason: consent withdrawn (rule access-rule-v2)." in text
        assert "The action was not performed." in text
        assert CONTEST_SENTENCE in text
