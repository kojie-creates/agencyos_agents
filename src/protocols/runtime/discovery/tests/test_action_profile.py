"""WQ-HARNESS-02 — ActionProfile schema tests.

Per-agent action surface: which ActionClasses an agent exhibits, with what
confidence, on what evidence, and at what verification status. The bridge
to the D0.3 verification gate: non-deterministic assessments default
unconfirmed and may never be reported as confirmed capability.
"""
from __future__ import annotations

import dataclasses

import pytest

from src.protocols.runtime.discovery.action_profile import (
    VALID_VERIFICATION_STATUSES,
    ActionAssessment,
    ActionProfile,
)
from src.protocols.runtime.discovery.action_taxonomy import ActionClass
from src.protocols.runtime.discovery.schema import (
    DiscoveredAgent,
    ScanResult,
    ScanSummary,
)


def _assessment(**overrides) -> ActionAssessment:
    base = dict(
        action_class=ActionClass.move_data,
        present=True,
        confidence=0.9,
        evidence_refs=("iam scope grants storage/database read-write",),
        verification_status="deterministic",
    )
    base.update(overrides)
    return ActionAssessment(**base)


def _profile(**overrides) -> ActionProfile:
    base = dict(
        agent_id="agent-1",
        actions=(_assessment(),),
        profiled_at="2026-06-10T00:00:00+00:00",
        profiler_version="action_profile.v1",
    )
    base.update(overrides)
    return ActionProfile(**base)


class TestActionAssessment:
    def test_round_trip(self):
        d = _assessment().to_dict()
        assert d["action_class"] == "move_data"
        assert d["present"] is True
        assert d["confidence"] == 0.9
        assert d["verification_status"] == "deterministic"

    @pytest.mark.parametrize("bad", [-0.1, 1.1])
    def test_confidence_out_of_range_rejected(self, bad):
        with pytest.raises(ValueError, match="confidence"):
            _assessment(confidence=bad)

    def test_invalid_verification_status_rejected(self):
        with pytest.raises(ValueError, match="verification_status"):
            _assessment(verification_status="probably_fine")

    def test_default_status_is_unconfirmed_safe_by_default(self):
        a = ActionAssessment(
            action_class=ActionClass.generate,
            present=True,
            confidence=0.5,
            evidence_refs=("endpoint returns completions with no tool bindings",),
        )
        assert a.verification_status == "unconfirmed"

    def test_statuses_closed_set(self):
        assert VALID_VERIFICATION_STATUSES == frozenset(
            {"deterministic", "verified", "unconfirmed"}
        )

    def test_frozen(self):
        with pytest.raises(dataclasses.FrozenInstanceError):
            _assessment().confidence = 0.1


class TestActionProfile:
    def test_round_trip(self):
        d = _profile().to_dict()
        assert d["agent_id"] == "agent-1"
        assert d["actions"][0]["action_class"] == "move_data"
        assert d["profiler_version"] == "action_profile.v1"

    def test_empty_agent_id_rejected(self):
        with pytest.raises(ValueError, match="agent_id"):
            _profile(agent_id="")

    def test_multi_class_agent_supported(self):
        p = _profile(actions=(
            _assessment(action_class=ActionClass.move_data),
            _assessment(action_class=ActionClass.trigger_workflow,
                        verification_status="unconfirmed"),
        ))
        assert len(p.actions) == 2


class TestScanResultCarry:
    def _scan_result(self, **overrides):
        base = dict(
            scan_id="s-1",
            environment_id="env-1",
            scanned_at="2026-06-10T00:00:00+00:00",
            providers_used=("cloud_api",),
            discovered_agents=(DiscoveredAgent(
                agent_id="agent-1", agent_name="a", agent_type="llm",
                discovered_at="2026-06-10T00:00:00+00:00",
                source_provider="cloud_api"),),
            risk_classifications=(),
            summary=ScanSummary(1, 0, 0, 0, 1),
        )
        base.update(overrides)
        return ScanResult(**base)

    def test_backward_compat_default_empty(self):
        sr = self._scan_result()
        assert sr.action_profiles == ()
        assert "action_profiles" not in sr.to_dict()  # absent when empty

    def test_profiles_carried_and_serialized(self):
        sr = self._scan_result(action_profiles=(_profile(),))
        d = sr.to_dict()
        assert d["action_profiles"][0]["agent_id"] == "agent-1"
