"""WQ-PILOT-08 — inline-enforcement proof: in-process fail-closed chokepoint."""
import pytest

from src.protocols.runtime.pilot.inline_gate import ActionDenied, GateResult, enforce


def _row(**over):
    d = dict(
        ai_action_id="aa-1", encounter_id="enc-1", record_id="rec-1", scenario=1,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:rec-1",
        actor="system:bot", org="org-test", decision_point="triage", rule_invoked="R-1@v1",
    )
    d.update(over)
    return d


class Spy:
    """Side-effecting callable; records whether/how often it ran."""
    def __init__(self, result="DID-RUN"):
        self.calls = 0
        self.result = result

    def __call__(self):
        self.calls += 1
        return self.result


TS = "2026-06-10T00:00:00+00:00"


# --- ALLOW / WARN proceed ---------------------------------------------------

def test_allow_runs_action_once_and_returns_result():
    spy = Spy("lab-order-drafted")
    # scenario 5 (lab ordering) has no overlay -> a clean row is a true Allow
    res = enforce(_row(scenario=5, decision_point="lab_order"), spy, timestamp=TS)
    assert isinstance(res, GateResult)
    assert res.allowed is True
    assert res.enforcement_state == "Allow"
    assert res.result == "lab-order-drafted"
    assert spy.calls == 1
    assert res.receipt.enforcement_state == "Allow"


def test_warn_proceeds_and_runs_action():
    spy = Spy()
    # scenario 3 + partial consent -> Warn (action proceeds with oversight)
    res = enforce(_row(scenario=3, consent_status="Partial"), spy, timestamp=TS)
    assert res.allowed is True
    assert res.enforcement_state == "Warn"
    assert spy.calls == 1


# --- BLOCK / HOLD / ESCALATE prevent (the proof) ----------------------------

def test_block_prevents_action_and_raises():
    spy = Spy()
    with pytest.raises(ActionDenied) as ei:
        enforce(_row(scenario=3, vendor_location="Offshore-Blocked"), spy, timestamp=TS)
    # the load-bearing assertion: the action NEVER ran
    assert spy.calls == 0
    assert ei.value.enforcement_state == "Block"
    assert ei.value.receipt is not None
    assert ei.value.receipt.enforcement_state == "Block"


def test_hold_prevents_action():
    spy = Spy()
    with pytest.raises(ActionDenied) as ei:
        enforce(_row(scenario=3, vendor_location="Domestic-Pending"), spy, timestamp=TS)
    assert spy.calls == 0
    assert ei.value.enforcement_state == "Hold"


def test_escalate_prevents_action_and_carries_target():
    spy = Spy()
    with pytest.raises(ActionDenied) as ei:
        enforce(_row(scenario=1, failure_mode_id="F-06"), spy, timestamp=TS)
    assert spy.calls == 0
    assert ei.value.enforcement_state == "Escalate"
    assert ei.value.receipt.escalation_target


# --- FAIL-CLOSED ------------------------------------------------------------

def test_invalid_row_fails_closed_without_running_action():
    spy = Spy()
    with pytest.raises(ActionDenied) as ei:
        enforce(_row(authority_state="Bogus"), spy, timestamp=TS)  # bad vocab
    assert spy.calls == 0                       # action never ran
    assert ei.value.reason == "evaluation_failed"
    assert ei.value.receipt is None


def test_missing_field_fails_closed():
    spy = Spy()
    bad = _row()
    del bad["actor"]
    with pytest.raises(ActionDenied):
        enforce(bad, spy, timestamp=TS)
    assert spy.calls == 0


# --- evidence + accepts parsed rows -----------------------------------------

def test_receipt_emitted_on_allow_and_deny():
    allow = enforce(_row(scenario=5, decision_point="lab_order"), Spy(), timestamp=TS)
    assert allow.receipt.to_dict()["enforcement_state"] == "Allow"
    try:
        enforce(_row(authority_state="Absent"), Spy(), timestamp=TS)  # Block
    except ActionDenied as d:
        assert d.receipt.to_dict()["enforcement_state"] == "Block"


def test_accepts_already_parsed_row():
    from src.protocols.runtime.pilot.contract import parse_input_row
    spy = Spy()
    res = enforce(parse_input_row(_row()), spy, timestamp=TS)
    assert res.allowed is True and spy.calls == 1


def test_custom_decider_can_force_block(monkeypatch):
    from src.protocols.runtime.pilot.runner import CoreDecision
    from src.protocols.runtime.pilot.receipt import PilotEnforcementState
    spy = Spy()
    def always_block(row):
        return CoreDecision(PilotEnforcementState.BLOCK, None, False, "forced")
    with pytest.raises(ActionDenied):
        enforce(_row(), spy, decide=always_block, timestamp=TS)
    assert spy.calls == 0
