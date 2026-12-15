"""
WQ-UNI-3363 tests: Counterfactual Decision Replay Harness.
"""

import pytest
from datetime import datetime, timezone
from src.protocols.runtime.decision_artifact.counterfactual_replay import (
    MutationDimension,
    CounterfactualMutation,
    CounterfactualScenario,
    CounterfactualResult,
    CounterfactualReplayHarness,
    evidence_unknown_scenario,
    evidence_disputed_scenario,
    authority_removed_scenario,
    risk_upgraded_scenario,
    consent_withdrawn_scenario,
)


class TestCounterfactualHarness:
    def test_register_scenario(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        scenario = CounterfactualScenario(
            scenario_id="scenario-001",
            decision_id="dec-001",
            label="What if evidence was unknown?",
            mutations=(
                CounterfactualMutation(
                    dimension=MutationDimension.EVIDENCE.value,
                    field="evidence_origin",
                    new_value="unknown",
                    label="Set evidence_origin to unknown",
                ),
            ),
            created_at=now.isoformat(),
        )
        harness.register_scenario(scenario)

        retrieved = harness.get_scenario("scenario-001")
        assert retrieved is not None
        assert retrieved.label == "What if evidence was unknown?"

    def test_record_result_outcome_changed(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        scenario = evidence_unknown_scenario("dec-001")
        harness.register_scenario(scenario)

        result = harness.record_result(
            scenario_id=scenario.scenario_id,
            decision_id="dec-001",
            original_outcome="block",
            counterfactual_outcome="allow",
            now_fn=lambda: now,
        )

        assert result.outcome_changed
        assert result.original_outcome == "block"
        assert result.counterfactual_outcome == "allow"

    def test_record_result_outcome_unchanged(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        scenario = evidence_unknown_scenario("dec-001")
        harness.register_scenario(scenario)

        result = harness.record_result(
            scenario_id=scenario.scenario_id,
            decision_id="dec-001",
            original_outcome="block",
            counterfactual_outcome="block",
            now_fn=lambda: now,
        )

        assert not result.outcome_changed

    def test_record_result_with_error(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        scenario = evidence_unknown_scenario("dec-001")
        harness.register_scenario(scenario)

        result = harness.record_result(
            scenario_id=scenario.scenario_id,
            decision_id="dec-001",
            original_outcome="block",
            counterfactual_outcome="error",
            error="Trace record not found",
            now_fn=lambda: now,
        )

        assert result.error == "Trace record not found"
        assert not result.outcome_changed  # Error means no meaningful comparison

    def test_record_result_with_variance(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        scenario = evidence_unknown_scenario("dec-001")
        harness.register_scenario(scenario)

        result = harness.record_result(
            scenario_id=scenario.scenario_id,
            decision_id="dec-001",
            original_outcome="block",
            counterfactual_outcome="block",
            determinism_mode="BOUNDED",
            variance_detected=True,
            now_fn=lambda: now,
        )

        assert result.variance_detected
        assert result.determinism_mode == "BOUNDED"

    def test_get_results_for_decision(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        s1 = evidence_unknown_scenario("dec-001")
        s2 = evidence_disputed_scenario("dec-001")
        harness.register_scenario(s1)
        harness.register_scenario(s2)

        harness.record_result(
            scenario_id=s1.scenario_id, decision_id="dec-001",
            original_outcome="block", counterfactual_outcome="allow",
            now_fn=lambda: now,
        )
        harness.record_result(
            scenario_id=s2.scenario_id, decision_id="dec-001",
            original_outcome="block", counterfactual_outcome="block",
            now_fn=lambda: now,
        )

        results = harness.get_results_for_decision("dec-001")
        assert len(results) == 2

    def test_preset_scenarios(self):
        """Verify preset scenario factory functions produce valid scenarios."""
        # These don't need a harness — they're factory functions
        s1 = evidence_unknown_scenario("dec-001")
        assert s1.decision_id == "dec-001"
        assert "unknown" in s1.label.lower()
        assert len(s1.mutations) == 1
        assert s1.mutations[0].dimension == MutationDimension.EVIDENCE.value
        assert s1.mutations[0].new_value == "unknown"

        s2 = evidence_disputed_scenario("dec-002")
        assert s2.mutations[0].new_value == "disputed"

        s3 = authority_removed_scenario("dec-003")
        assert s3.mutations[0].dimension == MutationDimension.AUTHORITY.value
        assert s3.mutations[0].new_value is None

        s4 = risk_upgraded_scenario("dec-004")
        assert s4.mutations[0].dimension == MutationDimension.RISK.value
        assert s4.mutations[0].new_value == "high_risk"

        s5 = consent_withdrawn_scenario("dec-005")
        assert s5.mutations[0].dimension == MutationDimension.CONSENT.value
        assert s5.mutations[0].new_value == "withdrawn"

    def test_get_results_for_scenario(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        scenario = evidence_unknown_scenario("dec-001")
        harness.register_scenario(scenario)

        r1 = harness.record_result(
            scenario_id=scenario.scenario_id, decision_id="dec-001",
            original_outcome="block", counterfactual_outcome="allow",
            now_fn=lambda: now,
        )
        r2 = harness.record_result(
            scenario_id=scenario.scenario_id, decision_id="dec-001",
            original_outcome="block", counterfactual_outcome="block",
            now_fn=lambda: now,
        )

        results = harness.get_results_for_scenario(scenario.scenario_id)
        assert len(results) == 2

    def test_scenarios_for_decision(self):
        harness = CounterfactualReplayHarness()

        s1 = evidence_unknown_scenario("dec-001")
        s2 = evidence_disputed_scenario("dec-001")
        s3 = evidence_unknown_scenario("dec-002")
        harness.register_scenario(s1)
        harness.register_scenario(s2)
        harness.register_scenario(s3)

        scenarios = harness.get_scenarios_for_decision("dec-001")
        assert len(scenarios) == 2

        scenarios = harness.get_scenarios_for_decision("dec-002")
        assert len(scenarios) == 1

    def test_list_all_scenarios_and_results(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        assert len(harness.list_all_scenarios()) == 0
        assert len(harness.list_all_results()) == 0

        s1 = evidence_unknown_scenario("dec-001")
        harness.register_scenario(s1)
        assert len(harness.list_all_scenarios()) == 1

        harness.record_result(
            scenario_id=s1.scenario_id, decision_id="dec-001",
            original_outcome="block", counterfactual_outcome="allow",
            now_fn=lambda: now,
        )
        assert len(harness.list_all_results()) == 1

    def test_get_result_not_found(self):
        harness = CounterfactualReplayHarness()
        result = harness.get_result("nonexistent")
        assert result is None

    def test_get_scenario_not_found(self):
        harness = CounterfactualReplayHarness()
        scenario = harness.get_scenario("nonexistent")
        assert scenario is None

    def test_mutation_to_dict(self):
        m = CounterfactualMutation(
            dimension=MutationDimension.EVIDENCE.value,
            field="evidence_origin",
            old_value="attested",
            new_value="unknown",
            label="downgrade",
        )
        d = m.to_dict()
        assert d == {
            "dimension": "evidence",
            "field": "evidence_origin",
            "old_value": "attested",
            "new_value": "unknown",
            "label": "downgrade",
        }

    def test_scenario_to_dict(self):
        s = evidence_unknown_scenario("dec-9")
        d = s.to_dict()
        assert d["decision_id"] == "dec-9"
        assert isinstance(d["mutations"], list)
        assert d["mutations"][0]["new_value"] == "unknown"

    def test_result_to_dict(self):
        harness = CounterfactualReplayHarness()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)
        s = evidence_unknown_scenario("dec-9")
        harness.register_scenario(s)
        r = harness.record_result(
            scenario_id=s.scenario_id, decision_id="dec-9",
            original_outcome="block", counterfactual_outcome="allow",
            now_fn=lambda: now,
        )
        d = r.to_dict()
        assert d["outcome_changed"] is True
        assert d["original_outcome"] == "block"
        assert d["counterfactual_outcome"] == "allow"
