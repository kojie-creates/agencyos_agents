"""Tests for WQ-UNI-3308 Builder Compliance Preflight.

Covers REQ-3308-001..010: 5-check coverage, packet schema invariants,
trigger table, mode-tolerance per WQ-UNI-3304, short-circuit policy,
agent-mode-mismatch protection.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.agencyos_local import preflight as pf
from src.protocols.runtime.agencyos_local.endpoint_agent.health import (
    HealthPayload,
    HealthStatus,
    agent_health,
)
from src.protocols.runtime.agencyos_local.onboarding import selection as selection_mod
from src.protocols.runtime.agencyos_local.onboarding.modes import Mode
from src.protocols.runtime.agencyos_local.preflight.packet import (
    COMPONENT_ORDER,
    ComponentStatus,
    PacketInvariantError,
    PreflightPacket,
    build_packet,
)
from src.protocols.runtime.agencyos_local.preflight.remediation import (
    REMEDIATION_HINTS,
    FailureReason,
    remediation_for,
)
from src.protocols.runtime.agencyos_local.preflight.runner import Trigger, run_preflight


@pytest.fixture(autouse=True)
def _reset():
    selection_mod.reset_selection()
    yield
    selection_mod.reset_selection()


# ---------------------------------------------------------------------------
# Probe factories
# ---------------------------------------------------------------------------


def _healthy_agent(mode: Mode = Mode.M2):
    return lambda: agent_health(
        proxy_reachable=True,
        cache_state="fresh",
        privacy_boundary_intact=True,
        mode=mode,
    )


def _degraded_agent(mode: Mode = Mode.M1):
    return lambda: agent_health(
        proxy_reachable=True,
        cache_state="stale",
        privacy_boundary_intact=True,
        mode=mode,
    )


def _down_agent(mode: Mode = Mode.M2):
    return lambda: agent_health(
        proxy_reachable=True,
        cache_state="invalid",
        privacy_boundary_intact=True,
        mode=mode,
    )


def _raising_agent():
    def _raise():
        raise RuntimeError("agent socket closed")

    return _raise


def _ok_proxy():
    return lambda: True


def _bad_proxy():
    return lambda: False


def _raising_proxy():
    def _r():
        raise RuntimeError("net err")

    return _r


def _valid_pack():
    return lambda: ("valid", ["pack-a"])


def _stale_pack():
    return lambda: ("stale", ["pack-a"])


def _revoked_pack():
    return lambda: ("revoked", ["pack-a"])


def _invalid_pack():
    return lambda: ("invalid", ["pack-a"])


def _raising_pack():
    def _r():
        raise RuntimeError("pack store down")

    return _r


def _ok_boundary():
    return lambda: True


def _bad_boundary():
    return lambda: False


def _raising_boundary():
    def _r():
        raise RuntimeError("boundary probe err")

    return _r


def _ok_threat():
    return lambda: True


def _bad_threat():
    return lambda: False


def _raising_threat():
    def _r():
        raise RuntimeError("threat probe err")

    return _r


def _all_ok(mode: Mode = Mode.M2):
    return dict(
        agent_probe=_healthy_agent(mode),
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )


# ---------------------------------------------------------------------------
# REQ-3308-001 — five components present
# ---------------------------------------------------------------------------


def test_packet_has_five_components_in_fixed_order():
    packet = run_preflight(
        trigger=Trigger.SESSION_START, configured_mode=Mode.M2, **_all_ok()
    )
    assert tuple(cs.component for cs in packet.component_status) == COMPONENT_ORDER
    assert len(packet.component_status) == 5


# ---------------------------------------------------------------------------
# REQ-3308-002 — packet schema fields
# ---------------------------------------------------------------------------


def test_packet_schema_fields():
    packet = run_preflight(
        trigger=Trigger.SESSION_START, configured_mode=Mode.M2, **_all_ok()
    )
    d = packet.to_dict()
    assert set(d.keys()) == {
        "preflight_id",
        "timestamp",
        "trigger",
        "mode",
        "result",
        "decision",
        "component_status",
    }
    assert d["trigger"] == "session_start"
    assert d["mode"] == "M2"
    for cs in d["component_status"]:
        assert set(cs.keys()) == {"component", "status", "reason", "remediation_hint"}


# ---------------------------------------------------------------------------
# REQ-3308-003 + REQ-3308-007 — invariants enforced
# ---------------------------------------------------------------------------


def test_all_pass_yields_session_allowed():
    packet = run_preflight(
        trigger=Trigger.SESSION_START, configured_mode=Mode.M2, **_all_ok()
    )
    assert packet.result == "pass"
    assert packet.decision == "session_allowed"


def test_any_fail_yields_session_blocked():
    args = _all_ok()
    args["proxy_probe"] = _bad_proxy()
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST, configured_mode=Mode.M2, **args
    )
    assert packet.result == "fail"
    assert packet.decision == "session_blocked"


def test_build_packet_invariant_violation_wrong_count():
    with pytest.raises(PacketInvariantError):
        build_packet(
            trigger="session_start",
            mode=Mode.M2,
            component_status=[
                ComponentStatus("endpoint_agent", "pass", None, None),
            ],
            timestamp="2026-05-17T00:00:00Z",
        )


def test_build_packet_invariant_violation_wrong_order():
    with pytest.raises(PacketInvariantError):
        build_packet(
            trigger="session_start",
            mode=Mode.M2,
            component_status=[
                ComponentStatus("tool_proxy", "pass", None, None),
                ComponentStatus("endpoint_agent", "pass", None, None),
                ComponentStatus("rule_pack", "pass", None, None),
                ComponentStatus("privacy_boundary", "pass", None, None),
                ComponentStatus("threat_model", "pass", None, None),
            ],
            timestamp="2026-05-17T00:00:00Z",
        )


def test_build_packet_invariant_violation_invalid_status_string():
    # Construct packet bypassing build_packet to force invariant check directly.
    from src.protocols.runtime.agencyos_local.preflight.packet import (
        PreflightPacket,
        _enforce_invariants,
    )

    bad_packet = PreflightPacket(
        preflight_id="x",
        timestamp="2026-05-17T00:00:00Z",
        trigger="session_start",
        mode=Mode.M2,
        result="pass",
        decision="session_allowed",
        component_status=(
            ComponentStatus("endpoint_agent", "WAT", "x", "x"),
            ComponentStatus("tool_proxy", "pass", None, None),
            ComponentStatus("rule_pack", "pass", None, None),
            ComponentStatus("privacy_boundary", "pass", None, None),
            ComponentStatus("threat_model", "pass", None, None),
        ),
    )
    with pytest.raises(PacketInvariantError):
        _enforce_invariants(bad_packet)


def test_build_packet_invariant_result_mismatch():
    from src.protocols.runtime.agencyos_local.preflight.packet import (
        PreflightPacket,
        _enforce_invariants,
    )

    bad = PreflightPacket(
        preflight_id="x",
        timestamp="t",
        trigger="session_start",
        mode=Mode.M2,
        result="pass",  # lies — one component fails
        decision="session_allowed",
        component_status=(
            ComponentStatus("endpoint_agent", "fail", "agent-down", "h"),
            ComponentStatus("tool_proxy", "pass", None, None),
            ComponentStatus("rule_pack", "pass", None, None),
            ComponentStatus("privacy_boundary", "pass", None, None),
            ComponentStatus("threat_model", "pass", None, None),
        ),
    )
    with pytest.raises(PacketInvariantError):
        _enforce_invariants(bad)


def test_build_packet_invariant_decision_mismatch():
    from src.protocols.runtime.agencyos_local.preflight.packet import (
        PreflightPacket,
        _enforce_invariants,
    )

    bad = PreflightPacket(
        preflight_id="x",
        timestamp="t",
        trigger="session_start",
        mode=Mode.M2,
        result="pass",
        decision="session_blocked",  # lies
        component_status=(
            ComponentStatus("endpoint_agent", "pass", None, None),
            ComponentStatus("tool_proxy", "pass", None, None),
            ComponentStatus("rule_pack", "pass", None, None),
            ComponentStatus("privacy_boundary", "pass", None, None),
            ComponentStatus("threat_model", "pass", None, None),
        ),
    )
    with pytest.raises(PacketInvariantError):
        _enforce_invariants(bad)


# ---------------------------------------------------------------------------
# REQ-3308-004 — trigger table
# ---------------------------------------------------------------------------


def test_session_resume_short_scope_skips_three():
    packet = run_preflight(
        trigger=Trigger.SESSION_RESUME, configured_mode=Mode.M2, **_all_ok()
    )
    by_component = {cs.component: cs for cs in packet.component_status}
    assert by_component["endpoint_agent"].status == "pass"
    assert by_component["rule_pack"].status == "pass"
    assert by_component["tool_proxy"].status == "skip"
    assert by_component["privacy_boundary"].status == "skip"
    assert by_component["threat_model"].status == "skip"


def test_session_resume_short_circuit_on_agent_fail_skips_pack():
    packet = run_preflight(
        trigger=Trigger.SESSION_RESUME,
        configured_mode=Mode.M2,
        agent_probe=_down_agent(Mode.M2),
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )
    by_component = {cs.component: cs for cs in packet.component_status}
    assert by_component["endpoint_agent"].status == "fail"
    assert by_component["rule_pack"].status == "skip"
    assert by_component["rule_pack"].reason == "short-circuit-after-agent-fail"
    assert packet.decision == "session_blocked"


def test_user_request_runs_full_diagnostic_no_short_circuit():
    # Multiple failures should ALL be reported as fail (no skip).
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST,
        configured_mode=Mode.M2,
        agent_probe=_down_agent(Mode.M2),
        proxy_probe=_bad_proxy(),
        pack_probe=_stale_pack(),
        boundary_probe=_bad_boundary(),
        threat_probe=_bad_threat(),
    )
    statuses = {cs.component: cs.status for cs in packet.component_status}
    assert statuses == {
        "endpoint_agent": "fail",
        "tool_proxy": "fail",
        "rule_pack": "fail",
        "privacy_boundary": "fail",
        "threat_model": "fail",
    }


def test_session_start_short_circuit_on_first_fail_skips_remaining():
    packet = run_preflight(
        trigger=Trigger.SESSION_START,
        configured_mode=Mode.M2,
        agent_probe=_down_agent(Mode.M2),
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )
    by_component = {cs.component: cs for cs in packet.component_status}
    assert by_component["endpoint_agent"].status == "fail"
    for c in ("tool_proxy", "rule_pack", "privacy_boundary", "threat_model"):
        assert by_component[c].status == "skip"
        assert by_component[c].reason == "short-circuit-after-prior-fail"


# ---------------------------------------------------------------------------
# REQ-3308-005 — mode-specific degradation tolerance
# ---------------------------------------------------------------------------


def test_m1_resume_tolerates_degraded_agent():
    packet = run_preflight(
        trigger=Trigger.SESSION_RESUME,
        configured_mode=Mode.M1,
        agent_probe=_degraded_agent(Mode.M1),
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )
    by_component = {cs.component: cs for cs in packet.component_status}
    assert by_component["endpoint_agent"].status == "pass"
    assert packet.decision == "session_allowed"


def test_m1_start_does_not_tolerate_degraded_agent():
    packet = run_preflight(
        trigger=Trigger.SESSION_START,
        configured_mode=Mode.M1,
        agent_probe=_degraded_agent(Mode.M1),
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )
    by_component = {cs.component: cs for cs in packet.component_status}
    assert by_component["endpoint_agent"].status == "fail"
    assert by_component["endpoint_agent"].reason == "agent-degraded-mode-strict"


@pytest.mark.parametrize("mode", [Mode.M2, Mode.M3, Mode.M4, Mode.M5])
def test_m2_to_m5_strict_reject_degraded_on_resume(mode):
    packet = run_preflight(
        trigger=Trigger.SESSION_RESUME,
        configured_mode=mode,
        agent_probe=_degraded_agent(mode),
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )
    by_component = {cs.component: cs for cs in packet.component_status}
    assert by_component["endpoint_agent"].status == "fail"
    assert by_component["endpoint_agent"].reason == "agent-degraded-mode-strict"


# ---------------------------------------------------------------------------
# REQ-3308-006 — agent-mode-mismatch
# ---------------------------------------------------------------------------


def test_agent_mode_mismatch_fails_check():
    packet = run_preflight(
        trigger=Trigger.SESSION_START,
        configured_mode=Mode.M3,
        agent_probe=_healthy_agent(Mode.M2),  # mismatch
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )
    by_component = {cs.component: cs for cs in packet.component_status}
    assert by_component["endpoint_agent"].status == "fail"
    assert by_component["endpoint_agent"].reason == "agent-mode-mismatch"


# ---------------------------------------------------------------------------
# REQ-3308-009 — failure reason catalogue + remediation
# ---------------------------------------------------------------------------


def test_remediation_catalogue_covers_all_reasons():
    for r in FailureReason:
        assert r in REMEDIATION_HINTS
        assert remediation_for(r) == REMEDIATION_HINTS[r]


def test_proxy_unreachable_reason_and_hint():
    args = _all_ok()
    args["proxy_probe"] = _bad_proxy()
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST, configured_mode=Mode.M2, **args
    )
    by = {cs.component: cs for cs in packet.component_status}
    assert by["tool_proxy"].reason == "proxy-unreachable"
    assert by["tool_proxy"].remediation_hint == remediation_for(
        FailureReason.PROXY_UNREACHABLE
    )


@pytest.mark.parametrize(
    "pack_factory, expected_reason",
    [
        (_stale_pack, FailureReason.STALE_POLICY),
        (_revoked_pack, FailureReason.REVOKED_POLICY),
        (_invalid_pack, FailureReason.INVALID_POLICY),
    ],
)
def test_rule_pack_failures_map_to_catalogue(pack_factory, expected_reason):
    args = _all_ok()
    args["pack_probe"] = pack_factory()
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST, configured_mode=Mode.M2, **args
    )
    by = {cs.component: cs for cs in packet.component_status}
    assert by["rule_pack"].reason == expected_reason.value


def test_boundary_failure_reason_and_hint():
    args = _all_ok()
    args["boundary_probe"] = _bad_boundary()
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST, configured_mode=Mode.M2, **args
    )
    by = {cs.component: cs for cs in packet.component_status}
    assert by["privacy_boundary"].reason == "boundary-violation"
    assert by["privacy_boundary"].remediation_hint == remediation_for(
        FailureReason.BOUNDARY_VIOLATION
    )


def test_threat_model_failure_reason_and_hint():
    args = _all_ok()
    args["threat_probe"] = _bad_threat()
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST, configured_mode=Mode.M2, **args
    )
    by = {cs.component: cs for cs in packet.component_status}
    assert by["threat_model"].reason == "precondition-failure"


def test_raising_probes_treated_as_failures():
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST,
        configured_mode=Mode.M2,
        agent_probe=_raising_agent(),
        proxy_probe=_raising_proxy(),
        pack_probe=_raising_pack(),
        boundary_probe=_raising_boundary(),
        threat_probe=_raising_threat(),
    )
    statuses = {cs.component: cs.status for cs in packet.component_status}
    assert all(s == "fail" for s in statuses.values())


def test_agent_probe_raises_returns_agent_down():
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST,
        configured_mode=Mode.M2,
        agent_probe=_raising_agent(),
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )
    by = {cs.component: cs for cs in packet.component_status}
    assert by["endpoint_agent"].reason == "agent-down"


# ---------------------------------------------------------------------------
# Default mode resolution + timestamp injection
# ---------------------------------------------------------------------------


def test_default_mode_resolves_from_selection():
    selection_mod.record_selection(Mode.M3)
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST,
        agent_probe=_healthy_agent(Mode.M3),
        proxy_probe=_ok_proxy(),
        pack_probe=_valid_pack(),
        boundary_probe=_ok_boundary(),
        threat_probe=_ok_threat(),
    )
    assert packet.mode is Mode.M3


def test_explicit_timestamp_passed_through():
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST,
        configured_mode=Mode.M2,
        timestamp="2026-05-17T12:34:56+0000",
        **_all_ok(),
    )
    assert packet.timestamp == "2026-05-17T12:34:56+0000"


def test_timestamp_defaults_to_now_when_omitted():
    packet = run_preflight(
        trigger=Trigger.USER_REQUEST, configured_mode=Mode.M2, **_all_ok()
    )
    assert isinstance(packet.timestamp, str) and len(packet.timestamp) > 0


# ---------------------------------------------------------------------------
# Public exports
# ---------------------------------------------------------------------------


def test_public_surface_exports():
    expected = {
        "ComponentStatus",
        "PacketInvariantError",
        "PreflightPacket",
        "FailureReason",
        "remediation_for",
        "Trigger",
        "run_preflight",
        "check_agent_health",
        "check_proxy_reachability",
        "check_rule_pack_validity",
        "check_privacy_boundary",
        "check_threat_model_preconditions",
    }
    assert expected.issubset(set(pf.__all__))
