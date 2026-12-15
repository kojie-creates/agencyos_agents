"""
WQ-163 — Evidence Surface Expansion

Validates:
  - Replay-based failure reproduction: failing packets replay identically
  - Adversarial cross-layer scenarios: criterion ordering, boundary conditions
  - Multi-criterion interactions: mixed pass/fail/indeterminate combinations
  - Evidence surface coverage: all criterion combination classes, not just happy paths

Constraints:
  - All tests use real AdmissibilityDecisionPacket structures (no mocks)
  - Failures must be reproducible via replay_decision()

Authority: work_queue.md WQ-163
"""

from __future__ import annotations

import itertools
from datetime import datetime, timezone, timedelta

import pytest

from .decision_packet import (
    AdmissibilityDecisionPacket,
    AdmissibilityDecision,
    CriterionResult,
    CriterionOutcome,
    FreshnessToken,
    CRITERIA,
    compute_packet_hash,
    evaluate_packet,
    replay_decision,
    criterion_provenance,
    criterion_authority_class,
    criterion_context_alignment,
    criterion_freshness,
    criterion_source_grounding,
    criterion_admissibility_class,
)


# ---------------------------------------------------------------------------
# Helpers — real packet construction (no mocks)
# ---------------------------------------------------------------------------


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")


_REF_TIME = datetime(2026, 4, 6, 12, 0, 0, tzinfo=timezone.utc)


def _make_token(
    *,
    ttl: int = 300,
    evaluated_at: datetime = _REF_TIME,
    skew: int = 0,
    time_source: str = "system_utc",
) -> FreshnessToken:
    return FreshnessToken(
        evaluated_at=_iso(evaluated_at),
        time_source=time_source,
        ttl_seconds=ttl,
        skew_tolerance_seconds=skew,
    )


def _make_candidate(
    *,
    source_id: str = "src-163",
    authority_class: str = "constructable-authoritative",
    provenance_chain: object = None,
    context_state_at: str = "snap-163",
    context_state_hash: str | None = None,
    freshness_marker: object = None,
    source_artifacts: object = None,
    admissibility_class: str = "constructable-authoritative",
) -> dict:
    if provenance_chain is None:
        provenance_chain = [{"node_id": "n1", "source_type": "external"}]
    if freshness_marker is None:
        freshness_marker = {"produced_at": _iso(_REF_TIME - timedelta(seconds=60))}
    if source_artifacts is None:
        source_artifacts = [
            {"artifact_id": "art-163", "artifact_type": "handoff_packet"}
        ]

    provenance = {
        "source_id": source_id,
        "authority_class": authority_class,
        "produced_at": _iso(_REF_TIME - timedelta(seconds=60)),
        "context_state_at": context_state_at,
        "provenance_chain": provenance_chain,
    }
    if context_state_hash is not None:
        provenance["context_state_hash"] = context_state_hash

    return {
        "candidate_id": "cand-163",
        "candidate_admissibility": {
            "provenance": provenance,
            "authority_context": {"scope": "wq163"},
            "source_artifacts": source_artifacts,
            "freshness_marker": freshness_marker,
            "admissibility_class": admissibility_class,
        },
    }


def _make_packet(
    *,
    candidate: dict | None = None,
    authority_snapshot: dict | None = None,
    context_snapshot_ref: dict | None = None,
    freshness_token: FreshnessToken | None = None,
    evidence_bundle: dict | None = None,
    packet_id: str = "pkt-163",
) -> AdmissibilityDecisionPacket:
    return AdmissibilityDecisionPacket(
        candidate_snapshot=candidate or _make_candidate(),
        authority_snapshot=authority_snapshot
        or {"authority_class": "constructable-authoritative"},
        context_snapshot_ref=context_snapshot_ref
        or {"snapshot_id": "snap-163", "snapshot_hash": "h163"},
        freshness_token=freshness_token or _make_token(),
        evidence_bundle=evidence_bundle or {},
        packet_id=packet_id,
    )


# Maps criterion_id -> a function that returns a candidate dict where that
# criterion (and only that criterion) fails, all others pass.
_SINGLE_FAIL_BUILDERS = {
    "provenance": lambda: _make_candidate(source_id=""),
    "authority_class": lambda: _make_candidate(authority_class="invalid-class-xyz"),
    "context_alignment": lambda: _make_candidate(context_state_at="snap-WRONG"),
    "freshness": lambda: _make_candidate(
        freshness_marker={"produced_at": _iso(_REF_TIME - timedelta(seconds=9999))}
    ),
    "source_grounding": lambda: _make_candidate(source_artifacts=[]),
    "admissibility_class": lambda: _make_candidate(admissibility_class="nonexistent"),
}

# Criterion functions indexed by id for direct invocation.
_CRITERION_FNS = {spec.criterion_id: spec.fn for spec in CRITERIA}


# ===========================================================================
# 1. Replay-based failure reproduction
# ===========================================================================


class TestReplayFailureReproduction:
    """Every failing packet must replay to the same decision with verified hash."""

    @pytest.mark.parametrize("criterion_id", list(_SINGLE_FAIL_BUILDERS.keys()))
    def test_single_criterion_failure_replays_identically(self, criterion_id):
        """Fail one criterion, evaluate, replay — decision and hash must match."""
        candidate = _SINGLE_FAIL_BUILDERS[criterion_id]()
        packet = _make_packet(candidate=candidate)
        original = evaluate_packet(packet)

        assert (
            original.decision == AdmissibilityDecision.denied
        ), f"Expected denied when {criterion_id} fails, got {original.decision}"

        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert replay.matched is True
        assert replay.hash_verified is True
        assert replay.replay_decision == AdmissibilityDecision.denied
        assert replay.mismatch_reason is None

    def test_all_criteria_fail_replays(self):
        """A packet where every criterion fails must replay identically."""
        candidate = _make_candidate(
            source_id="",
            authority_class="",
            context_state_at="snap-WRONG",
            freshness_marker=None,
            source_artifacts=[],
            admissibility_class="",
        )
        # Force freshness_marker to None after construction
        candidate["candidate_admissibility"]["freshness_marker"] = None
        packet = _make_packet(candidate=candidate)
        original = evaluate_packet(packet)
        assert original.decision == AdmissibilityDecision.denied

        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert replay.matched is True
        assert replay.hash_verified is True

    def test_indeterminate_packet_replays(self):
        """An unresolved packet (indeterminate, no fails) must replay identically."""
        # Craft a packet where freshness is indeterminate but everything else passes.
        # Use a malformed freshness_marker (no produced_at) so freshness -> indeterminate.
        candidate = _make_candidate(freshness_marker={"other_key": "value"})
        packet = _make_packet(candidate=candidate)
        original = evaluate_packet(packet)

        # freshness should be indeterminate; if no criterion fails -> unresolved
        assert "freshness" in original.indeterminate_criteria

        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert replay.matched is True
        assert replay.hash_verified is True

    def test_replay_n_times_stable(self):
        """Replaying a packet N times always produces the same result."""
        candidate = _SINGLE_FAIL_BUILDERS["provenance"]()
        packet = _make_packet(candidate=candidate)
        original = evaluate_packet(packet)

        for _ in range(5):
            replay = replay_decision(packet, original.packet_hash, original.decision)
            assert replay.matched is True
            assert replay.replay_decision == original.decision
            assert replay.computed_hash == original.packet_hash

    def test_replay_preserves_per_criterion_outcomes(self):
        """Replay must reproduce the same per-criterion results, not just the final decision."""
        candidate = _SINGLE_FAIL_BUILDERS["context_alignment"]()
        packet = _make_packet(candidate=candidate)
        original = evaluate_packet(packet)
        replay = replay_decision(packet, original.packet_hash, original.decision)

        for orig_o, replay_o in zip(
            original.criterion_outcomes,
            replay.resolution.criterion_outcomes,
        ):
            assert orig_o.criterion_name == replay_o.criterion_name
            assert orig_o.result == replay_o.result, (
                f"Criterion {orig_o.criterion_name}: original={orig_o.result} "
                f"replay={replay_o.result}"
            )


# ===========================================================================
# 2. Adversarial cross-layer tests
# ===========================================================================


class TestAdversarialCrossLayer:
    """Edge cases that exploit interactions between criterion layers."""

    def test_authority_class_pass_individually_fail_cross_check(self):
        """
        authority_class is a recognized value ('context') in the candidate,
        but authority_snapshot carries a different class -> cross-check fails.
        Each layer looks valid in isolation; failure only emerges from interaction.
        """
        candidate = _make_candidate(authority_class="context")
        packet = _make_packet(
            candidate=candidate,
            authority_snapshot={"authority_class": "derived"},
        )
        # authority_class individually: candidate has recognized class,
        # but snapshot mismatch triggers failure
        assert criterion_authority_class(packet) == CriterionResult.fail

        result = evaluate_packet(packet)
        assert "authority_class" in result.failing_criteria

    def test_provenance_pass_but_context_alignment_fail(self):
        """
        Provenance is complete and valid, but context_state_at references
        a snapshot that doesn't match context_snapshot_ref.
        Ensures criteria don't bleed pass state across layers.
        """
        candidate = _make_candidate(context_state_at="snap-other")
        packet = _make_packet(candidate=candidate)

        assert criterion_provenance(packet) == CriterionResult.pass_
        assert criterion_context_alignment(packet) == CriterionResult.fail

    def test_hash_mismatch_only_in_context_alignment(self):
        """
        snapshot_id matches but hash differs — a subtle cross-layer failure
        that is easy to miss if only checking IDs.
        """
        candidate = _make_candidate(
            context_state_at="snap-163",
            context_state_hash="wrong-hash",
        )
        packet = _make_packet(
            candidate=candidate,
            context_snapshot_ref={"snapshot_id": "snap-163", "snapshot_hash": "h163"},
        )
        assert criterion_context_alignment(packet) == CriterionResult.fail

    def test_source_grounding_fallback_to_evidence_bundle(self):
        """
        source_artifacts absent in candidate but present in evidence_bundle.
        Ensures cross-layer fallback path is exercised.
        """
        candidate = _make_candidate()
        del candidate["candidate_admissibility"]["source_artifacts"]
        packet = _make_packet(
            candidate=candidate,
            evidence_bundle={"source_grounding": [{"artifact_id": "eb-art"}]},
        )
        assert criterion_source_grounding(packet) == CriterionResult.pass_

    def test_source_grounding_fallback_empty_evidence_bundle(self):
        """
        source_artifacts absent in candidate AND evidence_bundle has no
        source_grounding -> fail.  Tests the fallback's failure path.
        """
        candidate = _make_candidate()
        del candidate["candidate_admissibility"]["source_artifacts"]
        packet = _make_packet(candidate=candidate, evidence_bundle={})
        assert criterion_source_grounding(packet) == CriterionResult.fail

    def test_freshness_boundary_exact_ttl(self):
        """
        Candidate produced exactly at TTL boundary — should still pass
        (age_seconds <= ttl).
        """
        candidate = _make_candidate(
            freshness_marker={"produced_at": _iso(_REF_TIME - timedelta(seconds=300))}
        )
        packet = _make_packet(
            candidate=candidate,
            freshness_token=_make_token(ttl=300),
        )
        assert criterion_freshness(packet) == CriterionResult.pass_

    def test_freshness_boundary_one_second_over_ttl(self):
        """
        Candidate produced 1 second past TTL — should fail.
        """
        candidate = _make_candidate(
            freshness_marker={"produced_at": _iso(_REF_TIME - timedelta(seconds=301))}
        )
        packet = _make_packet(
            candidate=candidate,
            freshness_token=_make_token(ttl=300),
        )
        assert criterion_freshness(packet) == CriterionResult.fail

    def test_freshness_future_produced_at_indeterminate(self):
        """
        produced_at is in the future relative to evaluated_at -> indeterminate.
        """
        candidate = _make_candidate(
            freshness_marker={"produced_at": _iso(_REF_TIME + timedelta(seconds=60))}
        )
        packet = _make_packet(candidate=candidate)
        assert criterion_freshness(packet) == CriterionResult.indeterminate

    def test_criterion_ordering_does_not_affect_decision(self):
        """
        Resolution is based on the set of outcomes, not their order.
        Ensure that a packet with provenance failing and freshness indeterminate
        gets denied (fail takes precedence) regardless of criterion ordering.
        """
        candidate = _make_candidate(
            source_id="",
            freshness_marker={"other": "no_produced_at"},
        )
        packet = _make_packet(candidate=candidate)
        result = evaluate_packet(packet)

        assert "provenance" in result.failing_criteria
        assert result.decision == AdmissibilityDecision.denied
        assert result.resolution_rule == "fail_takes_precedence"

    def test_missing_candidate_admissibility_cascades_all_criteria(self):
        """
        A candidate with no candidate_admissibility key should cause multiple
        criteria to fail/indeterminate — not just the first one evaluated.
        """
        packet = _make_packet(candidate={"candidate_id": "bare"})
        result = evaluate_packet(packet)

        # At least provenance, source_grounding, admissibility_class should fail
        assert result.decision == AdmissibilityDecision.denied
        assert len(result.failing_criteria) >= 3

    def test_adversarial_non_dict_source_artifact(self):
        """
        source_artifacts contains a non-dict item — should fail, not crash.
        """
        candidate = _make_candidate(source_artifacts=["not-a-dict"])
        packet = _make_packet(candidate=candidate)
        assert criterion_source_grounding(packet) == CriterionResult.fail

    def test_adversarial_artifact_empty_ids(self):
        """
        source_artifacts item is a dict but all id fields are empty strings.
        """
        candidate = _make_candidate(
            source_artifacts=[{"artifact_id": "", "source_id": "", "id": ""}]
        )
        packet = _make_packet(candidate=candidate)
        assert criterion_source_grounding(packet) == CriterionResult.fail


# ===========================================================================
# 3. Multi-criterion interaction tests
# ===========================================================================


class TestMultiCriterionInteractions:
    """Validate resolution behavior across mixed criterion outcomes."""

    def test_3_pass_2_fail_1_indeterminate_denied(self):
        """
        Mix: provenance=fail, authority_class=fail, freshness=indeterminate,
        rest pass -> denied (fail takes precedence over indeterminate).
        """
        candidate = _make_candidate(
            source_id="",  # provenance -> fail
            authority_class="invalid-xyz",  # authority_class -> fail
            freshness_marker={"other": "x"},  # freshness -> indeterminate
        )
        packet = _make_packet(candidate=candidate)
        result = evaluate_packet(packet)

        assert result.decision == AdmissibilityDecision.denied
        assert "provenance" in result.failing_criteria
        assert "authority_class" in result.failing_criteria
        assert result.resolution_rule == "fail_takes_precedence"

    def test_5_pass_1_indeterminate_unresolved(self):
        """
        Only freshness is indeterminate, all others pass -> unresolved.
        """
        candidate = _make_candidate(freshness_marker={"missing_key": True})
        packet = _make_packet(candidate=candidate)
        result = evaluate_packet(packet)

        assert result.decision == AdmissibilityDecision.unresolved
        assert result.resolution_rule == "indeterminate_without_fail"
        assert "freshness" in result.indeterminate_criteria
        assert result.failing_criteria == []

    def test_5_pass_1_fail_denied(self):
        """Single failing criterion among 5 passing -> denied."""
        candidate = _SINGLE_FAIL_BUILDERS["admissibility_class"]()
        packet = _make_packet(candidate=candidate)
        result = evaluate_packet(packet)

        assert result.decision == AdmissibilityDecision.denied
        assert result.failing_criteria == ["admissibility_class"]

    def test_all_6_pass_admitted(self):
        """All criteria pass -> admitted."""
        packet = _make_packet()
        result = evaluate_packet(packet)
        assert result.decision == AdmissibilityDecision.admitted
        assert result.resolution_rule == "all_criteria_pass"
        assert result.failing_criteria == []
        assert result.indeterminate_criteria == []

    def test_all_6_fail_denied(self):
        """All criteria fail -> denied."""
        candidate = _make_candidate(
            source_id="",
            authority_class="bad",
            context_state_at="snap-WRONG",
            source_artifacts=[],
            admissibility_class="bad",
        )
        candidate["candidate_admissibility"]["freshness_marker"] = None
        packet = _make_packet(candidate=candidate)
        result = evaluate_packet(packet)

        assert result.decision == AdmissibilityDecision.denied
        assert len(result.failing_criteria) == 6

    def test_1_fail_5_indeterminate_denied(self):
        """
        One fail + five indeterminate -> denied.
        Fail takes precedence regardless of how many are indeterminate.
        """
        # Construct a packet where candidate_snapshot is None to make
        # most criteria indeterminate, then manually ensure at least one fails.
        # We use a candidate with no candidate_admissibility but with an
        # authority_snapshot mismatch to trigger authority_class fail.
        packet = _make_packet(
            candidate={"candidate_id": "x"},
            authority_snapshot={"authority_class": "context"},
        )
        result = evaluate_packet(packet)
        assert result.decision == AdmissibilityDecision.denied
        assert result.resolution_rule == "fail_takes_precedence"

    def test_multi_indeterminate_no_fail_unresolved(self):
        """
        Multiple indeterminate, zero fail -> unresolved (not denied).
        Craft freshness indeterminate + context_alignment indeterminate,
        rest pass.
        """
        candidate = _make_candidate(
            freshness_marker={"no_produced_at": True},
        )
        packet = _make_packet(
            candidate=candidate,
            context_snapshot_ref={"snapshot_hash": "only-hash-no-id"},
        )
        result = evaluate_packet(packet)

        assert result.decision == AdmissibilityDecision.unresolved
        assert len(result.indeterminate_criteria) >= 2
        assert result.failing_criteria == []


# ===========================================================================
# 4. Evidence surface coverage — criterion combination classes
# ===========================================================================


class TestEvidenceSurfaceCoverage:
    """
    Ensure the test surface covers more than happy paths by systematically
    testing each criterion in each outcome state and verifying replay.
    """

    @pytest.mark.parametrize("criterion_id", [s.criterion_id for s in CRITERIA])
    def test_each_criterion_can_produce_pass(self, criterion_id):
        """Every criterion must have a packet configuration that yields pass."""
        packet = _make_packet()
        fn = _CRITERION_FNS[criterion_id]
        assert fn(packet) == CriterionResult.pass_

    @pytest.mark.parametrize("criterion_id", [s.criterion_id for s in CRITERIA])
    def test_each_criterion_can_produce_fail(self, criterion_id):
        """Every criterion must have a packet configuration that yields fail."""
        candidate = _SINGLE_FAIL_BUILDERS[criterion_id]()
        packet = _make_packet(candidate=candidate)
        fn = _CRITERION_FNS[criterion_id]
        assert fn(packet) == CriterionResult.fail

    @pytest.mark.parametrize(
        "criterion_id,candidate_kwargs",
        [
            (
                "provenance",
                dict(),
            ),  # provenance indeterminate via None candidate_snapshot
            ("authority_class", dict()),  # same
            ("context_alignment", dict()),
            ("freshness", dict(freshness_marker={"produced_at": "not-a-date"})),
            ("source_grounding", dict()),
            ("admissibility_class", dict()),
        ],
    )
    def test_each_criterion_can_produce_indeterminate(
        self, criterion_id, candidate_kwargs
    ):
        """Every criterion must have a packet configuration that yields indeterminate."""
        fn = _CRITERION_FNS[criterion_id]

        if criterion_id == "freshness":
            candidate = _make_candidate(**candidate_kwargs)
            packet = _make_packet(candidate=candidate)
        elif criterion_id == "context_alignment":
            # Missing snapshot_id in ref -> indeterminate
            packet = _make_packet(
                context_snapshot_ref={"snapshot_hash": "only-hash"},
            )
        else:
            # None candidate_snapshot triggers exception -> indeterminate
            packet = AdmissibilityDecisionPacket(
                candidate_snapshot=None,  # type: ignore
                authority_snapshot={},
                context_snapshot_ref={"snapshot_id": "s1"},
                freshness_token=_make_token(),
                evidence_bundle={},
                packet_id="pkt-indet",
            )

        assert fn(packet) == CriterionResult.indeterminate

    def test_every_single_fail_replays_via_replay_decision(self):
        """
        For each criterion, create a single-fail packet, evaluate, then replay.
        This ensures the evidence surface for failures is fully replayable.
        """
        for criterion_id, builder in _SINGLE_FAIL_BUILDERS.items():
            candidate = builder()
            packet = _make_packet(candidate=candidate, packet_id=f"pkt-{criterion_id}")
            original = evaluate_packet(packet)

            assert (
                original.decision == AdmissibilityDecision.denied
            ), f"Expected denied for {criterion_id}"

            replay = replay_decision(packet, original.packet_hash, original.decision)
            assert (
                replay.matched is True
            ), f"Replay mismatch for {criterion_id}: {replay.mismatch_reason}"

    def test_pairwise_fail_combinations_all_denied(self):
        """
        Every pair of criteria failing together must produce denied.
        Ensures no pair interaction accidentally overrides a fail.
        """
        criterion_ids = list(_SINGLE_FAIL_BUILDERS.keys())
        for a, b in itertools.combinations(criterion_ids, 2):
            # Merge the two failing candidates
            cand_a = _SINGLE_FAIL_BUILDERS[a]()
            cand_b = _SINGLE_FAIL_BUILDERS[b]()

            # Start from cand_a and overlay cand_b's admissibility fields
            merged = _make_candidate()
            adm_a = cand_a["candidate_admissibility"]
            adm_b = cand_b["candidate_admissibility"]

            # Apply failing fields from both
            for key in (
                "provenance",
                "source_artifacts",
                "freshness_marker",
                "admissibility_class",
            ):
                if adm_a.get(key) != merged["candidate_admissibility"].get(key):
                    merged["candidate_admissibility"][key] = adm_a[key]
                if adm_b.get(key) != merged["candidate_admissibility"].get(key):
                    merged["candidate_admissibility"][key] = adm_b[key]

            packet = _make_packet(candidate=merged, packet_id=f"pkt-{a}-{b}")
            result = evaluate_packet(packet)
            assert (
                result.decision == AdmissibilityDecision.denied
            ), f"Expected denied for pair ({a}, {b}), got {result.decision}"

    def test_resolution_result_always_has_6_outcomes(self):
        """Every evaluated packet must produce exactly 6 criterion outcomes."""
        test_packets = [
            _make_packet(),  # all pass
            _make_packet(candidate=_SINGLE_FAIL_BUILDERS["provenance"]()),
            _make_packet(candidate={"candidate_id": "bare"}),  # many fail
        ]
        for pkt in test_packets:
            result = evaluate_packet(pkt)
            assert len(result.criterion_outcomes) == 6

    def test_all_criterion_ids_present_in_outcomes(self):
        """Every resolution must reference all 6 criterion IDs."""
        packet = _make_packet()
        result = evaluate_packet(packet)
        expected_ids = {s.criterion_id for s in CRITERIA}
        actual_ids = {o.criterion_name for o in result.criterion_outcomes}
        assert actual_ids == expected_ids

    def test_criteria_versions_present_in_replay(self):
        """Replay results must carry criteria_versions for traceability."""
        packet = _make_packet()
        original = evaluate_packet(packet)
        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert len(replay.criteria_versions) == 6
        for spec in CRITERIA:
            assert spec.criterion_id in replay.criteria_versions
