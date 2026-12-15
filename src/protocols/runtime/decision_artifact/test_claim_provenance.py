"""Tests for WQ-UNI-3335 claim provenance contract."""

from __future__ import annotations

import json

import pytest

from src.protocols.runtime.decision_artifact.claim_provenance import (
    EVIDENCE_ORIGIN_BRIDGE,
    HIGH_RISK_INSUFFICIENT_ORIGINS,
    ClaimOrigin,
    ClaimProvenanceRecord,
    ClaimSupportStatus,
    DiscourseSourceMetadata,
    DiscourseSourceType,
    DiscourseVerificationState,
    hash_claim_text,
    make_claim_record,
)


def test_hash_claim_text_is_deterministic_and_whitespace_normalized() -> None:
    a = hash_claim_text("OBEXGATE  enforces  policies.")
    b = hash_claim_text("OBEXGATE enforces policies.")
    assert a == b
    assert len(a) == 64


def test_make_claim_record_binds_claim_to_decision() -> None:
    r1 = make_claim_record(
        decision_id="dec-1",
        claim_text="82 engines deployed.",
        origin=ClaimOrigin.evidence,
        support_status=ClaimSupportStatus.supported,
        support_refs=["docs/obexgate_compliance.md#L1"],
    )
    r2 = make_claim_record(
        decision_id="dec-2",
        claim_text="82 engines deployed.",
        origin=ClaimOrigin.evidence,
        support_status=ClaimSupportStatus.supported,
        support_refs=["docs/obexgate_compliance.md#L1"],
    )
    assert r1.claim_text_hash == r2.claim_text_hash
    assert r1.claim_id != r2.claim_id  # different decisions, distinct claim_ids


def test_export_hash_changes_when_field_changes() -> None:
    r1 = make_claim_record(
        decision_id="d",
        claim_text="x",
        origin=ClaimOrigin.evidence,
        support_status=ClaimSupportStatus.supported,
        support_refs=["a.md"],
        created_at="2026-05-11T00:00:00+00:00",
    )
    r2 = make_claim_record(
        decision_id="d",
        claim_text="x",
        origin=ClaimOrigin.evidence,
        support_status=ClaimSupportStatus.partial,  # changed
        support_refs=["a.md"],
        created_at="2026-05-11T00:00:00+00:00",
    )
    assert r1.export_hash() != r2.export_hash()


def test_canonical_json_is_deterministic() -> None:
    r = make_claim_record(
        decision_id="d",
        claim_text="x",
        origin=ClaimOrigin.evidence,
        support_status=ClaimSupportStatus.supported,
        support_refs=["a.md", "b.md"],
        created_at="2026-05-11T00:00:00+00:00",
    )
    # Stable across repeated serialization.
    assert r.canonical_json() == r.canonical_json()
    # And key-sorted.
    payload = json.loads(r.canonical_json())
    assert list(payload.keys()) == sorted(payload.keys())


@pytest.mark.parametrize(
    "origin",
    [
        ClaimOrigin.model_derived,
        ClaimOrigin.discourse_derived,
        ClaimOrigin.unsupported_assertion,
        ClaimOrigin.unknown,
        ClaimOrigin.disputed,
    ],
)
def test_high_risk_rejection_for_weak_origins(origin: ClaimOrigin) -> None:
    r = make_claim_record(
        decision_id="d",
        claim_text="weak claim",
        origin=origin,
        support_status=ClaimSupportStatus.supported,
        support_refs=["a.md"],
    )
    assert r.can_satisfy_high_risk_proof() is False
    assert origin in HIGH_RISK_INSUFFICIENT_ORIGINS


def test_high_risk_accepts_evidence_with_refs_and_supported_status() -> None:
    r = make_claim_record(
        decision_id="d",
        claim_text="strong claim",
        origin=ClaimOrigin.evidence,
        support_status=ClaimSupportStatus.supported,
        support_refs=["docs/x.md"],
        ingestion_verified=True,
        ingestion_verification_ref="ingest-ev-001",
    )
    assert r.can_satisfy_high_risk_proof() is True


def test_high_risk_rejects_evidence_without_refs() -> None:
    r = make_claim_record(
        decision_id="d",
        claim_text="strong claim",
        origin=ClaimOrigin.evidence,
        support_status=ClaimSupportStatus.supported,
        support_refs=[],
    )
    assert r.can_satisfy_high_risk_proof() is False


def test_high_risk_rejects_partial_support() -> None:
    r = make_claim_record(
        decision_id="d",
        claim_text="x",
        origin=ClaimOrigin.evidence,
        support_status=ClaimSupportStatus.partial,
        support_refs=["a.md"],
    )
    assert r.can_satisfy_high_risk_proof() is False


def test_decision_id_required() -> None:
    with pytest.raises(ValueError):
        make_claim_record(
            decision_id="",
            claim_text="x",
            origin=ClaimOrigin.evidence,
        )


def test_confidence_range_enforced() -> None:
    with pytest.raises(ValueError):
        make_claim_record(
            decision_id="d",
            claim_text="x",
            origin=ClaimOrigin.evidence,
            confidence=1.5,
        )


def test_envelope_bridge_known_origins_map() -> None:
    # The five origins that have a direct evidence envelope equivalent.
    for origin in (
        ClaimOrigin.evidence,
        ClaimOrigin.human_attested,
        ClaimOrigin.system_observed,
        ClaimOrigin.external_signed,
        ClaimOrigin.model_derived,
        ClaimOrigin.discourse_derived,
        ClaimOrigin.unknown,
        ClaimOrigin.disputed,
    ):
        assert origin in EVIDENCE_ORIGIN_BRIDGE


def test_envelope_bridge_omits_pure_inference_origins() -> None:
    # These have no direct envelope equivalent; envelope rejects them at write.
    assert ClaimOrigin.assertion not in EVIDENCE_ORIGIN_BRIDGE
    assert ClaimOrigin.inference not in EVIDENCE_ORIGIN_BRIDGE
    assert ClaimOrigin.unsupported_assertion not in EVIDENCE_ORIGIN_BRIDGE


def test_to_envelope_origin_returns_none_for_inference() -> None:
    r = make_claim_record(
        decision_id="d",
        claim_text="x",
        origin=ClaimOrigin.inference,
    )
    assert r.to_envelope_origin() is None


def test_record_is_frozen() -> None:
    r = make_claim_record(
        decision_id="d", claim_text="x", origin=ClaimOrigin.evidence
    )
    with pytest.raises(Exception):
        r.origin = ClaimOrigin.unknown  # type: ignore[misc]


# --- WQ-UNI-3342 discourse-derived claim tests ---


def test_discourse_source_metadata_all_fields() -> None:
    meta = DiscourseSourceMetadata(
        source_type=DiscourseSourceType.social_post,
        url="https://linkedin.com/posts/obexgate",
        capture_date="2026-05-01",
        verification_state=DiscourseVerificationState.unverified,
    )
    assert meta.source_type == DiscourseSourceType.social_post
    assert meta.url == "https://linkedin.com/posts/obexgate"
    assert meta.capture_date == "2026-05-01"
    assert meta.verification_state == DiscourseVerificationState.unverified


def test_claim_record_with_discourse_metadata() -> None:
    meta = DiscourseSourceMetadata(
        source_type=DiscourseSourceType.conversation_derived,
        verification_state=DiscourseVerificationState.requires_human_review,
    )
    r = make_claim_record(
        decision_id="d",
        claim_text="OBEXGATE is the only solution.",
        origin=ClaimOrigin.discourse_derived,
        support_status=ClaimSupportStatus.conversation_derived_only,
        support_refs=[],
        notes="LinkedIn thread 2026-05-01",
    )
    # Attach frozen metadata via object.__setattr__ since record is frozen.
    object.__setattr__(r, "discourse_metadata", meta)
    assert r.discourse_metadata is not None
    assert r.discourse_metadata.source_type == DiscourseSourceType.conversation_derived
    assert r.discourse_metadata.verification_state == DiscourseVerificationState.requires_human_review


def test_discourse_claim_cannot_satisfy_high_risk() -> None:
    meta = DiscourseSourceMetadata(
        source_type=DiscourseSourceType.social_post,
        verification_state=DiscourseVerificationState.unverified,
    )
    r = make_claim_record(
        decision_id="d",
        claim_text="We have 88 engines deployed.",
        origin=ClaimOrigin.discourse_derived,
        support_status=ClaimSupportStatus.unsupported,
    )
    object.__setattr__(r, "discourse_metadata", meta)
    assert r.can_satisfy_high_risk_proof() is False
    assert ClaimOrigin.discourse_derived in HIGH_RISK_INSUFFICIENT_ORIGINS


def test_discourse_canonical_json_includes_metadata() -> None:
    meta = DiscourseSourceMetadata(
        source_type=DiscourseSourceType.newsletter,
        url="https://example.com/newsletter",
        capture_date="2026-05-10",
        verification_state=DiscourseVerificationState.unverified,
    )
    r = make_claim_record(
        decision_id="d",
        claim_text="OBEXGATE covers 8 jurisdictions.",
        origin=ClaimOrigin.discourse_derived,
        created_at="2026-05-11T00:00:00+00:00",
    )
    object.__setattr__(r, "discourse_metadata", meta)
    payload = json.loads(r.canonical_json())
    assert "discourse_metadata" in payload
    dm = payload["discourse_metadata"]
    assert dm["source_type"] == "newsletter"
    assert dm["url"] == "https://example.com/newsletter"
    assert dm["capture_date"] == "2026-05-10"
    assert dm["verification_state"] == "unverified"


def test_claim_support_status_conversation_derived() -> None:
    assert ClaimSupportStatus.conversation_derived_only.value == "conversation_derived_only"
    assert ClaimSupportStatus.not_checked.value == "not_checked"


def test_discourse_source_types_comprehensive() -> None:
    types = {e.value for e in DiscourseSourceType}
    expected = {"ai_summary", "social_post", "newsletter", "platform_vocabulary", "conversation_derived"}
    assert types == expected
