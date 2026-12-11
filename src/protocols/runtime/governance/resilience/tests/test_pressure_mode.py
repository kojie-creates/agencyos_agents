"""WQ-UNI-3293 — Tests for pressure-aware governance mode.

REQ 3293-R11: >= 20 cases; 100% line coverage of pressure_signal.py +
pressure_mode.py + store.py.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.governance.intelligence.consequence_classifier import Severity
from src.protocols.runtime.governance.resilience.pressure_signal import (
    PressureSignal,
    PressureSignalKind,
    PressureSignalSet,
    RelaxationToken,
)
from src.protocols.runtime.governance.resilience.pressure_mode import (
    GovernanceMode,
    ModePolicy,
    ModeTransition,
    evaluate_mode,
    format_disclosure,
    mode_policy_deltas,
    record_transition,
)
from src.protocols.runtime.governance.resilience.store import ResilienceStore, get_default_store


# -------------------------------------------------------------- helpers


def _sig(kind: PressureSignalKind, level: Severity, at: str = "2026-05-17T00:00:00Z") -> PressureSignal:
    return PressureSignal(
        kind=kind,
        level=level,
        observed_at=at,
        detail=f"{kind.value}@{level.value}",
        source_ref=f"test://{kind.value}",
    )


def _token(operator: str = "op-1", reason: str = "manual relax") -> RelaxationToken:
    return RelaxationToken(operator_id=operator, reason=reason, issued_at="2026-05-17T00:00:01Z")


# -------------------------------------------------------------- REQ R1 enum ordering


def test_governance_mode_ordering():
    assert GovernanceMode.NOMINAL < GovernanceMode.CAUTIOUS
    assert GovernanceMode.CAUTIOUS < GovernanceMode.CONSERVATIVE
    assert GovernanceMode.CONSERVATIVE < GovernanceMode.LOCKDOWN
    assert GovernanceMode.LOCKDOWN > GovernanceMode.NOMINAL
    assert GovernanceMode.NOMINAL.ordinal == 0
    assert GovernanceMode.LOCKDOWN.ordinal == 3
    assert GovernanceMode.NOMINAL <= GovernanceMode.NOMINAL
    assert GovernanceMode.LOCKDOWN >= GovernanceMode.LOCKDOWN


def test_governance_mode_lt_typeerror_for_non_member():
    assert GovernanceMode.NOMINAL.__lt__("nominal") is NotImplemented
    assert GovernanceMode.NOMINAL.__le__("nominal") is NotImplemented
    assert GovernanceMode.NOMINAL.__gt__("nominal") is NotImplemented
    assert GovernanceMode.NOMINAL.__ge__("nominal") is NotImplemented


# -------------------------------------------------------------- REQ R2 enum size


def test_pressure_signal_kind_has_seven_members():
    assert len(list(PressureSignalKind)) == 7


# -------------------------------------------------------------- REQ R3 round-trip


def test_pressure_signal_round_trip():
    sig = _sig(PressureSignalKind.REQUEST_LATENCY, Severity.MODERATE)
    d = sig.to_dict()
    sig2 = PressureSignal.from_dict(d)
    assert sig == sig2


def test_pressure_signal_requires_observed_at():
    with pytest.raises(ValueError, match="observed_at"):
        PressureSignal(
            kind=PressureSignalKind.REQUEST_LATENCY,
            level=Severity.LOW,
            observed_at="",
            detail="x",
            source_ref="y",
        )


def test_pressure_signal_rejects_non_enum_kind():
    with pytest.raises(TypeError, match="kind"):
        PressureSignal(
            kind="request_latency",  # type: ignore[arg-type]
            level=Severity.LOW,
            observed_at="t",
            detail="x",
            source_ref="y",
        )


def test_pressure_signal_rejects_non_enum_level():
    with pytest.raises(TypeError, match="level"):
        PressureSignal(
            kind=PressureSignalKind.REQUEST_LATENCY,
            level="low",  # type: ignore[arg-type]
            observed_at="t",
            detail="x",
            source_ref="y",
        )


# -------------------------------------------------------------- REQ R4 dedup


def test_pressure_signal_set_replaces_same_kind():
    s1 = _sig(PressureSignalKind.REQUEST_LATENCY, Severity.LOW)
    s2 = _sig(PressureSignalKind.REQUEST_LATENCY, Severity.SEVERE, at="2026-05-17T00:00:02Z")
    set1 = PressureSignalSet(signals=(s1,), evaluated_at="t")
    set2 = set1.with_signal(s2)
    assert len(set2.signals) == 1
    assert set2.signals[0].level == Severity.SEVERE


def test_pressure_signal_set_rejects_duplicate_in_constructor():
    s1 = _sig(PressureSignalKind.REQUEST_LATENCY, Severity.LOW)
    s2 = _sig(PressureSignalKind.REQUEST_LATENCY, Severity.MODERATE)
    with pytest.raises(ValueError, match="duplicate"):
        PressureSignalSet(signals=(s1, s2), evaluated_at="t")


def test_pressure_signal_set_with_relaxation_and_evaluated_at():
    s = _sig(PressureSignalKind.REQUEST_LATENCY, Severity.LOW)
    base = PressureSignalSet(signals=(s,), evaluated_at="t")
    tok = _token()
    with_tok = base.with_relaxation(tok)
    with_time = with_tok.with_evaluated_at("t2")
    assert with_tok.relaxation_token == tok
    assert with_time.evaluated_at == "t2"
    assert with_time.relaxation_token == tok
    cleared = with_tok.with_relaxation(None)
    assert cleared.relaxation_token is None


def test_pressure_signal_set_to_dict():
    s = _sig(PressureSignalKind.REQUEST_LATENCY, Severity.LOW)
    tok = _token()
    pset = PressureSignalSet(signals=(s,), evaluated_at="t", relaxation_token=tok)
    d = pset.to_dict()
    assert d["signals"][0]["kind"] == "request_latency"
    assert d["relaxation_token"]["operator_id"] == "op-1"
    empty = PressureSignalSet().to_dict()
    assert empty["signals"] == []
    assert empty["relaxation_token"] is None


# -------------------------------------------------------------- RelaxationToken


def test_relaxation_token_round_trip():
    tok = _token()
    assert RelaxationToken.from_dict(tok.to_dict()) == tok


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"operator_id": "", "reason": "r", "issued_at": "t"}, "operator_id"),
        ({"operator_id": "o", "reason": "", "issued_at": "t"}, "reason"),
        ({"operator_id": "o", "reason": "r", "issued_at": ""}, "issued_at"),
    ],
)
def test_relaxation_token_requires_fields(kwargs, match):
    with pytest.raises(ValueError, match=match):
        RelaxationToken(**kwargs)


# -------------------------------------------------------------- REQ R5 per-kind policy table


@pytest.mark.parametrize(
    "kind,level,expected",
    [
        (PressureSignalKind.REQUEST_LATENCY, Severity.LOW, GovernanceMode.NOMINAL),
        (PressureSignalKind.REQUEST_LATENCY, Severity.MODERATE, GovernanceMode.CAUTIOUS),
        (PressureSignalKind.REQUEST_LATENCY, Severity.ELEVATED, GovernanceMode.CONSERVATIVE),
        (PressureSignalKind.REQUEST_LATENCY, Severity.SEVERE, GovernanceMode.LOCKDOWN),
        (PressureSignalKind.SYNC_STALENESS, Severity.LOW, GovernanceMode.CAUTIOUS),
        (PressureSignalKind.ANOMALY_BURST, Severity.LOW, GovernanceMode.CAUTIOUS),
        (PressureSignalKind.ANOMALY_BURST, Severity.MODERATE, GovernanceMode.CONSERVATIVE),
        (PressureSignalKind.EMERGENCY_OVERRIDE, Severity.LOW, GovernanceMode.LOCKDOWN),
        (PressureSignalKind.EMERGENCY_OVERRIDE, Severity.SEVERE, GovernanceMode.LOCKDOWN),
        (PressureSignalKind.RECEIPT_BACKLOG, Severity.ELEVATED, GovernanceMode.CONSERVATIVE),
        (PressureSignalKind.REVIEWER_QUEUE_SATURATION, Severity.SEVERE, GovernanceMode.LOCKDOWN),
        (PressureSignalKind.OPERATOR_OVERLOAD, Severity.MODERATE, GovernanceMode.CAUTIOUS),
    ],
)
def test_default_policy_per_kind(kind, level, expected):
    policy = ModePolicy()
    assert policy.required_mode(_sig(kind, level)) == expected


def test_policy_unknown_kind_falls_to_nominal():
    # Use a custom table missing one kind and ensure nominal default.
    policy = ModePolicy(table={})
    assert policy.required_mode(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.SEVERE)) == GovernanceMode.NOMINAL


def test_policy_unknown_severity_falls_to_nominal():
    policy = ModePolicy(table={PressureSignalKind.REQUEST_LATENCY: {}})
    assert policy.required_mode(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.SEVERE)) == GovernanceMode.NOMINAL


# -------------------------------------------------------------- evaluate_mode basics


def test_evaluate_mode_empty_signals_returns_nominal_held():
    pset = PressureSignalSet(evaluated_at="t")
    t = evaluate_mode(pset, current=GovernanceMode.NOMINAL)
    assert t.to_mode == GovernanceMode.NOMINAL
    assert not t.is_change()
    assert "held" in t.audit_summary


def test_evaluate_mode_takes_max_over_firing_kinds():
    pset = PressureSignalSet(
        signals=(
            _sig(PressureSignalKind.REQUEST_LATENCY, Severity.MODERATE),  # -> cautious
            _sig(PressureSignalKind.ANOMALY_BURST, Severity.MODERATE),    # -> conservative
        ),
        evaluated_at="t",
    )
    t = evaluate_mode(pset, current=GovernanceMode.NOMINAL)
    assert t.to_mode == GovernanceMode.CONSERVATIVE
    assert t.from_mode == GovernanceMode.NOMINAL
    assert any(s.kind == PressureSignalKind.ANOMALY_BURST for s in t.firing_signals)


# -------------------------------------------------------------- REQ R6 ratchet


def test_ratchet_tighten_allowed_without_token():
    pset = PressureSignalSet(
        signals=(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.SEVERE),),
        evaluated_at="t",
    )
    t = evaluate_mode(pset, current=GovernanceMode.NOMINAL)
    assert t.to_mode == GovernanceMode.LOCKDOWN
    assert t.relaxation_token is None
    assert "tighten" in t.audit_summary


def test_ratchet_relax_without_token_suppressed():
    pset = PressureSignalSet(
        signals=(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.LOW),),
        evaluated_at="t",
    )
    t = evaluate_mode(pset, current=GovernanceMode.CONSERVATIVE)
    assert t.to_mode == GovernanceMode.CONSERVATIVE
    assert t.relaxation_token is None
    assert "suppressed" in t.audit_summary
    assert t.firing_signals == ()


def test_ratchet_relax_with_token_allowed():
    pset = PressureSignalSet(
        signals=(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.LOW),),
        evaluated_at="t",
        relaxation_token=_token(),
    )
    t = evaluate_mode(pset, current=GovernanceMode.CONSERVATIVE)
    assert t.to_mode == GovernanceMode.NOMINAL
    assert t.relaxation_token is not None
    assert "relax" in t.audit_summary
    assert t.is_relaxation()


def test_ratchet_same_mode_no_change_with_token_present():
    # Token present but computed equals current: no relaxation path; held.
    pset = PressureSignalSet(
        signals=(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.MODERATE),),  # cautious
        evaluated_at="t",
        relaxation_token=_token(),
    )
    t = evaluate_mode(pset, current=GovernanceMode.CAUTIOUS)
    assert t.to_mode == GovernanceMode.CAUTIOUS
    assert t.relaxation_token is None
    assert "held" in t.audit_summary


# -------------------------------------------------------------- REQ R7 ModeTransition round-trip


def test_mode_transition_round_trip_with_token():
    pset = PressureSignalSet(
        signals=(_sig(PressureSignalKind.ANOMALY_BURST, Severity.SEVERE),),
        evaluated_at="t",
    )
    t = evaluate_mode(pset, current=GovernanceMode.NOMINAL)
    d = t.to_dict()
    t2 = ModeTransition.from_dict(d)
    assert t == t2


def test_mode_transition_round_trip_no_signals():
    t = ModeTransition(
        from_mode=GovernanceMode.NOMINAL,
        to_mode=GovernanceMode.NOMINAL,
        evaluated_at="t",
    )
    t2 = ModeTransition.from_dict(t.to_dict())
    assert t == t2
    assert t.to_dict()["relaxation_token"] is None


# -------------------------------------------------------------- REQ R8 store append vs no-op


def test_record_transition_appends_on_change(tmp_path: Path):
    store = ResilienceStore(base_path=tmp_path)
    pset = PressureSignalSet(
        signals=(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.SEVERE),),
        evaluated_at="t",
    )
    t = evaluate_mode(pset, current=GovernanceMode.NOMINAL)
    wrote = record_transition(t, store=store)
    assert wrote is True
    rows = list(store.iter_transitions())
    assert len(rows) == 1
    assert rows[0]["to_mode"] == "lockdown"


def test_record_transition_noop_on_same_mode(tmp_path: Path):
    store = ResilienceStore(base_path=tmp_path)
    pset = PressureSignalSet(evaluated_at="t")
    t = evaluate_mode(pset, current=GovernanceMode.NOMINAL)
    wrote = record_transition(t, store=store)
    assert wrote is False
    assert not store.mode_path.exists()


# -------------------------------------------------------------- REQ R9 mode_policy_deltas


def test_mode_policy_deltas_present_and_advisory():
    for mode in GovernanceMode:
        deltas = mode_policy_deltas(mode)
        assert isinstance(deltas, dict)
        assert "require_named_approver_for" in deltas
    # Mutation of return value does not affect the table.
    d = mode_policy_deltas(GovernanceMode.NOMINAL)
    d["require_named_approver_for"] = "tampered"
    assert mode_policy_deltas(GovernanceMode.NOMINAL)["require_named_approver_for"] != "tampered"


# -------------------------------------------------------------- REQ R10 disclosure


def test_format_disclosure_no_relaxer_renders_null():
    pset = PressureSignalSet(
        signals=(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.SEVERE),),
        evaluated_at="t",
    )
    t = evaluate_mode(pset, current=GovernanceMode.NOMINAL)
    d = format_disclosure(t)
    assert d["mode"] == "lockdown"
    assert d["since"] == "t"
    assert d["firing_kinds"] == ["request_latency"]
    assert d["is_relaxation"] is False
    assert d["relaxer"] is None
    assert d["relaxer"] != ""


def test_format_disclosure_with_relaxer():
    pset = PressureSignalSet(
        signals=(_sig(PressureSignalKind.REQUEST_LATENCY, Severity.LOW),),
        evaluated_at="t",
        relaxation_token=_token(operator="alice"),
    )
    t = evaluate_mode(pset, current=GovernanceMode.CONSERVATIVE)
    d = format_disclosure(t)
    assert d["is_relaxation"] is True
    assert d["relaxer"] == "alice"


# -------------------------------------------------------------- per-kind fire / no-fire (7 kinds)


@pytest.mark.parametrize(
    "kind,fire_level,nofire_level,fire_mode",
    [
        (PressureSignalKind.REQUEST_LATENCY, Severity.SEVERE, Severity.LOW, GovernanceMode.LOCKDOWN),
        (PressureSignalKind.RECEIPT_BACKLOG, Severity.ELEVATED, Severity.LOW, GovernanceMode.CONSERVATIVE),
        (PressureSignalKind.REVIEWER_QUEUE_SATURATION, Severity.MODERATE, Severity.LOW, GovernanceMode.CAUTIOUS),
        (PressureSignalKind.SYNC_STALENESS, Severity.ELEVATED, Severity.LOW, GovernanceMode.CONSERVATIVE),
        (PressureSignalKind.OPERATOR_OVERLOAD, Severity.SEVERE, Severity.LOW, GovernanceMode.LOCKDOWN),
        (PressureSignalKind.ANOMALY_BURST, Severity.MODERATE, Severity.LOW, GovernanceMode.CONSERVATIVE),
        (PressureSignalKind.EMERGENCY_OVERRIDE, Severity.LOW, None, GovernanceMode.LOCKDOWN),
    ],
)
def test_kind_fire_and_no_fire(kind, fire_level, nofire_level, fire_mode):
    pset_fire = PressureSignalSet(signals=(_sig(kind, fire_level),), evaluated_at="t")
    t = evaluate_mode(pset_fire, current=GovernanceMode.NOMINAL)
    assert t.to_mode == fire_mode

    if nofire_level is not None:
        pset_nofire = PressureSignalSet(signals=(_sig(kind, nofire_level),), evaluated_at="t")
        t2 = evaluate_mode(pset_nofire, current=GovernanceMode.NOMINAL)
        # No-fire means it should NOT escalate beyond cautious.
        assert t2.to_mode <= GovernanceMode.CAUTIOUS


# -------------------------------------------------------------- store smoke


def test_store_writes_all_three_streams(tmp_path: Path):
    store = ResilienceStore(base_path=tmp_path)
    store.append_transition({"k": "v1"})
    store.append_diagnostic_report({"k": "v2"})
    store.append_learning_receipt({"k": "v3"})
    assert list(store.iter_transitions()) == [{"k": "v1"}]
    assert list(store.iter_diagnostic_reports()) == [{"k": "v2"}]
    assert list(store.iter_learning_receipts()) == [{"k": "v3"}]


def test_store_iter_empty_when_missing(tmp_path: Path):
    store = ResilienceStore(base_path=tmp_path / "absent")
    assert list(store.iter_transitions()) == []
    assert list(store.iter_diagnostic_reports()) == []
    assert list(store.iter_learning_receipts()) == []


def test_store_skips_blank_lines(tmp_path: Path):
    store = ResilienceStore(base_path=tmp_path)
    store.append_transition({"k": "v1"})
    # Inject blank line manually.
    with store.mode_path.open("a", encoding="utf-8") as f:
        f.write("\n")
    store.append_transition({"k": "v2"})
    rows = list(store.iter_transitions())
    assert rows == [{"k": "v1"}, {"k": "v2"}]


def test_store_default_path_constant():
    store = get_default_store()
    assert store.base_path == Path("runtime_state/governance_resilience")
    assert store.mode_path.name == "mode.jsonl"
    assert store.diagnostic_path.name == "diagnostics.jsonl"
    assert store.learning_path.name == "learning_receipts.jsonl"


def test_store_serializes_deterministically(tmp_path: Path):
    store = ResilienceStore(base_path=tmp_path)
    store.append_transition({"b": 2, "a": 1})
    text = store.mode_path.read_text(encoding="utf-8").strip()
    assert text == json.dumps({"a": 1, "b": 2}, sort_keys=True, separators=(",", ":"))
