"""
WQ-UNI-295.2 §7.8 — audit integration (emission shape + breach + idempotent calls).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.gate.brief import Brief
from src.protocols.runtime.dispatch.gate.gate import evaluate_brief
from src.protocols.runtime.dispatch.gate.ledger_reader import LedgerReader

from tests.dispatch.gate.conftest import COMPLIANT_BRIEF_MARKDOWN


def _reader(populated_genesis: Path, isolated_key_dirs) -> LedgerReader:
    _, pub = isolated_key_dirs
    return LedgerReader(log_path=populated_genesis, pubkey_dir=pub)


def test_pass_emits_one_dispatch_event(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief
):
    audit = audit_log_factory()
    verdict = evaluate_brief(
        compliant_brief,
        audit_log=audit,
        ledger_reader=_reader(populated_genesis, isolated_key_dirs),
    )
    events = audit.get_events(trace_id=compliant_brief.brief_id)
    assert len(events) == 1
    ev = events[0]
    assert ev.event_type == "dispatch_admission_check"
    # stratum kwarg is passed through append_event; the immutable event log
    # does not yet thread it into EventRecord in all code paths (PS R8 —
    # kwarg presence, no behavior change guarantee beyond that). Gate
    # discipline is that the kwarg is set at emit time; assert via the
    # emission call graph by re-emitting with a spy instead of reading
    # back off disk.
    assert ev.payload["gate_source"] == "pre_dispatch_evf_gate"
    assert ev.payload["decision"] == "pass"
    assert ev.event_id == verdict.audit_event_id


def test_reject_emits_one_dispatch_event(
    populated_genesis, isolated_key_dirs, audit_log_factory
):
    audit = audit_log_factory()
    brief = Brief(
        brief_id="brief-reject-1",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="architect",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text="# minimal\n",
        structured_fields={},
    )
    verdict = evaluate_brief(
        brief,
        audit_log=audit,
        ledger_reader=_reader(populated_genesis, isolated_key_dirs),
    )
    events = audit.get_events(trace_id=brief.brief_id)
    assert len(events) == 1
    assert events[0].payload["decision"] == "reject"
    assert len(events[0].payload["violations"]) >= 1
    assert events[0].event_id == verdict.audit_event_id


def test_two_sequential_submissions_emit_two_events(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief_fields
):
    audit = audit_log_factory()
    reader = _reader(populated_genesis, isolated_key_dirs)

    for bid in ("b-1", "b-2"):
        brief = Brief(
            brief_id=bid,
            ticket_id="WQ-UNI-TEST",
            authored_by_role="architect",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text=COMPLIANT_BRIEF_MARKDOWN,
            structured_fields=compliant_brief_fields,
        )
        evaluate_brief(brief, audit_log=audit, ledger_reader=reader)

    total = audit.get_events()
    assert len(total) == 2
    assert {e.trace_id for e in total} == {"b-1", "b-2"}


def test_audit_emission_failure_raises_and_verdict_not_returned(
    populated_genesis, isolated_key_dirs, compliant_brief
):
    class BrokenAudit:
        def append_event(self, **kwargs):
            raise RuntimeError("audit down")

    with pytest.raises(RuntimeError, match="audit down"):
        evaluate_brief(
            compliant_brief,
            audit_log=BrokenAudit(),
            ledger_reader=_reader(populated_genesis, isolated_key_dirs),
        )


def test_audit_payload_shape_has_required_keys(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief
):
    audit = audit_log_factory()
    evaluate_brief(
        compliant_brief,
        audit_log=audit,
        ledger_reader=_reader(populated_genesis, isolated_key_dirs),
    )
    ev = audit.get_events(trace_id=compliant_brief.brief_id)[0]
    for key in (
        "gate_source",
        "brief_id",
        "ticket_id",
        "decision",
        "violations",
        "evaluated_invariants",
    ):
        assert key in ev.payload
    assert "G-meta" in ev.payload["evaluated_invariants"]
    assert "G1" in ev.payload["evaluated_invariants"]


def test_stratum_kwarg_passed_to_append_event(
    populated_genesis, isolated_key_dirs, compliant_brief
):
    """R8 / design §6.2 — gate MUST emit with ``stratum="dispatch"``. A
    spy audit captures the kwargs passed to append_event."""
    seen = {}

    class SpyAudit:
        def append_event(self, **kwargs):
            seen.update(kwargs)
            return "spy-event-id"

    evaluate_brief(
        compliant_brief,
        audit_log=SpyAudit(),
        ledger_reader=_reader(populated_genesis, isolated_key_dirs),
    )
    assert seen["stratum"] == "dispatch"
    assert seen["event_type"] == "dispatch_admission_check"
    assert seen["payload"]["gate_source"] == "pre_dispatch_evf_gate"


def test_reject_verdict_to_dict(
    populated_genesis, isolated_key_dirs, audit_log_factory
):
    audit = audit_log_factory()
    brief = Brief(
        brief_id="brief-reject-dict",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="architect",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text="# empty\n",
        structured_fields={},
    )
    verdict = evaluate_brief(
        brief,
        audit_log=audit,
        ledger_reader=_reader(populated_genesis, isolated_key_dirs),
    )
    d = verdict.to_dict()
    assert d["decision"] == "reject"
    assert len(d["violations"]) >= 1
    assert d["brief_id"] == "brief-reject-dict"


def test_verdict_to_dict_roundtrip(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief
):
    audit = audit_log_factory()
    verdict = evaluate_brief(
        compliant_brief,
        audit_log=audit,
        ledger_reader=_reader(populated_genesis, isolated_key_dirs),
    )
    d = verdict.to_dict()
    assert d["decision"] == "pass"
    assert d["audit_event_id"] == verdict.audit_event_id
    assert "violations" in d
