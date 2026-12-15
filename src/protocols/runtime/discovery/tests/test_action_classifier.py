"""WQ-HARNESS-06 — Action-boundary classifier tests.

Deterministic-only v1: directly-observed signals -> deterministic
assessments; weak/partial signals -> unconfirmed; no signal -> no
assessment (absence is not evidence of absence). No AI anywhere.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.discovery.action_classifier import classify_agents
from src.protocols.runtime.discovery.action_profile import ActionProfile
from src.protocols.runtime.discovery.action_taxonomy import ACTION_CLASS_SIGNALS, ActionClass
from src.protocols.runtime.discovery.harness import run_harness
from src.protocols.runtime.discovery.agent_contracts import HarnessAgentKind
from src.protocols.runtime.discovery.schema import DiscoveredAgent, ScanResult, ScanSummary


MOVE_DATA_SIGNALS = ACTION_CLASS_SIGNALS[ActionClass.move_data].inference_signals
IAM_SIGNAL = MOVE_DATA_SIGNALS[0]      # "iam scope grants storage/database read-write"
EGRESS_SIGNAL = MOVE_DATA_SIGNALS[1]   # "config declares egress destination or data-sync binding"


def _agent(agent_id="agent-1", metadata=None):
    return DiscoveredAgent(
        agent_id=agent_id, agent_name="bot", agent_type="llm",
        discovered_at="2026-06-10T00:00:00+00:00",
        source_provider="cloud_api", metadata=metadata or {},
    )


def _scan(agents):
    return ScanResult(
        scan_id="s-1", environment_id="env-1",
        scanned_at="2026-06-10T00:00:00+00:00",
        providers_used=("cloud_api",),
        discovered_agents=tuple(agents),
        risk_classifications=(),
        summary=ScanSummary(len(agents), 0, 0, 0, len(agents)),
    )


class TestDeterministicPath:
    def test_direct_signal_yields_deterministic_assessment(self):
        profiles = classify_agents(
            _scan([_agent()]),
            evidence={"agent-1": {"signals": {IAM_SIGNAL: "s3:PutObject on patient-bucket"}}},
        )
        assert len(profiles) == 1
        profile = profiles[0]
        assert isinstance(profile, ActionProfile)
        assert profile.agent_id == "agent-1"
        a = next(x for x in profile.actions
                 if x.action_class == ActionClass.move_data)
        assert a.present is True
        assert a.verification_status == "deterministic"
        assert any(IAM_SIGNAL in ref and "patient-bucket" in ref
                   for ref in a.evidence_refs)

    def test_confidence_is_fired_over_total(self):
        profiles = classify_agents(
            _scan([_agent()]),
            evidence={"agent-1": {"signals": {IAM_SIGNAL: "v"}}},
        )
        a = next(x for x in profiles[0].actions
                 if x.action_class == ActionClass.move_data)
        assert a.confidence == pytest.approx(1 / len(MOVE_DATA_SIGNALS))
        # status stays deterministic despite partial confidence
        assert a.verification_status == "deterministic"

    def test_metadata_observed_signals_also_count_as_direct(self):
        agent = _agent(metadata={"observed_signals": {EGRESS_SIGNAL: "sync->warehouse"}})
        profiles = classify_agents(_scan([agent]), evidence={})
        a = next(x for x in profiles[0].actions
                 if x.action_class == ActionClass.move_data)
        assert a.verification_status == "deterministic"


class TestWeakAndAbsentSignals:
    def test_weak_only_signal_is_unconfirmed(self):
        profiles = classify_agents(
            _scan([_agent()]),
            evidence={"agent-1": {"weak_signals": {IAM_SIGNAL: "scope name suggests storage"}}},
        )
        a = next(x for x in profiles[0].actions
                 if x.action_class == ActionClass.move_data)
        assert a.verification_status == "unconfirmed"
        assert a.confidence < 1 / len(MOVE_DATA_SIGNALS)

    def test_no_signal_means_no_assessment_not_present_false(self):
        profiles = classify_agents(_scan([_agent()]), evidence={})
        assert profiles[0].actions == ()  # absence, not a False guess

    def test_unknown_signal_string_fails_loud(self):
        with pytest.raises(ValueError, match="unknown signal"):
            classify_agents(
                _scan([_agent()]),
                evidence={"agent-1": {"signals": {"made-up signal": "v"}}},
            )


class TestShape:
    def test_one_profile_per_agent_sorted(self):
        profiles = classify_agents(
            _scan([_agent("b-2"), _agent("a-1")]), evidence={},
        )
        assert [p.agent_id for p in profiles] == ["a-1", "b-2"]

    def test_profiler_version_and_timestamp(self):
        p = classify_agents(_scan([_agent()]), evidence={})[0]
        assert p.profiler_version == "action_classifier.v1"
        assert "T" in p.profiled_at

    def test_harness_profiler_slot_compatible(self):
        result = run_harness(
            scan=lambda: _scan([_agent()]),
            profiler=lambda sr: classify_agents(
                sr, evidence={"agent-1": {"signals": {IAM_SIGNAL: "v"}}}),
            agent_runners={k: (lambda confirmed: ()) if k == HarnessAgentKind.control_design
                           else (lambda ctx: ()) for k in HarnessAgentKind},
            resolvers={},
        )
        assert result.action_profiles[0].agent_id == "agent-1"
        assert result.report.to_dict()["action_profiles"][0]["agent_id"] == "agent-1"
