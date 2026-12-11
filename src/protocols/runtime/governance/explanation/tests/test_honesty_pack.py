"""Tests for the baseline honesty pack (WQ-UNI-3303).

Covers REQ 3303-R1 .. 3303-R19 against the modules:
- source_tier.py
- claim_tag.py
- hygiene_rule.py
- honesty_pack.py

Coverage target: strict 100% of those four production modules.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from src.protocols.runtime.governance.explanation import honesty_pack as hp
from src.protocols.runtime.governance.explanation.claim_tag import (
    ClaimTag,
    ClaimTagSet,
    ClaimType,
    HonestyPackError,
    HygieneConfigError,
    IDontKnowMarker,
    MixedHonestyError,
    PackRoutingError,
    assert_no_inference_alongside_idk,
    default_keyword_tagger,
    tag_claim,
)
from src.protocols.runtime.governance.explanation.hygiene_rule import (
    HygieneRule,
    HygieneRulePolicy,
    HygieneRuleResult,
    default_hygiene_rules,
)
from src.protocols.runtime.governance.explanation.honesty_pack import (
    HonestyPack,
    HygieneApplicationResult,
    OutboundChannel,
    OutboundPayload,
    SendGateDecision,
    apply_hygiene,
    evaluate_send_gate,
    export_applications,
    export_send_gate,
    propose_hygiene_rule_change,
)
from src.protocols.runtime.governance.explanation.source_tier import (
    PUBLISHER_KIND_TO_TIER,
    SourceDescriptor,
    SourceTier,
    classify_source,
)
from src.protocols.runtime.governance.explanation.store import ExplanationStore


# ---------------------------------------------------------------- fixtures
@pytest.fixture
def store(tmp_path: Path) -> ExplanationStore:
    return ExplanationStore(base_path=tmp_path / "honesty")


@pytest.fixture
def enabled_pack() -> HonestyPack:
    return HonestyPack(
        pack_id="local-floor",
        enabled=True,
        send_gate_enabled=True,
        local_floor_disclaimer="Local-floor only — not authoritative.",
    )


@pytest.fixture
def disabled_pack() -> HonestyPack:
    return HonestyPack(pack_id="default-off")


# ============================================================ R1 SourceTier
def test_r1_source_tier_has_exactly_six_members() -> None:
    assert len(list(SourceTier)) == 6
    assert {m.value for m in SourceTier} == {
        "primary_regulatory",
        "primary_technical",
        "secondary_authority",
        "supporting",
        "inference",
        "unknown",
    }


# ============================================================ R2 SourceDescriptor
def test_r2_source_descriptor_round_trip() -> None:
    d = SourceDescriptor(
        url_or_ref="https://example.com",
        publisher="ACME",
        publisher_kind="regulator",
        cited_at="2026-05-17T00:00:00+00:00",
    )
    again = SourceDescriptor.from_dict(d.to_dict())
    assert again == d


def test_r2_source_descriptor_is_frozen() -> None:
    d = SourceDescriptor("u", "p", "regulator", "t")
    with pytest.raises(Exception):
        d.publisher = "OTHER"  # type: ignore[misc]


# ============================================================ R3 classify_source
@pytest.mark.parametrize(
    "publisher_kind,expected_tier",
    [
        ("regulator", SourceTier.primary_regulatory),
        ("court", SourceTier.primary_regulatory),
        ("standards_body", SourceTier.primary_technical),
        ("academic", SourceTier.secondary_authority),
        ("news", SourceTier.supporting),
        ("blog", SourceTier.supporting),
        ("model", SourceTier.inference),
        ("other", SourceTier.unknown),
    ],
)
def test_r3_classify_source_full_mapping(
    publisher_kind: str, expected_tier: SourceTier
) -> None:
    d = SourceDescriptor("u", "p", publisher_kind, "t")
    assert classify_source(d) is expected_tier


def test_r3_classify_source_authority_floor_news_blog() -> None:
    for kind in ("news", "blog"):
        d = SourceDescriptor(
            url_or_ref="https://reputable.example/article",
            publisher="Highly Reputable Outlet",
            publisher_kind=kind,
            cited_at="2026-05-17T00:00:00+00:00",
        )
        assert classify_source(d) is SourceTier.supporting


def test_r3_classify_source_unknown_publisher_kind_is_unknown() -> None:
    d = SourceDescriptor("u", "p", "completely_unknown_kind", "t")
    assert classify_source(d) is SourceTier.unknown


def test_r3_mapping_table_size_equals_eight() -> None:
    assert len(PUBLISHER_KIND_TO_TIER) == 8


# ============================================================ R4 ClaimType
def test_r4_claim_type_has_exactly_four_members() -> None:
    assert {m.value for m in ClaimType} == {"market", "technical", "legal", "unknown"}


# ============================================================ R5 ClaimTag
def test_r5_claim_tag_round_trip() -> None:
    t = ClaimTag("hello", ClaimType.market, "high", "tg1")
    assert ClaimTag.from_dict(t.to_dict()) == t


# ============================================================ R6 ClaimTagSet
def test_r6_claim_tag_set_round_trip() -> None:
    s = ClaimTagSet(
        tags=(ClaimTag("a", ClaimType.market, "low", "t"),),
        tagged_at="2026-05-17T00:00:00+00:00",
    )
    again = ClaimTagSet.from_dict(s.to_dict())
    assert again == s


def test_r6_claim_tag_set_decomposes_mixed_claims() -> None:
    """Single sentence with market+legal keywords -> two distinct tags."""
    text = "Our market revenue depends on GDPR compliance."
    tag_set = default_keyword_tagger(text)
    types = set(tag_set.claim_types())
    assert ClaimType.market in types
    assert ClaimType.legal in types
    # Verify they share the same claim_text (decomposed, not composite).
    market_tag = next(t for t in tag_set.tags if t.claim_type is ClaimType.market)
    legal_tag = next(t for t in tag_set.tags if t.claim_type is ClaimType.legal)
    assert market_tag.claim_text == legal_tag.claim_text


def test_r6_claim_tag_set_rejects_duplicate_text_type_pair() -> None:
    with pytest.raises(HygieneConfigError):
        ClaimTagSet(
            tags=(
                ClaimTag("dup", ClaimType.market, "low", "t"),
                ClaimTag("dup", ClaimType.market, "low", "t"),
            ),
            tagged_at="2026-05-17T00:00:00+00:00",
        )


def test_r6_claim_types_accessor() -> None:
    s = ClaimTagSet(
        tags=(
            ClaimTag("a", ClaimType.market, "low", "t"),
            ClaimTag("b", ClaimType.legal, "low", "t"),
        ),
        tagged_at="2026-05-17T00:00:00+00:00",
    )
    assert s.claim_types() == (ClaimType.market, ClaimType.legal)


# ============================================================ R7 default tagger
def test_r7_default_tagger_market() -> None:
    s = tag_claim("Our market revenue is growing.")
    assert any(t.claim_type is ClaimType.market for t in s.tags)


def test_r7_default_tagger_technical() -> None:
    s = tag_claim("API latency must stay below 50ms.")
    assert any(t.claim_type is ClaimType.technical for t in s.tags)


def test_r7_default_tagger_legal() -> None:
    s = tag_claim("Subject to GDPR compliance.")
    assert any(t.claim_type is ClaimType.legal for t in s.tags)


def test_r7_default_tagger_unknown_fallback_is_low_confidence() -> None:
    s = tag_claim("Something nondescript today.")
    assert len(s.tags) == 1
    assert s.tags[0].claim_type is ClaimType.unknown
    assert s.tags[0].confidence == "low"


def test_r7_tag_claim_accepts_injected_tagger() -> None:
    def custom(text: str) -> ClaimTagSet:
        return ClaimTagSet(
            tags=(ClaimTag(text, ClaimType.unknown, "high", "custom"),),
            tagged_at="2026-05-17T00:00:00+00:00",
        )

    s = tag_claim("xyz", tagger=custom)
    assert s.tags[0].tagger_id == "custom"


def test_r7_default_tagger_empty_text_yields_no_tags() -> None:
    s = default_keyword_tagger("")
    assert s.tags == ()


# ============================================================ R8 IDK marker
def test_r8_idk_marker_constant() -> None:
    assert IDontKnowMarker == "<I_DO_NOT_KNOW>"


def test_r8_assert_no_inference_alongside_idk_passes_when_marker_absent() -> None:
    # Should not raise even with non-unknown tags if marker is absent.
    tags = [ClaimTag("x", ClaimType.legal, "high", "t")]
    assert_no_inference_alongside_idk("plain text", tags)


def test_r8_assert_no_inference_alongside_idk_passes_when_only_unknown() -> None:
    tags = [ClaimTag("x", ClaimType.unknown, "low", "t")]
    assert_no_inference_alongside_idk(f"{IDontKnowMarker} and stuff", tags)


def test_r8_assert_no_inference_alongside_idk_raises_on_copresence() -> None:
    tags = [ClaimTag("x", ClaimType.legal, "high", "t")]
    with pytest.raises(MixedHonestyError):
        assert_no_inference_alongside_idk(
            f"{IDontKnowMarker} but also legal claim", tags
        )


# ============================================================ R9 OutboundChannel + Payload
def test_r9_outbound_channel_has_five_members() -> None:
    assert {m.value for m in OutboundChannel} == {
        "email", "slack", "post", "webhook", "other"
    }


def test_r9_outbound_payload_to_dict() -> None:
    p = OutboundPayload(OutboundChannel.email, "body", ("a@b",))
    assert p.to_dict() == {
        "channel": "email",
        "body": "body",
        "recipients": ["a@b"],
    }


# ============================================================ R10 send gate
def test_r10_send_gate_blocked_when_legal_claim_missing_primary_citation(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    payload = OutboundPayload(
        channel=OutboundChannel.email,
        body="This statement involves GDPR but cites only a blog.",
        recipients=("user@example.com",),
    )
    legal_tag = ClaimTag("legal claim", ClaimType.legal, "high", "t")
    decision = evaluate_send_gate(
        payload, pack=enabled_pack, claim_tags=[legal_tag], store=store
    )
    assert decision.decision == "blocked"
    assert "legal_claim_without_primary_regulatory_citation" in decision.reasons


def test_r10_send_gate_affirm_required_when_enabled_and_channel_not_other(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    payload = OutboundPayload(OutboundChannel.slack, "harmless body", ())
    decision = evaluate_send_gate(
        payload, pack=enabled_pack, claim_tags=[], store=store
    )
    assert decision.decision == "affirm_required"
    assert decision.reasons == ("send_gate_enabled",)


def test_r10_send_gate_auto_pass_when_channel_other(
    store: ExplanationStore,
) -> None:
    pack = HonestyPack(
        pack_id="p",
        enabled=True,
        send_gate_enabled=True,
        local_floor_disclaimer="Local floor.",
    )
    payload = OutboundPayload(OutboundChannel.other, "body", ())
    decision = evaluate_send_gate(payload, pack=pack, claim_tags=[], store=store)
    assert decision.decision == "auto_pass"
    assert decision.reasons == ("no_gate_trigger",)


def test_r10_send_gate_auto_pass_when_send_gate_disabled(
    store: ExplanationStore,
) -> None:
    pack = HonestyPack(
        pack_id="p",
        enabled=True,
        send_gate_enabled=False,
        local_floor_disclaimer="Local floor.",
    )
    payload = OutboundPayload(OutboundChannel.email, "body", ())
    decision = evaluate_send_gate(payload, pack=pack, claim_tags=[], store=store)
    assert decision.decision == "auto_pass"


def test_r10_send_gate_admits_when_legal_claim_has_primary_citation(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    payload = OutboundPayload(
        channel=OutboundChannel.email,
        body="GDPR Art. 22 [primary_regulatory] cited.",
        recipients=(),
    )
    legal_tag = ClaimTag("legal claim", ClaimType.legal, "high", "t")
    decision = evaluate_send_gate(
        payload, pack=enabled_pack, claim_tags=[legal_tag], store=store
    )
    assert decision.decision == "affirm_required"


def test_r10_send_gate_decision_round_trip() -> None:
    d = SendGateDecision("auto_pass", ("r",), "2026-05-17T00:00:00+00:00")
    payload = d.to_dict()
    assert payload["decision"] == "auto_pass"
    assert payload["reasons"] == ["r"]


# ============================================================ R11 HygieneRule
def test_r11_default_policy_has_five_rules() -> None:
    p = HygieneRulePolicy()
    assert len(p.rule_ids()) == 5


def test_r11_duplicate_rule_id_rejected() -> None:
    rule = HygieneRule(
        rule_id="dup",
        description="d",
        applies_to="text",
        evaluate=lambda x: HygieneRuleResult("dup", False),
    )
    with pytest.raises(ValueError):
        HygieneRulePolicy(rules=(rule, rule))


def test_r11_hygiene_rule_evaluate_is_callable() -> None:
    rules = default_hygiene_rules()
    for r in rules:
        res = r.evaluate(None)
        assert isinstance(res, HygieneRuleResult)
        assert res.rule_id == r.rule_id


# ============================================================ R12 HygieneRulePolicy
def test_r12_with_rule_returns_new_policy() -> None:
    p1 = HygieneRulePolicy()
    new_rule = HygieneRule(
        rule_id="my_new_rule",
        description="d",
        applies_to="text",
        evaluate=lambda x: HygieneRuleResult("my_new_rule", False),
    )
    p2 = p1.with_rule(new_rule)
    assert "my_new_rule" not in p1.rule_ids()
    assert "my_new_rule" in p2.rule_ids()
    # Frozen — identity changed.
    assert p1 is not p2


def test_r12_with_rule_replaces_existing_id() -> None:
    p1 = HygieneRulePolicy()
    replacement = HygieneRule(
        rule_id="decompose_mixed_claims",
        description="replaced",
        applies_to="claim_set",
        evaluate=lambda x: HygieneRuleResult("decompose_mixed_claims", False),
    )
    p2 = p1.with_rule(replacement)
    assert p2.get("decompose_mixed_claims").description == "replaced"
    assert len(p2.rule_ids()) == len(p1.rule_ids())


def test_r12_get_unknown_rule_raises() -> None:
    p = HygieneRulePolicy()
    with pytest.raises(HygieneConfigError):
        p.get("nonexistent")


# ============================================================ R13 routing
def test_r13_propose_hygiene_rule_change_calls_submit_observation() -> None:
    rule = HygieneRule(
        rule_id="test_rule",
        description="d",
        applies_to="text",
        evaluate=lambda x: HygieneRuleResult("test_rule", False),
    )
    with patch(
        "runtime.governance.resilience.learning_lifecycle.submit_observation"
    ) as mock_submit:
        mock_submit.return_value = (None, None)
        pid = propose_hygiene_rule_change(
            rule, observer_id="alice", reason="new rule", proposal_id="prop-1"
        )
    assert pid == "prop-1"
    mock_submit.assert_called_once()
    kwargs = mock_submit.call_args.kwargs
    assert kwargs["proposal_id"] == "prop-1"
    assert kwargs["observation_author"] == "alice"
    assert kwargs["proposed_policy_delta"]["rule_id"] == "test_rule"


def test_r13_propose_hygiene_rule_change_auto_generates_proposal_id() -> None:
    rule = HygieneRule(
        rule_id="auto_pid_rule",
        description="d",
        applies_to="text",
        evaluate=lambda x: HygieneRuleResult("auto_pid_rule", False),
    )
    with patch(
        "runtime.governance.resilience.learning_lifecycle.submit_observation"
    ) as mock_submit:
        mock_submit.return_value = (None, None)
        pid = propose_hygiene_rule_change(rule, observer_id="bob", reason="r")
    assert isinstance(pid, str) and len(pid) > 0


def test_r13_propose_hygiene_rule_change_wraps_submit_failure_as_pack_routing_error() -> None:
    rule = HygieneRule(
        rule_id="fail_rule",
        description="d",
        applies_to="text",
        evaluate=lambda x: HygieneRuleResult("fail_rule", False),
    )
    with patch(
        "runtime.governance.resilience.learning_lifecycle.submit_observation",
        side_effect=RuntimeError("boom"),
    ):
        with pytest.raises(PackRoutingError):
            propose_hygiene_rule_change(rule, observer_id="bob", reason="r")


# ============================================================ R14 default-off + no-op
def test_r14_honesty_pack_default_off() -> None:
    p = HonestyPack(pack_id="p")
    assert p.enabled is False


def test_r14_disabled_pack_send_gate_returns_pack_disabled(
    disabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    payload = OutboundPayload(OutboundChannel.email, "body", ())
    d = evaluate_send_gate(payload, pack=disabled_pack, claim_tags=[], store=store)
    assert d.decision == "auto_pass"
    assert d.reasons == ("pack_disabled",)


def test_r14_disabled_pack_apply_hygiene_returns_pack_disabled(
    disabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    r = apply_hygiene("any text", pack=disabled_pack, applier_id="x", store=store)
    assert r.reasons == ("pack_disabled",)
    assert r.modified is False


# ============================================================ R15 local-floor disclaimer
def test_r15_enabled_pack_requires_non_empty_disclaimer() -> None:
    with pytest.raises(HygieneConfigError):
        HonestyPack(pack_id="p", enabled=True, local_floor_disclaimer="")


def test_r15_enabled_pack_rejects_whitespace_only_disclaimer() -> None:
    with pytest.raises(HygieneConfigError):
        HonestyPack(pack_id="p", enabled=True, local_floor_disclaimer="   ")


def test_r15_disabled_pack_does_not_require_disclaimer() -> None:
    # Should NOT raise.
    HonestyPack(pack_id="p", enabled=False, local_floor_disclaimer="")


def test_r15_default_hygiene_policy_is_attached_when_none_supplied() -> None:
    p = HonestyPack(pack_id="p")
    assert isinstance(p.hygiene_policy, HygieneRulePolicy)


# ============================================================ R16 append-only receipt
def test_r16_apply_hygiene_records_application(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    r = apply_hygiene("hello", pack=enabled_pack, applier_id="alice", store=store)
    assert r.application_id
    assert r.rules_applied == enabled_pack.hygiene_policy.rule_ids()
    assert store.hygiene_path.exists()
    written = list(store.iter_hygiene_applications())
    assert len(written) == 1
    assert written[0]["application_id"] == r.application_id


def test_r16_hygiene_applications_are_append_only(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    apply_hygiene("a", pack=enabled_pack, applier_id="x", store=store)
    apply_hygiene("b", pack=enabled_pack, applier_id="y", store=store)
    written = list(store.iter_hygiene_applications())
    assert len(written) == 2


# ============================================================ R17 audit export
def test_r17_export_applications_deterministic(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    apply_hygiene("a", pack=enabled_pack, applier_id="x", store=store)
    apply_hygiene("b", pack=enabled_pack, applier_id="y", store=store)
    e1 = export_applications(store=store)
    e2 = export_applications(store=store)
    # Strip generated_at for comparison (timestamp differs by call).
    e1.pop("generated_at")
    e2.pop("generated_at")
    assert json.dumps(e1, sort_keys=True) == json.dumps(e2, sort_keys=True)
    assert e1["schema_version"] == "1"
    assert len(e1["applications"]) == 2


def test_r17_export_send_gate_deterministic(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    payload = OutboundPayload(OutboundChannel.slack, "x", ())
    evaluate_send_gate(payload, pack=enabled_pack, claim_tags=[], store=store)
    evaluate_send_gate(payload, pack=enabled_pack, claim_tags=[], store=store)
    e1 = export_send_gate(store=store)
    e2 = export_send_gate(store=store)
    e1.pop("generated_at")
    e2.pop("generated_at")
    assert json.dumps(e1, sort_keys=True) == json.dumps(e2, sort_keys=True)
    assert len(e1["decisions"]) == 2


def test_r17_export_applications_since_filter(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    apply_hygiene("a", pack=enabled_pack, applier_id="x", store=store)
    export = export_applications(since="9999-01-01T00:00:00+00:00", store=store)
    assert export["applications"] == []


def test_r17_export_send_gate_since_filter(
    enabled_pack: HonestyPack, store: ExplanationStore
) -> None:
    payload = OutboundPayload(OutboundChannel.slack, "x", ())
    evaluate_send_gate(payload, pack=enabled_pack, claim_tags=[], store=store)
    export = export_send_gate(since="9999-01-01T00:00:00+00:00", store=store)
    assert export["decisions"] == []


# ============================================================ R18 exception hierarchy
def test_r18_mixed_honesty_error_subclasses_honesty_pack_error() -> None:
    assert issubclass(MixedHonestyError, HonestyPackError)


def test_r18_hygiene_config_error_subclasses_honesty_pack_error() -> None:
    assert issubclass(HygieneConfigError, HonestyPackError)


def test_r18_pack_routing_error_subclasses_honesty_pack_error() -> None:
    assert issubclass(PackRoutingError, HonestyPackError)


# ============================================================ default-store paths (coverage)
def test_default_store_is_used_when_store_arg_omitted(
    enabled_pack: HonestyPack, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the `store is None` branch in evaluate_send_gate / apply_hygiene
    / export_* by monkeypatching get_default_store to a tmp_path store."""
    tmp_store = ExplanationStore(base_path=tmp_path / "default")
    monkeypatch.setattr(hp, "get_default_store", lambda: tmp_store)

    payload = OutboundPayload(OutboundChannel.slack, "x", ())
    evaluate_send_gate(payload, pack=enabled_pack, claim_tags=[])
    apply_hygiene("hi", pack=enabled_pack, applier_id="x")
    e_apps = export_applications()
    e_gate = export_send_gate()
    assert len(e_apps["applications"]) == 1
    assert len(e_gate["decisions"]) == 1
