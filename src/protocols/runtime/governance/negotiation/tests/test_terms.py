"""Tests for negotiation terms (WQ-UNI-3383)."""

import pytest

from src.protocols.runtime.governance.negotiation.terms import (
    RuleStrength,
    ConsentLevel,
    EvidenceRequirement,
    Handling,
    Permission,
    LiabilityAllocation,
    RevocationTerms,
    DurationKind,
    DurationSpec,
    NegotiationTerms,
    resolve_terms,
    Impasse,
)


class TestRuleStrength:
    def test_stricter_warn_vs_gate_wins_gate(self):
        result = RuleStrength.stricter(RuleStrength.WARN, RuleStrength.GATE)
        assert result == RuleStrength.GATE

    def test_stricter_observe_vs_warn_wins_warn(self):
        result = RuleStrength.stricter(RuleStrength.OBSERVE, RuleStrength.WARN)
        assert result == RuleStrength.WARN

    def test_stricter_same_values_agree(self):
        result = RuleStrength.stricter(RuleStrength.GATE, RuleStrength.GATE)
        assert result == RuleStrength.GATE


class TestConsentLevel:
    def test_stricter_implicit_vs_explicit_wins_explicit(self):
        result = ConsentLevel.stricter(ConsentLevel.IMPLICIT, ConsentLevel.EXPLICIT)
        assert result == ConsentLevel.EXPLICIT

    def test_stricter_explicit_vs_witnessed_wins_witnessed(self):
        result = ConsentLevel.stricter(ConsentLevel.EXPLICIT, ConsentLevel.WITNESSED)
        assert result == ConsentLevel.WITNESSED

    def test_stricter_same_values_agree(self):
        result = ConsentLevel.stricter(ConsentLevel.WITNESSED, ConsentLevel.WITNESSED)
        assert result == ConsentLevel.WITNESSED


class TestEvidenceRequirement:
    def test_stricter_standard_vs_comprehensive_wins_comprehensive(self):
        result = EvidenceRequirement.stricter(
            EvidenceRequirement.STANDARD, EvidenceRequirement.COMPREHENSIVE
        )
        assert result == EvidenceRequirement.COMPREHENSIVE

    def test_stricter_minimal_vs_standard_wins_standard(self):
        result = EvidenceRequirement.stricter(
            EvidenceRequirement.MINIMAL, EvidenceRequirement.STANDARD
        )
        assert result == EvidenceRequirement.STANDARD


class TestHandling:
    def test_stricter_allow_vs_block_wins_block(self):
        result = Handling.stricter(Handling.ALLOW, Handling.BLOCK)
        assert result == Handling.BLOCK

    def test_stricter_anonymize_vs_block_wins_block(self):
        result = Handling.stricter(Handling.ANONYMIZE, Handling.BLOCK)
        assert result == Handling.BLOCK


class TestPermission:
    def test_stricter_allow_vs_deny_wins_deny(self):
        result = Permission.stricter(Permission.ALLOW, Permission.DENY)
        assert result == Permission.DENY

    def test_stricter_escalate_vs_deny_wins_deny(self):
        result = Permission.stricter(Permission.ESCALATE, Permission.DENY)
        assert result == Permission.DENY


class TestDurationSpec:
    def test_one_shot_requires_no_max_actions(self):
        spec = DurationSpec(kind=DurationKind.ONE_SHOT)
        assert spec.kind == DurationKind.ONE_SHOT
        assert spec.max_actions is None

    def test_session_requires_max_actions(self):
        spec = DurationSpec(kind=DurationKind.SESSION, max_actions=5)
        assert spec.kind == DurationKind.SESSION
        assert spec.max_actions == 5

    def test_session_missing_max_actions_raises(self):
        with pytest.raises(ValueError):
            DurationSpec(kind=DurationKind.SESSION)

    def test_one_shot_with_max_actions_raises(self):
        with pytest.raises(ValueError):
            DurationSpec(kind=DurationKind.ONE_SHOT, max_actions=3)

    def test_standing_requires_no_max_actions(self):
        spec = DurationSpec(kind=DurationKind.STANDING)
        assert spec.kind == DurationKind.STANDING
        assert spec.max_actions is None

    def test_to_dict_round_trip(self):
        spec = DurationSpec(kind=DurationKind.SESSION, max_actions=10)
        d = spec.to_dict()
        recovered = DurationSpec.from_dict(d)
        assert recovered == spec


class TestNegotiationTermsToDict:
    def test_empty_terms_to_dict(self):
        terms = NegotiationTerms()
        assert terms.to_dict() == {}

    def test_full_terms_to_dict(self):
        terms = NegotiationTerms(
            rule_strength=RuleStrength.GATE,
            consent_level=ConsentLevel.EXPLICIT,
            evidence_requirements=EvidenceRequirement.STANDARD,
            data_class_handling={"PII": Handling.BLOCK},
            action_class_permissions={"read": Permission.DENY},
            liability_allocation=LiabilityAllocation.SHARED_PROPORTIONAL,
            duration=DurationSpec(kind=DurationKind.ONE_SHOT),
            revocation_terms=RevocationTerms.MUTUAL_ONLY,
        )
        d = terms.to_dict()
        assert d["rule_strength"] == "gate"
        assert d["consent_level"] == "explicit"
        assert d["evidence_requirements"] == "standard"
        assert d["data_class_handling"] == {"PII": "block"}
        assert d["action_class_permissions"] == {"read": "deny"}
        assert d["liability_allocation"] == "shared_proportional"
        assert d["duration"] == {"kind": "one_shot"}
        assert d["revocation_terms"] == "mutual_only"


class TestResolveTerms:
    """Term resolution logic per design §3.3."""

    def test_stricter_rule_strength_wins(self):
        proposed = NegotiationTerms(rule_strength=RuleStrength.WARN)
        counter = NegotiationTerms(rule_strength=RuleStrength.GATE)
        resolved = resolve_terms(proposed, counter)
        assert resolved.rule_strength == RuleStrength.GATE

    def test_same_values_agree(self):
        proposed = NegotiationTerms(rule_strength=RuleStrength.GATE)
        counter = NegotiationTerms(rule_strength=RuleStrength.GATE)
        resolved = resolve_terms(proposed, counter)
        assert resolved.rule_strength == RuleStrength.GATE

    def test_null_terms_not_contested(self):
        proposed = NegotiationTerms(rule_strength=RuleStrength.WARN)
        counter = NegotiationTerms()  # no rule_strength specified
        resolved = resolve_terms(proposed, counter)
        assert resolved.rule_strength == RuleStrength.WARN

    def test_both_null_yields_none(self):
        proposed = NegotiationTerms()
        counter = NegotiationTerms()
        resolved = resolve_terms(proposed, counter)
        assert resolved.rule_strength is None

    def test_cannot_force_weaker_than_opening_position(self):
        # Initiator proposed GATE, responder proposed WARN — stricter
        # value is GATE, which is not weaker than either opening.
        # So this should actually succeed (GATE wins).
        proposed = NegotiationTerms(rule_strength=RuleStrength.GATE)
        counter = NegotiationTerms(rule_strength=RuleStrength.WARN)
        resolved = resolve_terms(proposed, counter)
        assert resolved.rule_strength == RuleStrength.GATE

    def test_stricter_consent_level_wins(self):
        proposed = NegotiationTerms(consent_level=ConsentLevel.IMPLICIT)
        counter = NegotiationTerms(consent_level=ConsentLevel.EXPLICIT)
        resolved = resolve_terms(proposed, counter)
        assert resolved.consent_level == ConsentLevel.EXPLICIT

    def test_resolve_evidence_requirements(self):
        proposed = NegotiationTerms(evidence_requirements=EvidenceRequirement.MINIMAL)
        counter = NegotiationTerms(evidence_requirements=EvidenceRequirement.COMPREHENSIVE)
        resolved = resolve_terms(proposed, counter)
        assert resolved.evidence_requirements == EvidenceRequirement.COMPREHENSIVE

    def test_resolve_liability_allocation(self):
        proposed = NegotiationTerms(
            liability_allocation=LiabilityAllocation.SOURCE_BEARS
        )
        counter = NegotiationTerms(
            liability_allocation=LiabilityAllocation.SHARED_PROPORTIONAL
        )
        resolved = resolve_terms(proposed, counter)
        assert resolved.liability_allocation == LiabilityAllocation.SHARED_PROPORTIONAL

    def test_resolve_revocation_terms(self):
        proposed = NegotiationTerms(revocation_terms=RevocationTerms.IMMEDIATE)
        counter = NegotiationTerms(revocation_terms=RevocationTerms.MUTUAL_ONLY)
        resolved = resolve_terms(proposed, counter)
        assert resolved.revocation_terms == RevocationTerms.MUTUAL_ONLY

    def test_resolve_data_class_handling(self):
        proposed = NegotiationTerms(
            data_class_handling={"PII": Handling.ALLOW, "PHI": Handling.HOLD}
        )
        counter = NegotiationTerms(
            data_class_handling={"PII": Handling.BLOCK}
        )
        resolved = resolve_terms(proposed, counter)
        assert resolved.data_class_handling == {
            "PII": Handling.BLOCK,
            "PHI": Handling.HOLD,
        }

    def test_resolve_action_class_permissions(self):
        proposed = NegotiationTerms(
            action_class_permissions={"read": Permission.ALLOW}
        )
        counter = NegotiationTerms(
            action_class_permissions={"read": Permission.DENY, "write": Permission.ESCALATE}
        )
        resolved = resolve_terms(proposed, counter)
        assert resolved.action_class_permissions == {
            "read": Permission.DENY,
            "write": Permission.ESCALATE,
        }

    def test_resolve_duration_stricter_wins(self):
        proposed = NegotiationTerms(
            duration=DurationSpec(kind=DurationKind.ONE_SHOT)
        )
        counter = NegotiationTerms(
            duration=DurationSpec(kind=DurationKind.STANDING)
        )
        resolved = resolve_terms(proposed, counter)
        assert resolved.duration == DurationSpec(kind=DurationKind.STANDING)

    def test_resolve_duration_session_stricter(self):
        proposed = NegotiationTerms(
            duration=DurationSpec(kind=DurationKind.SESSION, max_actions=10)
        )
        counter = NegotiationTerms(
            duration=DurationSpec(kind=DurationKind.SESSION, max_actions=3)
        )
        resolved = resolve_terms(proposed, counter)
        assert resolved.duration == DurationSpec(kind=DurationKind.SESSION, max_actions=3)

    def test_full_design_example(self):
        # §3.3 example: Initiator proposes warn+explicit; responder
        # counters gate+explicit; agreed terms = gate+explicit.
        proposed = NegotiationTerms(
            rule_strength=RuleStrength.WARN,
            consent_level=ConsentLevel.EXPLICIT,
        )
        counter = NegotiationTerms(
            rule_strength=RuleStrength.GATE,
            consent_level=ConsentLevel.EXPLICIT,
        )
        resolved = resolve_terms(proposed, counter)
        assert resolved.rule_strength == RuleStrength.GATE
        assert resolved.consent_level == ConsentLevel.EXPLICIT

    def test_initiator_null_responder_set(self):
        """Initiator has no rule_strength, responder sets one."""
        proposed = NegotiationTerms()
        counter = NegotiationTerms(rule_strength=RuleStrength.GATE)
        resolved = resolve_terms(proposed, counter)
        assert resolved.rule_strength == RuleStrength.GATE

    def test_initiator_dict_none_responder_dict_set(self):
        """Initiator has no data_class_handling, responder sets one."""
        proposed = NegotiationTerms()
        counter = NegotiationTerms(data_class_handling={"PII": Handling.BLOCK})
        resolved = resolve_terms(proposed, counter)
        assert resolved.data_class_handling == {"PII": Handling.BLOCK}

    def test_responder_dict_none_initiator_dict_set(self):
        """Responder has no data_class_handling, initiator sets one."""
        proposed = NegotiationTerms(data_class_handling={"PII": Handling.BLOCK})
        counter = NegotiationTerms()
        resolved = resolve_terms(proposed, counter)
        assert resolved.data_class_handling == {"PII": Handling.BLOCK}

    def test_same_values_in_dict(self):
        """Both set the same handling for the same key."""
        proposed = NegotiationTerms(data_class_handling={"PII": Handling.BLOCK})
        counter = NegotiationTerms(data_class_handling={"PII": Handling.BLOCK})
        resolved = resolve_terms(proposed, counter)
        assert resolved.data_class_handling == {"PII": Handling.BLOCK}

    def test_duration_proposed_none_counter_set(self):
        proposed = NegotiationTerms()
        counter = NegotiationTerms(duration=DurationSpec(kind=DurationKind.STANDING))
        resolved = resolve_terms(proposed, counter)
        assert resolved.duration == DurationSpec(kind=DurationKind.STANDING)

    def test_duration_counter_none_proposed_set(self):
        proposed = NegotiationTerms(duration=DurationSpec(kind=DurationKind.ONE_SHOT))
        counter = NegotiationTerms()
        resolved = resolve_terms(proposed, counter)
        assert resolved.duration == DurationSpec(kind=DurationKind.ONE_SHOT)

    def test_duration_same_kind_no_subfields(self):
        """Same duration kind with no sub-fields to compare."""
        proposed = NegotiationTerms(duration=DurationSpec(kind=DurationKind.STANDING))
        counter = NegotiationTerms(duration=DurationSpec(kind=DurationKind.STANDING))
        resolved = resolve_terms(proposed, counter)
        assert resolved.duration == DurationSpec(kind=DurationKind.STANDING)

    def test_duration_proposed_stricter_counter(self):
        """Proposed STANDING vs counter ONE_SHOT -> STANDING wins."""
        proposed = NegotiationTerms(duration=DurationSpec(kind=DurationKind.STANDING))
        counter = NegotiationTerms(duration=DurationSpec(kind=DurationKind.ONE_SHOT))
        resolved = resolve_terms(proposed, counter)
        assert resolved.duration == DurationSpec(kind=DurationKind.STANDING)


class TestFromDict:
    def test_round_trip(self):
        original = NegotiationTerms(
            rule_strength=RuleStrength.GATE,
            consent_level=ConsentLevel.EXPLICIT,
            evidence_requirements=EvidenceRequirement.COMPREHENSIVE,
            data_class_handling={"PII": Handling.BLOCK},
            action_class_permissions={"read": Permission.DENY},
            liability_allocation=LiabilityAllocation.SHARED_PROPORTIONAL,
            duration=DurationSpec(kind=DurationKind.SESSION, max_actions=5),
            revocation_terms=RevocationTerms.MUTUAL_ONLY,
        )
        d = original.to_dict()
        recovered = NegotiationTerms.from_dict(d)
        assert recovered == original


class TestImpasse:
    def test_impasse_message_contains_field_and_values(self):
        exc = Impasse("rule_strength", RuleStrength.WARN, RuleStrength.GATE)
        assert "rule_strength" in str(exc)
        assert "warn" in str(exc)
        assert "gate" in str(exc)
