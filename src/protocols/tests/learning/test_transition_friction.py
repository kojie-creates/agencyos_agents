"""Tests for the WQ-INTEL-A5 transition-friction loop pieces:
the client sink helper, the miner parser, and the benchmark counting logic.
"""
from __future__ import annotations

import os
from pathlib import Path

from tools.ticketing.client import _log_transition_failure, _transition_audit_path
from tools.learning.miner import parse_transition_audit
from tools.learning import transition_benchmark as tb


# --------------------------------------------------------------------------- sink
class TestSink:
    def test_logs_failure_line(self, tmp_path, monkeypatch):
        audit = tmp_path / "lifecycle_transition_audit.txt"
        monkeypatch.setenv("ORIN_TRANSITION_AUDIT", str(audit))
        _log_transition_failure("WQ-X-1", "product_steward", "architect",
                                ValueError("no ps_routing note found.\nsecond line"))
        line = audit.read_text(encoding="utf-8").strip()
        assert "TRANSITION_FAIL wq=WQ-X-1 from=product_steward to=architect" in line
        assert "error=ValueError" in line
        assert "no ps_routing note found." in line and "second line" not in line  # first line only

    def test_best_effort_never_raises(self, tmp_path, monkeypatch):
        # parent dir does not exist -> helper returns silently, writes nothing, no raise
        monkeypatch.setenv("ORIN_TRANSITION_AUDIT", str(tmp_path / "nope" / "a.txt"))
        _log_transition_failure("WQ-X-2", "a", "b", RuntimeError("boom"))
        assert not (tmp_path / "nope").exists()

    def test_audit_path_env_override(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORIN_TRANSITION_AUDIT", str(tmp_path / "x.txt"))
        assert _transition_audit_path() == tmp_path / "x.txt"


# --------------------------------------------------------------------------- miner
def test_parse_transition_audit_groups_by_edge_and_error():
    text = "\n".join([
        "[2026-06-03T10:00:00] TRANSITION_FAIL wq=A from=product_steward to=architect error=StageTransitionEvidenceError :: no ps_routing note",
        "[2026-06-03T10:01:00] TRANSITION_FAIL wq=B from=product_steward to=architect error=StageTransitionEvidenceError :: no ps_routing note",
        "[2026-06-03T10:02:00] TRANSITION_FAIL wq=C from=engineering to=qa_tester error=HandoffPersistenceError :: no handoffs row",
        "[2026-06-03T10:03:00] an unrelated log line that should be ignored",
    ])
    pats = parse_transition_audit(text)
    assert len(pats) == 2
    by_sig = {p.signature: p for p in pats}
    ps_arch = by_sig["stage transition product_steward->architect rejected (StageTransitionEvidenceError)"]
    assert ps_arch.occurrences == 2 and ps_arch.kind == "lifecycle_transition_friction"
    assert ps_arch.proposed_layer_hint == "memory" and len(ps_arch.evidence) == 2


# --------------------------------------------------------------------------- benchmark
class FakeGateClient:
    """Models the real ps->architect gate cascade: note -> handoff row -> evidence schema."""
    def __init__(self):
        self.notes: list[str] = []
        self.handoffs: list[tuple] = []

    def append_note(self, wq_id, body, kind, author=None):
        self.notes.append(kind)

    def record_handoff(self, wq_id, *, from_stage, to_stage, packet, from_owner=None,
                       to_owner=None, created_by=None):
        if not packet.get("evidence"):
            raise ValueError("evidence missing")
        self.handoffs.append((from_stage, to_stage))

    def update_ticket(self, wq_id, *, stage=None, current_owner=None):
        if "ps_routing" not in self.notes:
            raise ValueError("no ps_routing note found")
        if not self.handoffs:
            raise ValueError("no handoffs row exists")
        return True


def test_naive_hits_three_gates():
    assert tb.naive_attempt(FakeGateClient(), "WQ-BENCH") == 3


def test_cheatsheet_hits_zero_gates():
    assert tb.cheatsheet_attempt(FakeGateClient(), "WQ-BENCH") == 0


def test_cheatsheet_strictly_better_than_naive():
    assert tb.cheatsheet_attempt(FakeGateClient(), "X") < tb.naive_attempt(FakeGateClient(), "Y")


class _NoGateClient:
    """No gates — update always succeeds (covers naive early-return paths)."""
    def append_note(self, *a, **k): pass
    def record_handoff(self, *a, **k): pass
    def update_ticket(self, *a, **k): return True


class _AlwaysFailUpdate(_NoGateClient):
    """Models the evidence gate but update_ticket always rejects (covers failure branches)."""
    def record_handoff(self, wq_id, *, from_stage, to_stage, packet, **k):
        if not packet.get("evidence"):
            raise ValueError("evidence missing")
    def update_ticket(self, *a, **k): raise ValueError("still rejected")


class _NoteOnlyGate(_NoGateClient):
    """Only the note gate exists (covers naive's gate-2 early return)."""
    def __init__(self): self.notes: list[str] = []
    def append_note(self, wq_id, body, kind, author=None): self.notes.append(kind)
    def update_ticket(self, *a, **k):
        if "ps_routing" not in self.notes:
            raise ValueError("no ps_routing note found")
        return True


def test_naive_returns_zero_when_no_gates():
    assert tb.naive_attempt(_NoGateClient(), "X") == 0


def test_naive_returns_one_when_only_note_gate():
    assert tb.naive_attempt(_NoteOnlyGate(), "X") == 1


def test_cheatsheet_counts_residual_rejection():
    assert tb.cheatsheet_attempt(_AlwaysFailUpdate(), "X") == 1


def test_naive_counts_residual_rejection_when_final_update_fails():
    assert tb.naive_attempt(_AlwaysFailUpdate(), "X") == 4  # 3 gates + final update still fails
