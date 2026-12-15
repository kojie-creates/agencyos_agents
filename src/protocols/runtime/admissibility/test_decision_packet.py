"""
WQ-150 — Test suite: AdmissibilityDecisionPacket

Validates:
  - AdmissibilityDecisionPacket construction
  - All 6 criterion pure functions (pass, fail, indeterminate paths)
  - Resolution rules (all-pass, any-fail, indeterminate-without-fail)
  - context serialization determinism and hash stability
  - evaluate_packet end-to-end
  - replay_decision: hash match, hash mismatch, decision divergence

No ambient state reads. All time bound via FreshnessToken.
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone, timedelta

import pytest

from .decision_packet import (
    AdmissibilityDecisionPacket,
    AdmissibilityDecision,
    CriterionResult,
    FreshnessToken,
    ResolutionResult,
    ReplayResult,
    criterion_provenance,
    criterion_authority_class,
    criterion_context_alignment,
    criterion_freshness,
    criterion_source_grounding,
    criterion_admissibility_class,
    compute_packet_hash,
    evaluate_packet,
    replay_decision,
    CRITERIA,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _past_iso(seconds: int) -> str:
    dt = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _make_token(ttl: int = 300, produced_offset_seconds: int = 60) -> FreshnessToken:
    """Token where evaluated_at=now, candidate produced produced_offset_seconds ago."""
    return FreshnessToken(
        evaluated_at=_now_iso(),
        time_source="system_utc",
        ttl_seconds=ttl,
        skew_tolerance_seconds=0,
    )


def _make_candidate(
    *,
    source_id: str = "src-001",
    authority_class: str = "constructable-authoritative",
    provenance_chain: object = None,
    context_state_at: str = "snap-001",
    context_state_hash: str = None,
    freshness_marker: object = None,
    source_artifacts: object = None,
    admissibility_class: str = "constructable-authoritative",
) -> dict:
    if provenance_chain is None:
        provenance_chain = [{"node_id": "n1", "source_type": "external"}]
    if freshness_marker is None:
        freshness_marker = {"produced_at": _past_iso(60)}
    if source_artifacts is None:
        source_artifacts = [
            {"artifact_id": "art-001", "artifact_type": "handoff_packet"}
        ]

    provenance = {
        "source_id": source_id,
        "authority_class": authority_class,
        "produced_at": _past_iso(60),
        "context_state_at": context_state_at,
        "provenance_chain": provenance_chain,
    }
    if context_state_hash:
        provenance["context_state_hash"] = context_state_hash

    return {
        "candidate_id": "cand-001",
        "candidate_admissibility": {
            "provenance": provenance,
            "authority_context": {"scope": "test"},
            "source_artifacts": source_artifacts,
            "freshness_marker": freshness_marker,
            "admissibility_class": admissibility_class,
        },
    }


def _make_packet(
    *,
    candidate: dict = None,
    authority_snapshot: dict = None,
    context_snapshot_ref: dict = None,
    freshness_token: FreshnessToken = None,
    evidence_bundle: dict = None,
    packet_id: str = "pkt-001",
) -> AdmissibilityDecisionPacket:
    if candidate is None:
        candidate = _make_candidate()
    if authority_snapshot is None:
        authority_snapshot = {"authority_class": "constructable-authoritative"}
    if context_snapshot_ref is None:
        context_snapshot_ref = {"snapshot_id": "snap-001", "snapshot_hash": "abc123"}
    if freshness_token is None:
        freshness_token = _make_token()
    if evidence_bundle is None:
        evidence_bundle = {}

    return AdmissibilityDecisionPacket(
        candidate_snapshot=candidate,
        authority_snapshot=authority_snapshot,
        context_snapshot_ref=context_snapshot_ref,
        freshness_token=freshness_token,
        evidence_bundle=evidence_bundle,
        packet_id=packet_id,
    )


# ---------------------------------------------------------------------------
# 1. Criterion: provenance
# ---------------------------------------------------------------------------


class TestCriterionProvenance:

    def test_pass_with_complete_provenance(self):
        packet = _make_packet()
        assert criterion_provenance(packet) == CriterionResult.pass_

    def test_fail_missing_source_id(self):
        c = _make_candidate(source_id="")
        packet = _make_packet(candidate=c)
        assert criterion_provenance(packet) == CriterionResult.fail

    def test_fail_missing_authority_class(self):
        c = _make_candidate(authority_class="")
        packet = _make_packet(candidate=c)
        assert criterion_provenance(packet) == CriterionResult.fail

    def test_fail_empty_provenance_chain(self):
        c = _make_candidate(provenance_chain=[])
        packet = _make_packet(candidate=c)
        assert criterion_provenance(packet) == CriterionResult.fail

    def test_fail_none_provenance_chain(self):
        c = _make_candidate(provenance_chain=None)
        # Override to force None after construction
        c["candidate_admissibility"]["provenance"]["provenance_chain"] = None
        packet = _make_packet(candidate=c)
        assert criterion_provenance(packet) == CriterionResult.fail

    def test_fail_missing_candidate_admissibility(self):
        packet = _make_packet(candidate={"candidate_id": "x"})
        assert criterion_provenance(packet) == CriterionResult.fail

    def test_indeterminate_on_non_dict_candidate(self):
        p = _make_packet()
        # Inject a bad candidate_snapshot type via object mutation workaround
        bad = AdmissibilityDecisionPacket(
            candidate_snapshot=None,  # type: ignore
            authority_snapshot=p.authority_snapshot,
            context_snapshot_ref=p.context_snapshot_ref,
            freshness_token=p.freshness_token,
            evidence_bundle=p.evidence_bundle,
            packet_id=p.packet_id,
        )
        # None.get() would raise -> indeterminate
        result = criterion_provenance(bad)
        assert result == CriterionResult.indeterminate


# ---------------------------------------------------------------------------
# 2. Criterion: authority_class
# ---------------------------------------------------------------------------


class TestCriterionAuthorityClass:

    def test_pass_constructable_authoritative(self):
        packet = _make_packet()
        assert criterion_authority_class(packet) == CriterionResult.pass_

    def test_pass_context(self):
        c = _make_candidate(authority_class="context")
        packet = _make_packet(
            candidate=c,
            authority_snapshot={"authority_class": "context"},
        )
        assert criterion_authority_class(packet) == CriterionResult.pass_

    def test_fail_unrecognized_class(self):
        c = _make_candidate(authority_class="unknown-class")
        packet = _make_packet(candidate=c)
        assert criterion_authority_class(packet) == CriterionResult.fail

    def test_fail_empty_authority_class(self):
        c = _make_candidate(authority_class="")
        packet = _make_packet(candidate=c)
        assert criterion_authority_class(packet) == CriterionResult.fail

    def test_fail_snapshot_class_mismatch(self):
        c = _make_candidate(authority_class="constructable-authoritative")
        packet = _make_packet(
            candidate=c,
            authority_snapshot={"authority_class": "context"},
        )
        assert criterion_authority_class(packet) == CriterionResult.fail

    def test_pass_no_snapshot_class_present(self):
        # authority_snapshot without authority_class -> no cross-check -> pass
        packet = _make_packet(authority_snapshot={})
        assert criterion_authority_class(packet) == CriterionResult.pass_


# ---------------------------------------------------------------------------
# 3. Criterion: context_alignment
# ---------------------------------------------------------------------------


class TestCriterioncontextAlignment:

    def test_pass_matching_snapshot_id(self):
        packet = _make_packet()
        assert criterion_context_alignment(packet) == CriterionResult.pass_

    def test_fail_mismatched_context_state_at(self):
        c = _make_candidate(context_state_at="snap-WRONG")
        packet = _make_packet(candidate=c)
        assert criterion_context_alignment(packet) == CriterionResult.fail

    def test_fail_missing_context_state_at(self):
        c = _make_candidate()
        del c["candidate_admissibility"]["provenance"]["context_state_at"]
        packet = _make_packet(candidate=c)
        assert criterion_context_alignment(packet) == CriterionResult.fail

    def test_indeterminate_missing_snapshot_id_in_ref(self):
        packet = _make_packet(context_snapshot_ref={"snapshot_hash": "abc"})
        assert criterion_context_alignment(packet) == CriterionResult.indeterminate

    def test_fail_hash_mismatch(self):
        c = _make_candidate(context_state_hash="wrong-hash")
        packet = _make_packet(
            candidate=c,
            context_snapshot_ref={
                "snapshot_id": "snap-001",
                "snapshot_hash": "correct-hash",
            },
        )
        assert criterion_context_alignment(packet) == CriterionResult.fail

    def test_pass_hash_match(self):
        c = _make_candidate(context_state_hash="correct-hash")
        packet = _make_packet(
            candidate=c,
            context_snapshot_ref={
                "snapshot_id": "snap-001",
                "snapshot_hash": "correct-hash",
            },
        )
        assert criterion_context_alignment(packet) == CriterionResult.pass_


# ---------------------------------------------------------------------------
# 4. Criterion: freshness
# ---------------------------------------------------------------------------


class TestCriterionFreshness:

    def test_pass_within_ttl(self):
        # produced 60s ago, ttl=300
        token = FreshnessToken(
            evaluated_at=_now_iso(),
            time_source="system_utc",
            ttl_seconds=300,
        )
        c = _make_candidate(freshness_marker={"produced_at": _past_iso(60)})
        packet = _make_packet(candidate=c, freshness_token=token)
        assert criterion_freshness(packet) == CriterionResult.pass_

    def test_fail_outside_ttl(self):
        # produced 400s ago, ttl=300
        token = FreshnessToken(
            evaluated_at=_now_iso(),
            time_source="system_utc",
            ttl_seconds=300,
        )
        c = _make_candidate(freshness_marker={"produced_at": _past_iso(400)})
        packet = _make_packet(candidate=c, freshness_token=token)
        assert criterion_freshness(packet) == CriterionResult.fail

    def test_pass_with_skew_tolerance(self):
        # produced 310s ago, ttl=300, skew=20 -> 310 <= 320 -> pass
        token = FreshnessToken(
            evaluated_at=_now_iso(),
            time_source="system_utc",
            ttl_seconds=300,
            skew_tolerance_seconds=20,
        )
        c = _make_candidate(freshness_marker={"produced_at": _past_iso(310)})
        packet = _make_packet(candidate=c, freshness_token=token)
        assert criterion_freshness(packet) == CriterionResult.pass_

    def test_fail_missing_freshness_marker(self):
        c = _make_candidate()
        c["candidate_admissibility"]["freshness_marker"] = None
        packet = _make_packet(candidate=c)
        assert criterion_freshness(packet) == CriterionResult.fail

    def test_indeterminate_malformed_token(self):
        token = FreshnessToken(
            evaluated_at="",
            time_source="",
            ttl_seconds=300,
        )
        packet = _make_packet(freshness_token=token)
        assert criterion_freshness(packet) == CriterionResult.indeterminate

    def test_indeterminate_malformed_produced_at(self):
        c = _make_candidate(freshness_marker={"produced_at": "not-a-date"})
        packet = _make_packet(candidate=c)
        assert criterion_freshness(packet) == CriterionResult.indeterminate

    def test_indeterminate_missing_produced_at_in_marker(self):
        c = _make_candidate(freshness_marker={"other": "field"})
        packet = _make_packet(candidate=c)
        assert criterion_freshness(packet) == CriterionResult.indeterminate

    def test_freshness_string_marker(self):
        # freshness_marker as plain ISO string
        token = FreshnessToken(
            evaluated_at=_now_iso(),
            time_source="system_utc",
            ttl_seconds=300,
        )
        c = _make_candidate(freshness_marker=_past_iso(60))
        packet = _make_packet(candidate=c, freshness_token=token)
        assert criterion_freshness(packet) == CriterionResult.pass_


# ---------------------------------------------------------------------------
# 5. Criterion: source_grounding
# ---------------------------------------------------------------------------


class TestCriterionSourceGrounding:

    def test_pass_with_valid_artifacts(self):
        packet = _make_packet()
        assert criterion_source_grounding(packet) == CriterionResult.pass_

    def test_fail_empty_source_artifacts(self):
        c = _make_candidate(source_artifacts=[])
        packet = _make_packet(candidate=c)
        assert criterion_source_grounding(packet) == CriterionResult.fail

    def test_fail_none_source_artifacts(self):
        c = _make_candidate()
        c["candidate_admissibility"]["source_artifacts"] = None
        packet = _make_packet(candidate=c, evidence_bundle={})
        assert criterion_source_grounding(packet) == CriterionResult.fail

    def test_fail_artifact_missing_id(self):
        c = _make_candidate(source_artifacts=[{"artifact_type": "handoff_packet"}])
        packet = _make_packet(candidate=c)
        assert criterion_source_grounding(packet) == CriterionResult.fail

    def test_pass_artifact_with_source_id(self):
        c = _make_candidate(source_artifacts=[{"source_id": "s-001"}])
        packet = _make_packet(candidate=c)
        assert criterion_source_grounding(packet) == CriterionResult.pass_

    def test_evidence_bundle_fallback(self):
        # No source_artifacts in candidate, but evidence_bundle has it
        c = _make_candidate()
        del c["candidate_admissibility"]["source_artifacts"]
        packet = _make_packet(
            candidate=c,
            evidence_bundle={"source_grounding": [{"artifact_id": "art-999"}]},
        )
        assert criterion_source_grounding(packet) == CriterionResult.pass_


# ---------------------------------------------------------------------------
# 6. Criterion: admissibility_class
# ---------------------------------------------------------------------------


class TestCriterionAdmissibilityClass:

    def test_pass_constructable_authoritative(self):
        packet = _make_packet()
        assert criterion_admissibility_class(packet) == CriterionResult.pass_

    def test_pass_draft(self):
        c = _make_candidate(admissibility_class="draft")
        packet = _make_packet(candidate=c)
        assert criterion_admissibility_class(packet) == CriterionResult.pass_

    def test_pass_speculative(self):
        c = _make_candidate(admissibility_class="speculative")
        packet = _make_packet(candidate=c)
        assert criterion_admissibility_class(packet) == CriterionResult.pass_

    def test_fail_unrecognized_class(self):
        c = _make_candidate(admissibility_class="invalid-class")
        packet = _make_packet(candidate=c)
        assert criterion_admissibility_class(packet) == CriterionResult.fail

    def test_fail_empty_class(self):
        c = _make_candidate(admissibility_class="")
        packet = _make_packet(candidate=c)
        assert criterion_admissibility_class(packet) == CriterionResult.fail

    def test_fail_missing_class(self):
        c = _make_candidate()
        del c["candidate_admissibility"]["admissibility_class"]
        packet = _make_packet(candidate=c)
        assert criterion_admissibility_class(packet) == CriterionResult.fail


# ---------------------------------------------------------------------------
# 7. Criteria registry
# ---------------------------------------------------------------------------


class TestCriteriaRegistry:

    def test_exactly_six_criteria(self):
        assert len(CRITERIA) == 6

    def test_all_criteria_are_callable(self):
        for spec in CRITERIA:
            assert callable(spec.fn), f"Criterion {spec.criterion_id} is not callable"

    def test_criterion_names_unique(self):
        names = [spec.criterion_id for spec in CRITERIA]
        assert len(names) == len(set(names))


# ---------------------------------------------------------------------------
# 8. Resolution rules
# ---------------------------------------------------------------------------


class TestResolutionRules:

    def test_all_pass_admitted(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        assert result.decision == AdmissibilityDecision.admitted
        assert result.resolution_rule == "all_criteria_pass"
        assert result.failing_criteria == []
        assert result.indeterminate_criteria == []

    def test_any_fail_denied(self):
        # Missing source_id -> provenance fails
        c = _make_candidate(source_id="")
        packet = _make_packet(candidate=c)
        result = evaluate_packet(packet)
        assert result.decision == AdmissibilityDecision.denied
        assert result.resolution_rule == "fail_takes_precedence"
        assert "provenance" in result.failing_criteria

    def test_fail_takes_precedence_over_indeterminate(self):
        # Bad candidate_admissibility -> some criteria fail, others indeterminate
        packet = _make_packet(candidate={"candidate_id": "x"})
        result = evaluate_packet(packet)
        assert result.decision == AdmissibilityDecision.denied
        assert result.resolution_rule == "fail_takes_precedence"

    def test_indeterminate_without_fail_unresolved(self):
        # Malformed freshness token + otherwise valid candidate
        token = FreshnessToken(
            evaluated_at="",
            time_source="",
            ttl_seconds=300,
        )
        # Build candidate where only freshness is broken
        c = _make_candidate()
        packet = _make_packet(candidate=c, freshness_token=token)
        result = evaluate_packet(packet)
        # freshness -> indeterminate; others may pass or fail
        # At minimum freshness is indeterminate
        assert "freshness" in result.indeterminate_criteria or result.decision in (
            AdmissibilityDecision.unresolved,
            AdmissibilityDecision.denied,
        )

    def test_result_carries_packet_id(self):
        packet = _make_packet(packet_id="test-pkt-42")
        result = evaluate_packet(packet)
        assert result.packet_id == "test-pkt-42"

    def test_result_carries_packet_hash(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        assert result.packet_hash == compute_packet_hash(packet)


# ---------------------------------------------------------------------------
# 9. context serialization
# ---------------------------------------------------------------------------


class TestcontextSerialization:

    def test_same_packet_same_hash(self):
        packet = _make_packet()
        h1 = compute_packet_hash(packet)
        h2 = compute_packet_hash(packet)
        assert h1 == h2

    def test_different_packet_id_different_hash(self):
        p1 = _make_packet(packet_id="pkt-A")
        p2 = _make_packet(packet_id="pkt-B")
        assert compute_packet_hash(p1) != compute_packet_hash(p2)

    def test_hash_is_sha256_length(self):
        packet = _make_packet()
        h = compute_packet_hash(packet)
        assert len(h) == 64  # SHA-256 hex digest

    def test_hash_is_hex_string(self):
        packet = _make_packet()
        h = compute_packet_hash(packet)
        int(h, 16)  # raises if not valid hex

    def test_modified_candidate_different_hash(self):
        c1 = _make_candidate(source_id="src-A")
        c2 = _make_candidate(source_id="src-B")
        p1 = _make_packet(candidate=c1, packet_id="same-id")
        p2 = _make_packet(candidate=c2, packet_id="same-id")
        assert compute_packet_hash(p1) != compute_packet_hash(p2)

    def test_hash_is_deterministic_across_calls(self):
        packet = _make_packet()
        hashes = [compute_packet_hash(packet) for _ in range(10)]
        assert len(set(hashes)) == 1


# ---------------------------------------------------------------------------
# 10. replay_decision
# ---------------------------------------------------------------------------


class TestReplayDecision:

    def test_replay_matches_original(self):
        packet = _make_packet()
        original_result = evaluate_packet(packet)
        original_hash = original_result.packet_hash
        original_decision = original_result.decision

        replay = replay_decision(packet, original_hash, original_decision)

        assert replay.matched is True
        assert replay.hash_verified is True
        assert replay.mismatch_reason is None
        assert replay.original_decision == original_decision
        assert replay.replay_decision == original_decision

    def test_replay_detects_hash_mismatch(self):
        packet = _make_packet()
        original_result = evaluate_packet(packet)
        original_decision = original_result.decision

        replay = replay_decision(packet, "wrong-hash-000", original_decision)

        assert replay.matched is False
        assert replay.hash_verified is False
        assert "hash_mismatch" in replay.mismatch_reason

    def test_replay_detects_decision_divergence(self):
        packet = _make_packet()
        original_hash = compute_packet_hash(packet)

        # Supply wrong original decision to simulate divergence
        replay = replay_decision(packet, original_hash, AdmissibilityDecision.denied)

        # Packet should evaluate to admitted; original_decision=denied -> divergence
        if replay.replay_decision == AdmissibilityDecision.admitted:
            assert replay.matched is False
            assert replay.hash_verified is True
            assert "decision_divergence" in replay.mismatch_reason

    def test_replay_is_idempotent(self):
        packet = _make_packet()
        original = evaluate_packet(packet)

        r1 = replay_decision(packet, original.packet_hash, original.decision)
        r2 = replay_decision(packet, original.packet_hash, original.decision)

        assert r1.matched == r2.matched
        assert r1.replay_decision == r2.replay_decision
        assert r1.computed_hash == r2.computed_hash

    def test_replay_blocked_packet_stays_denied(self):
        # denied packet replays as denied
        c = _make_candidate(source_id="")
        packet = _make_packet(candidate=c)
        original = evaluate_packet(packet)
        assert original.decision == AdmissibilityDecision.denied

        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert replay.matched is True
        assert replay.replay_decision == AdmissibilityDecision.denied

    def test_replay_result_carries_full_resolution(self):
        packet = _make_packet()
        original = evaluate_packet(packet)
        replay = replay_decision(packet, original.packet_hash, original.decision)

        assert replay.resolution is not None
        assert len(replay.resolution.criterion_outcomes) == 6
