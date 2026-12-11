"""Tests for ExecutedAgainstPolicyIncident (WQ-UNI-3277).

Covers design §2 R1..R20, §3 triggers T1..T5, §4 monotonic bypass state,
§6 conflict preservation (R4/R5 immutability), §9 verifier discipline.
"""
from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.protocols.runtime.compliance.incidents import (
    AccountabilityOwner,
    BypassState,
    BypassStateDowngradeError,
    DetectionTrigger,
    ExecutedAgainstPolicyIncident,
    IncidentState,
    RemediationLink,
    SelfVerificationError,
)
from src.protocols.runtime.compliance.incidents.executed_against_policy import Severity


def _owner(pid: str = "user-1") -> AccountabilityOwner:
    return AccountabilityOwner(
        principal_kind="human",
        principal_id=pid,
        role="operator",
        resolution_method="direct_actor",
        confidence="high",
    )


def _base_kwargs(**overrides):
    kwargs = dict(
        incident_id="01J000000000000000000000A1",
        incident_type="executed_against_policy",
        detection_trigger=DetectionTrigger.EXECUTED_AGAINST_BLOCK,
        policy_state_snapshot={
            "policy_id": "p1",
            "policy_version": "v1",
            "decision": "block",
            "decided_at": "2026-05-17T00:00:00Z",
            "decided_by": "obexgate",
            "expires_at": None,
        },
        executed_action_snapshot={
            "action_id": "a1",
            "action_kind": "write",
            "actor_id": "user-1",
            "actor_kind": "human",
            "executed_at": "2026-05-17T00:00:05Z",
            "target_resource": "r1",
            "payload_digest": "sha256:abc",
        },
        bypass_detected=BypassState.KNOWN_BYPASS,
        bypass_evidence={
            "evidence_kind": "gate_log",
            "source_record_ids": ["gl-1"],
            "observation_ts": "2026-05-17T00:00:06Z",
        },
        accountability_owner=_owner(),
        severity=Severity.CRITICAL,
        detected_at="2026-05-17T00:00:06Z",
        executed_at="2026-05-17T00:00:05Z",
        detection_latency_ms=1000,
        jurisdiction="EU",
        affected_frameworks=("eu_ai_act_art_26", "gdpr_art_22"),
        status=IncidentState.OPEN,
        regulator_report_shape={"report_id": "r-01", "incident_class": "policy_violation_with_execution"},
        witness_correlation_hash="h-p1-a1",
        redacted_payload={"policy_state_snapshot": {}, "executed_action_snapshot": {}},
        record_version=1,
    )
    kwargs.update(overrides)
    return kwargs


def test_all_required_fields_present_constructs_ok():
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs())
    assert inc.incident_id == "01J000000000000000000000A1"
    assert inc.record_version == 1


def test_missing_required_field_raises():
    kwargs = _base_kwargs()
    del kwargs["incident_id"]
    with pytest.raises(TypeError):
        ExecutedAgainstPolicyIncident(**kwargs)


def test_remediation_link_is_optional_at_creation():
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs())
    assert inc.remediation_link is None


def test_incident_type_must_be_canonical():
    with pytest.raises(ValueError):
        ExecutedAgainstPolicyIncident(**_base_kwargs(incident_type="other"))


def test_policy_state_snapshot_must_be_mapping():
    with pytest.raises(TypeError):
        ExecutedAgainstPolicyIncident(**_base_kwargs(policy_state_snapshot=[1, 2]))


def test_r4_immutable_post_creation_dataclass_level():
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs())
    with pytest.raises(FrozenInstanceError):
        inc.policy_state_snapshot = {"x": 1}  # type: ignore[misc]


def test_r5_immutable_post_creation_dataclass_level():
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs())
    with pytest.raises(FrozenInstanceError):
        inc.executed_action_snapshot = {"x": 1}  # type: ignore[misc]


def test_r4_snapshot_content_is_frozen_mapping():
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs())
    with pytest.raises(TypeError):
        inc.policy_state_snapshot["policy_id"] = "x"  # type: ignore[index]


def test_r5_snapshot_content_is_frozen_mapping():
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs())
    with pytest.raises(TypeError):
        inc.executed_action_snapshot["action_id"] = "x"  # type: ignore[index]


def test_caller_mutating_source_dict_does_not_affect_snapshot():
    src = dict(_base_kwargs()["policy_state_snapshot"])
    kwargs = _base_kwargs(policy_state_snapshot=src)
    inc = ExecutedAgainstPolicyIncident(**kwargs)
    src["policy_id"] = "MUTATED"
    assert inc.policy_state_snapshot["policy_id"] == "p1"


def test_verifier_equals_owner_raises_self_verification_error():
    link = RemediationLink(
        remediation_kind="corrective_action",
        remediation_record_id="WQ-UNI-9999",
        remediation_store="supabase_tickets",
        opened_at="2026-05-17T01:00:00Z",
        verifier_principal="user-1",  # same as owner
        verification_evidence_uri="s3://x",
    )
    with pytest.raises(SelfVerificationError):
        ExecutedAgainstPolicyIncident(**_base_kwargs(remediation_link=link))


def test_verifier_distinct_from_owner_is_allowed():
    link = RemediationLink(
        remediation_kind="corrective_action",
        remediation_record_id="WQ-UNI-9999",
        remediation_store="supabase_tickets",
        opened_at="2026-05-17T01:00:00Z",
        verifier_principal="user-2",
        verification_evidence_uri="s3://x",
    )
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs(remediation_link=link))
    assert inc.remediation_link is not None
    assert inc.remediation_link.verifier_principal == "user-2"


def test_bypass_downgrade_known_to_post_hoc_raises():
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs(bypass_detected=BypassState.KNOWN_BYPASS))
    with pytest.raises(BypassStateDowngradeError):
        inc.with_bypass_state(BypassState.DISCOVERED_POST_HOC)


def test_bypass_downgrade_post_hoc_to_indeterminate_raises():
    inc = ExecutedAgainstPolicyIncident(
        **_base_kwargs(bypass_detected=BypassState.DISCOVERED_POST_HOC)
    )
    with pytest.raises(BypassStateDowngradeError):
        inc.with_bypass_state(BypassState.INDETERMINATE)


def test_bypass_downgrade_known_to_indeterminate_raises():
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs(bypass_detected=BypassState.KNOWN_BYPASS))
    with pytest.raises(BypassStateDowngradeError):
        inc.with_bypass_state(BypassState.INDETERMINATE)


def test_bypass_upgrade_indeterminate_to_post_hoc_permitted():
    inc = ExecutedAgainstPolicyIncident(
        **_base_kwargs(bypass_detected=BypassState.INDETERMINATE)
    )
    promoted = inc.with_bypass_state(BypassState.DISCOVERED_POST_HOC)
    assert promoted.bypass_detected == BypassState.DISCOVERED_POST_HOC


def test_bypass_upgrade_indeterminate_to_known_permitted():
    inc = ExecutedAgainstPolicyIncident(
        **_base_kwargs(bypass_detected=BypassState.INDETERMINATE)
    )
    promoted = inc.with_bypass_state(BypassState.KNOWN_BYPASS)
    assert promoted.bypass_detected == BypassState.KNOWN_BYPASS


def test_bypass_upgrade_post_hoc_to_known_permitted():
    inc = ExecutedAgainstPolicyIncident(
        **_base_kwargs(bypass_detected=BypassState.DISCOVERED_POST_HOC)
    )
    promoted = inc.with_bypass_state(BypassState.KNOWN_BYPASS)
    assert promoted.bypass_detected == BypassState.KNOWN_BYPASS


def test_bypass_same_rank_is_noop_allowed():
    inc = ExecutedAgainstPolicyIncident(
        **_base_kwargs(bypass_detected=BypassState.DISCOVERED_POST_HOC)
    )
    same = inc.with_bypass_state(BypassState.DISCOVERED_POST_HOC)
    assert same.bypass_detected == BypassState.DISCOVERED_POST_HOC


@pytest.mark.parametrize(
    "trigger",
    [
        DetectionTrigger.EXECUTED_AGAINST_BLOCK,
        DetectionTrigger.EXECUTED_AGAINST_HOLD,
        DetectionTrigger.EXECUTED_AGAINST_STALE_POLICY,
        DetectionTrigger.EXECUTED_AGAINST_MISSING_CONSENT,
        DetectionTrigger.EXECUTED_AGAINST_MISSING_AUTHORITY,
    ],
)
def test_all_five_detection_triggers_constructible(trigger):
    inc = ExecutedAgainstPolicyIncident(**_base_kwargs(detection_trigger=trigger))
    assert inc.detection_trigger is trigger


def test_affected_frameworks_coerced_to_tuple():
    inc = ExecutedAgainstPolicyIncident(
        **_base_kwargs(affected_frameworks=["a", "b"])
    )
    assert inc.affected_frameworks == ("a", "b")
