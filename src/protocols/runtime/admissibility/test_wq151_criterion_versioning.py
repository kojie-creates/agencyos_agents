"""
WQ-151 — Test suite: Criterion Versioning & Drift Control

Validates:
  - CriterionSpec carries criterion_id, version, fn
  - CRITERIA registry entries are all CriterionSpec instances
  - CriterionOutcome carries criterion_id and criterion_version
  - ResolutionResult carries criteria_versions dict
  - ReplayResult carries criteria_versions dict
  - criterion_diff() detects divergence and non-divergence
  - criterion_diff() is pure: same inputs -> same output
  - Version strings are explicit, not empty
  - Existing WQ-150 behavior is unbroken (backward compat)
"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta

import pytest

from .decision_packet import (
    AdmissibilityDecisionPacket,
    AdmissibilityDecision,
    CriterionResult,
    CriterionSpec,
    CriterionDiff,
    FreshnessToken,
    CRITERIA,
    compute_packet_hash,
    evaluate_packet,
    replay_decision,
    criterion_diff,
    criterion_provenance,
    criterion_freshness,
)


# ---------------------------------------------------------------------------
# Helpers (shared with test_decision_packet.py pattern)
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _past_iso(seconds: int) -> str:
    dt = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _make_token(ttl: int = 300) -> FreshnessToken:
    return FreshnessToken(
        evaluated_at=_now_iso(),
        time_source="system_utc",
        ttl_seconds=ttl,
    )


def _make_candidate() -> dict:
    return {
        "candidate_id": "cand-wq151",
        "candidate_admissibility": {
            "provenance": {
                "source_id": "src-wq151",
                "authority_class": "constructable-authoritative",
                "produced_at": _past_iso(60),
                "context_state_at": "snap-wq151",
                "provenance_chain": [{"node_id": "n1", "source_type": "external"}],
            },
            "authority_context": {"scope": "wq151"},
            "source_artifacts": [{"artifact_id": "art-wq151"}],
            "freshness_marker": {"produced_at": _past_iso(60)},
            "admissibility_class": "constructable-authoritative",
        },
    }


def _make_packet(packet_id: str = "pkt-wq151") -> AdmissibilityDecisionPacket:
    return AdmissibilityDecisionPacket(
        candidate_snapshot=_make_candidate(),
        authority_snapshot={"authority_class": "constructable-authoritative"},
        context_snapshot_ref={"snapshot_id": "snap-wq151", "snapshot_hash": "h1"},
        freshness_token=_make_token(),
        evidence_bundle={},
        packet_id=packet_id,
    )


# ---------------------------------------------------------------------------
# 1. CriterionSpec structure
# ---------------------------------------------------------------------------


class TestCriterionSpec:

    def test_all_criteria_are_criterion_spec(self):
        for spec in CRITERIA:
            assert isinstance(spec, CriterionSpec), f"{spec} is not a CriterionSpec"

    def test_all_specs_have_nonempty_criterion_id(self):
        for spec in CRITERIA:
            assert spec.criterion_id, f"criterion_id is empty for {spec}"

    def test_all_specs_have_nonempty_version(self):
        for spec in CRITERIA:
            assert spec.version, f"version is empty for {spec}"

    def test_all_specs_have_callable_fn(self):
        for spec in CRITERIA:
            assert callable(spec.fn), f"fn is not callable for {spec.criterion_id}"

    def test_criterion_ids_are_unique(self):
        ids = [spec.criterion_id for spec in CRITERIA]
        assert len(ids) == len(set(ids)), "Duplicate criterion_ids in CRITERIA"

    def test_exactly_six_specs(self):
        assert len(CRITERIA) == 6

    def test_known_criterion_ids_present(self):
        ids = {spec.criterion_id for spec in CRITERIA}
        expected = {
            "provenance",
            "authority_class",
            "context_alignment",
            "freshness",
            "source_grounding",
            "admissibility_class",
        }
        assert ids == expected

    def test_versions_are_strings(self):
        for spec in CRITERIA:
            assert isinstance(
                spec.version, str
            ), f"version is not a str for {spec.criterion_id}"

    def test_initial_versions_are_1_0(self):
        for spec in CRITERIA:
            assert (
                spec.version == "1.0"
            ), f"Expected version '1.0' for {spec.criterion_id}, got '{spec.version}'"


# ---------------------------------------------------------------------------
# 2. CriterionOutcome carries versioning fields
# ---------------------------------------------------------------------------


class TestCriterionOutcomeVersioning:

    def test_outcomes_carry_criterion_id(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        for outcome in result.criterion_outcomes:
            assert outcome.criterion_id, f"criterion_id empty in outcome {outcome}"

    def test_outcomes_carry_criterion_version(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        for outcome in result.criterion_outcomes:
            assert (
                outcome.criterion_version
            ), f"criterion_version empty in outcome {outcome}"

    def test_outcome_criterion_id_matches_registry(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        registry_ids = [spec.criterion_id for spec in CRITERIA]
        outcome_ids = [o.criterion_id for o in result.criterion_outcomes]
        assert outcome_ids == registry_ids

    def test_outcome_version_matches_registry(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        for outcome, spec in zip(result.criterion_outcomes, CRITERIA):
            assert outcome.criterion_version == spec.version

    def test_criterion_name_equals_criterion_id(self):
        # criterion_name is set to criterion_id in evaluate_packet
        packet = _make_packet()
        result = evaluate_packet(packet)
        for outcome in result.criterion_outcomes:
            assert outcome.criterion_name == outcome.criterion_id


# ---------------------------------------------------------------------------
# 3. ResolutionResult carries criteria_versions
# ---------------------------------------------------------------------------


class TestResolutionResultVersioning:

    def test_criteria_versions_present(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        assert result.criteria_versions, "criteria_versions is empty"

    def test_criteria_versions_has_all_six_entries(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        assert len(result.criteria_versions) == 6

    def test_criteria_versions_keys_match_registry(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        expected_keys = {spec.criterion_id for spec in CRITERIA}
        assert set(result.criteria_versions.keys()) == expected_keys

    def test_criteria_versions_values_match_registry(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        for spec in CRITERIA:
            assert result.criteria_versions[spec.criterion_id] == spec.version

    def test_criteria_versions_are_nonempty_strings(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        for k, v in result.criteria_versions.items():
            assert isinstance(v, str) and v, f"version empty for {k}"


# ---------------------------------------------------------------------------
# 4. ReplayResult carries criteria_versions
# ---------------------------------------------------------------------------


class TestReplayResultVersioning:

    def test_replay_result_carries_criteria_versions_on_match(self):
        packet = _make_packet()
        original = evaluate_packet(packet)
        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert (
            replay.criteria_versions
        ), "criteria_versions empty in matched ReplayResult"
        assert len(replay.criteria_versions) == 6

    def test_replay_criteria_versions_match_resolution(self):
        packet = _make_packet()
        original = evaluate_packet(packet)
        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert replay.criteria_versions == replay.resolution.criteria_versions

    def test_replay_result_carries_criteria_versions_on_hash_mismatch(self):
        packet = _make_packet()
        original = evaluate_packet(packet)
        replay = replay_decision(packet, "bad-hash", original.decision)
        assert replay.criteria_versions is not None
        assert len(replay.criteria_versions) == 6

    def test_replay_result_carries_criteria_versions_on_decision_divergence(self):
        packet = _make_packet()
        original = evaluate_packet(packet)
        # Force divergence by supplying wrong original decision
        replay = replay_decision(
            packet, original.packet_hash, AdmissibilityDecision.denied
        )
        if replay.replay_decision == AdmissibilityDecision.admitted:
            assert replay.criteria_versions is not None


# ---------------------------------------------------------------------------
# 5. CriterionDiff — no divergence
# ---------------------------------------------------------------------------


class TestCriterionDiffNoDivergence:

    def test_same_fn_produces_no_divergence(self):
        packet = _make_packet()
        diff = criterion_diff(
            packet,
            criterion_id="provenance",
            fn_old=criterion_provenance,
            version_old="1.0",
            fn_new=criterion_provenance,
            version_new="1.0",
        )
        assert diff.diverged is False
        assert diff.result_old == diff.result_new

    def test_diff_carries_criterion_id(self):
        packet = _make_packet()
        diff = criterion_diff(
            packet,
            criterion_id="provenance",
            fn_old=criterion_provenance,
            version_old="1.0",
            fn_new=criterion_provenance,
            version_new="1.1",
        )
        assert diff.criterion_id == "provenance"

    def test_diff_carries_version_labels(self):
        packet = _make_packet()
        diff = criterion_diff(
            packet,
            criterion_id="freshness",
            fn_old=criterion_freshness,
            version_old="1.0",
            fn_new=criterion_freshness,
            version_new="2.0",
        )
        assert diff.version_old == "1.0"
        assert diff.version_new == "2.0"

    def test_diff_result_old_matches_direct_evaluation(self):
        packet = _make_packet()
        expected = criterion_provenance(packet)
        diff = criterion_diff(
            packet,
            criterion_id="provenance",
            fn_old=criterion_provenance,
            version_old="1.0",
            fn_new=criterion_provenance,
            version_new="1.1",
        )
        assert diff.result_old == expected


# ---------------------------------------------------------------------------
# 6. CriterionDiff — divergence detection
# ---------------------------------------------------------------------------


class TestCriterionDiffDivergence:

    def test_divergence_detected_when_fn_differs(self):
        """fn_new always returns fail; fn_old returns pass on valid packet -> diverged."""

        def fn_always_fail(packet):
            return CriterionResult.fail

        packet = _make_packet()
        diff = criterion_diff(
            packet,
            criterion_id="provenance",
            fn_old=criterion_provenance,
            version_old="1.0",
            fn_new=fn_always_fail,
            version_new="1.1",
        )
        assert diff.diverged is True
        assert diff.result_old == CriterionResult.pass_
        assert diff.result_new == CriterionResult.fail

    def test_divergence_detected_pass_to_indeterminate(self):
        def fn_indeterminate(packet):
            return CriterionResult.indeterminate

        packet = _make_packet()
        diff = criterion_diff(
            packet,
            criterion_id="provenance",
            fn_old=criterion_provenance,
            version_old="1.0",
            fn_new=fn_indeterminate,
            version_new="1.1",
        )
        assert diff.diverged is True
        assert diff.result_old == CriterionResult.pass_
        assert diff.result_new == CriterionResult.indeterminate

    def test_divergence_detected_fail_to_pass(self):
        def fn_always_pass(packet):
            return CriterionResult.pass_

        # Bad packet -> provenance fails
        bad_candidate = _make_candidate()
        bad_candidate["candidate_admissibility"]["provenance"]["source_id"] = ""
        bad_packet = AdmissibilityDecisionPacket(
            candidate_snapshot=bad_candidate,
            authority_snapshot={"authority_class": "constructable-authoritative"},
            context_snapshot_ref={"snapshot_id": "snap-wq151"},
            freshness_token=_make_token(),
            evidence_bundle={},
            packet_id="pkt-diverge",
        )
        diff = criterion_diff(
            bad_packet,
            criterion_id="provenance",
            fn_old=criterion_provenance,
            version_old="1.0",
            fn_new=fn_always_pass,
            version_new="1.1",
        )
        assert diff.diverged is True
        assert diff.result_old == CriterionResult.fail
        assert diff.result_new == CriterionResult.pass_


# ---------------------------------------------------------------------------
# 7. criterion_diff() is pure
# ---------------------------------------------------------------------------


class TestCriterionDiffPurity:

    def test_same_inputs_same_output(self):
        packet = _make_packet()
        d1 = criterion_diff(
            packet,
            "provenance",
            criterion_provenance,
            "1.0",
            criterion_provenance,
            "1.0",
        )
        d2 = criterion_diff(
            packet,
            "provenance",
            criterion_provenance,
            "1.0",
            criterion_provenance,
            "1.0",
        )
        assert d1.diverged == d2.diverged
        assert d1.result_old == d2.result_old
        assert d1.result_new == d2.result_new

    def test_does_not_mutate_packet(self):
        packet = _make_packet()
        original_id = packet.packet_id
        criterion_diff(
            packet,
            "provenance",
            criterion_provenance,
            "1.0",
            criterion_provenance,
            "1.1",
        )
        assert packet.packet_id == original_id


# ---------------------------------------------------------------------------
# 8. Backward compatibility — WQ-150 tests still pass
# ---------------------------------------------------------------------------


class TestBackwardCompatibility:

    def test_evaluate_packet_still_returns_admitted_on_valid_packet(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        assert result.decision == AdmissibilityDecision.admitted

    def test_replay_still_matches_on_valid_packet(self):
        packet = _make_packet()
        original = evaluate_packet(packet)
        replay = replay_decision(packet, original.packet_hash, original.decision)
        assert replay.matched is True

    def test_packet_hash_stable(self):
        packet = _make_packet()
        h1 = compute_packet_hash(packet)
        h2 = compute_packet_hash(packet)
        assert h1 == h2

    def test_criterion_outcomes_count_still_six(self):
        packet = _make_packet()
        result = evaluate_packet(packet)
        assert len(result.criterion_outcomes) == 6
