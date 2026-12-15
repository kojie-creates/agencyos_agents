"""REQ-3430-004: tools/validate/pre_commit_lifecycle.py:check_ticket matrix."""
from __future__ import annotations

import pytest

from tools.validate import pre_commit_lifecycle as mod


class _Ticket:
    def __init__(self, stage):
        self.stage = stage


class _Handoff:
    def __init__(self, from_stage=None, to_stage=None):
        self.from_stage = from_stage
        self.to_stage = to_stage


class _FakeClient:
    def __init__(self, ticket, handoffs, raises_on=None):
        self._ticket = ticket
        self._handoffs = handoffs
        self._raises_on = raises_on or set()
        self.list_calls = 0

    def get_ticket(self, wq_id):
        if "get_ticket" in self._raises_on:
            raise RuntimeError("boom")
        return self._ticket

    def list_handoffs(self, wq_id):
        if "list_handoffs" in self._raises_on:
            raise RuntimeError("boom")
        self.list_calls += 1
        return self._handoffs


def _factory(client):
    return lambda: client


def _no_sleep(_):
    return None


# --- Stage tests (REQ-004 / §3.3 codes 10, 11, 0) ---------------------------

@pytest.mark.parametrize("stage", ["engineering", "qa", "truth-keeper", "truth_keeper", "closed"])
def test_stage_accepted_with_both_handoffs(stage):
    c = _FakeClient(
        _Ticket(stage),
        [_Handoff(from_stage="architect", to_stage="engineering"),
         _Handoff(from_stage="engineering", to_stage="qa")],
    )
    assert mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep) == 0


@pytest.mark.parametrize("stage", ["open", "product_steward", "architect", "", None])
def test_stage_too_early_returns_11(stage):
    c = _FakeClient(_Ticket(stage), [])
    assert mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep) == 11


def test_ticket_not_found_returns_10():
    c = _FakeClient(None, [])
    assert mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep) == 10


# --- Handoff tests (REQ-004 / §3.3 codes 12, 13) ----------------------------

def test_missing_architect_returns_12():
    c = _FakeClient(
        _Ticket("engineering"),
        [_Handoff(from_stage="engineering", to_stage="qa")],
    )
    rc = mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep)
    assert rc == 12
    # Race re-fetch attempted -> list called twice.
    assert c.list_calls == 2


def test_missing_engineering_returns_13():
    c = _FakeClient(
        _Ticket("engineering"),
        [_Handoff(from_stage="architect", to_stage="engineering")],
    )
    rc = mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep)
    assert rc == 13
    assert c.list_calls == 2


def test_missing_both_returns_12():
    c = _FakeClient(_Ticket("engineering"), [])
    rc = mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep)
    assert rc == 12


def test_race_window_succeeds_on_refetch():
    class FlakyClient(_FakeClient):
        def list_handoffs(self, wq_id):
            self.list_calls += 1
            if self.list_calls == 1:
                return [_Handoff(from_stage="architect", to_stage="engineering")]
            return [
                _Handoff(from_stage="architect", to_stage="engineering"),
                _Handoff(from_stage="engineering", to_stage="qa"),
            ]
    c = FlakyClient(_Ticket("engineering"), [])
    assert mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep) == 0
    assert c.list_calls == 2


# --- Supabase unreachable / transient (code 20) -----------------------------

def test_factory_raises_returns_20():
    def factory():
        raise RuntimeError("connection refused")
    assert mod.check_ticket("WQ-UNI-1", client_factory=factory, sleep=_no_sleep) == 20


def test_get_ticket_raises_returns_20():
    c = _FakeClient(_Ticket("engineering"), [], raises_on={"get_ticket"})
    assert mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep) == 20


def test_list_handoffs_raises_returns_20():
    c = _FakeClient(_Ticket("engineering"), [], raises_on={"list_handoffs"})
    assert mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep) == 20


def test_list_handoffs_raises_on_refetch_returns_20():
    class HalfFlaky(_FakeClient):
        def list_handoffs(self, wq_id):
            self.list_calls += 1
            if self.list_calls == 1:
                return []  # first call: missing -> triggers re-fetch
            raise RuntimeError("transient")
    c = HalfFlaky(_Ticket("engineering"), [])
    assert mod.check_ticket("WQ-UNI-1", client_factory=_factory(c), sleep=_no_sleep) == 20


# --- Default client factory path --------------------------------------------

def test_check_ticket_uses_default_client_when_factory_none(monkeypatch):
    # Patch tools.ticketing.default_client at import location so the
    # None-factory branch (line: `from tools.ticketing import default_client`)
    # is exercised.
    fake = _FakeClient(
        _Ticket("engineering"),
        [_Handoff(from_stage="architect", to_stage="engineering"),
         _Handoff(from_stage="engineering", to_stage="qa")],
    )
    import tools.ticketing as ticketing
    monkeypatch.setattr(ticketing, "default_client", lambda: fake)
    assert mod.check_ticket("WQ-UNI-1", client_factory=None, sleep=_no_sleep) == 0


# --- CLI / main -------------------------------------------------------------

def test_main_no_args_returns_1(capsys):
    assert mod.main([]) == 1
    assert "Usage" in capsys.readouterr().out


def test_main_help_returns_1(capsys):
    assert mod.main(["-h"]) == 1


def test_main_passes(monkeypatch, capsys):
    monkeypatch.setattr(mod, "check_ticket", lambda wq: 0)
    rc = mod.main(["WQ-UNI-1"])
    assert rc == 0
    assert "PASS" in capsys.readouterr().out


@pytest.mark.parametrize("rc, msg", [
    (10, "not found"),
    (11, "too early"),
    (12, "architect"),
    (13, "engineering"),
    (20, "unreachable"),
    (99, "unknown exit code 99"),
])
def test_main_failure_messages(monkeypatch, capsys, rc, msg):
    monkeypatch.setattr(mod, "check_ticket", lambda wq: rc)
    out_rc = mod.main(["WQ-UNI-1"])
    assert out_rc == rc
    assert msg in capsys.readouterr().out


def test_normalize_stage_handles_blank():
    assert mod._normalize_stage(None) == ""
    assert mod._normalize_stage("  Engineering  ") == "engineering"
    assert mod._normalize_stage("truth_keeper") == "truth-keeper"
