"""
WQ-UNI-295.2 §7.3 — full-brief round-trip through populated genesis.

Uses the ``populated_genesis`` fixture so each test operates on an
ephemeral signed ledger rooted in ``tmp_path``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.gate.brief import Brief
from src.protocols.runtime.dispatch.gate.gate import evaluate_brief
from src.protocols.runtime.dispatch.gate.ledger_reader import LedgerReader
from src.protocols.runtime.dispatch.gate.rejection import GatePass, GateReject

from tests.dispatch.gate.conftest import COMPLIANT_BRIEF_MARKDOWN


def _first_banned_term() -> str:
    """Return the first banned token from the G5 predicate body. Keeps
    this test file firewall-clean while still exercising the rejection
    path (the genesis module is the sole declared carve-out location)."""
    from src.protocols.runtime.dispatch.ledger.genesis import G5

    return G5["predicate"]["args"]["terms_case_insensitive"][0]


def _reader(populated_genesis: Path, isolated_key_dirs) -> LedgerReader:
    _, public_dir = isolated_key_dirs
    return LedgerReader(log_path=populated_genesis, pubkey_dir=public_dir)


def test_compliant_brief_round_trips_to_pass(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief
):
    reader = _reader(populated_genesis, isolated_key_dirs)
    audit = audit_log_factory()

    verdict = evaluate_brief(
        compliant_brief, audit_log=audit, ledger_reader=reader
    )
    assert isinstance(verdict, GatePass)
    assert verdict.decision == "pass"
    assert verdict.audit_event_id
    # one audit event emitted
    events = audit.get_events(trace_id=compliant_brief.brief_id)
    assert len(events) == 1
    assert events[0].event_type == "dispatch_admission_check"
    assert events[0].payload["gate_source"] == "pre_dispatch_evf_gate"
    assert events[0].payload["decision"] == "pass"


def test_missing_g1_field_rejects(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief_fields
):
    reader = _reader(populated_genesis, isolated_key_dirs)
    audit = audit_log_factory()
    fields = dict(compliant_brief_fields)
    del fields["coverage_pct"]  # G1 + G4 touched
    brief = Brief(
        brief_id="brief-002",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="architect",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=COMPLIANT_BRIEF_MARKDOWN,
        structured_fields=fields,
    )
    verdict = evaluate_brief(brief, audit_log=audit, ledger_reader=reader)
    assert isinstance(verdict, GateReject)
    ids = {v.invariant_id for v in verdict.violations}
    assert "G1" in ids


def test_firewall_hit_rejects(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief_fields
):
    reader = _reader(populated_genesis, isolated_key_dirs)
    audit = audit_log_factory()
    # Insert one banned token from G5 list (architect-authored, no carve-out).
    # Construct banned token from G5 predicate body so this file does not
    # itself enumerate firewall vocabulary.
    banned = _first_banned_term()
    tainted_markdown = COMPLIANT_BRIEF_MARKDOWN + f"\n\nExtra: {banned} reference.\n"
    brief = Brief(
        brief_id="brief-003",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="architect",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=tainted_markdown,
        structured_fields=compliant_brief_fields,
    )
    verdict = evaluate_brief(brief, audit_log=audit, ledger_reader=reader)
    assert isinstance(verdict, GateReject)
    ids = {v.invariant_id for v in verdict.violations}
    assert "G5" in ids


def test_missing_do_not_section_rejects(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief_fields
):
    reader = _reader(populated_genesis, isolated_key_dirs)
    audit = audit_log_factory()
    bad = COMPLIANT_BRIEF_MARKDOWN.replace("## DO NOT\n- no firewall violations", "")
    brief = Brief(
        brief_id="brief-004",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="architect",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=bad,
        structured_fields=compliant_brief_fields,
    )
    verdict = evaluate_brief(brief, audit_log=audit, ledger_reader=reader)
    assert isinstance(verdict, GateReject)
    ids = {v.invariant_id for v in verdict.violations}
    # G3 and/or G6 trigger on missing "DO NOT"
    assert "G3" in ids or "G6" in ids


def test_multi_violation_brief(
    populated_genesis, isolated_key_dirs, audit_log_factory
):
    reader = _reader(populated_genesis, isolated_key_dirs)
    audit = audit_log_factory()
    # Missing G7 block entirely, empty structured_fields → G1/G2/G4 fail too.
    markdown = "# Broken\n\nNothing useful here.\n"
    brief = Brief(
        brief_id="brief-005",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="architect",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=markdown,
        structured_fields={},
    )
    verdict = evaluate_brief(brief, audit_log=audit, ledger_reader=reader)
    assert isinstance(verdict, GateReject)
    assert len(verdict.violations) >= 3


def test_firewall_definition_artifact_exception_for_ps(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief_fields
):
    """R6 — PS-authored brief flagged as firewall_definition_artifact may
    enumerate banned tokens."""
    reader = _reader(populated_genesis, isolated_key_dirs)
    audit = audit_log_factory()
    banned = _first_banned_term()
    tainted = COMPLIANT_BRIEF_MARKDOWN + f"\n\nBanned: {banned} example.\n"
    fields = dict(compliant_brief_fields)
    fields["firewall_definition_artifact"] = True
    brief = Brief(
        brief_id="brief-006",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="product_steward",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=tainted,
        structured_fields=fields,
    )
    verdict = evaluate_brief(brief, audit_log=audit, ledger_reader=reader)
    assert isinstance(verdict, GatePass)


def test_firewall_definition_flag_does_not_bypass_for_non_ps(
    populated_genesis, isolated_key_dirs, audit_log_factory, compliant_brief_fields
):
    reader = _reader(populated_genesis, isolated_key_dirs)
    audit = audit_log_factory()
    banned = _first_banned_term()
    tainted = COMPLIANT_BRIEF_MARKDOWN + f"\n\nBanned: {banned} example.\n"
    fields = dict(compliant_brief_fields)
    fields["firewall_definition_artifact"] = True  # flag set
    brief = Brief(
        brief_id="brief-007",
        ticket_id="WQ-UNI-TEST",
        authored_by_role="architect",  # NOT PS
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=tainted,
        structured_fields=fields,
    )
    verdict = evaluate_brief(brief, audit_log=audit, ledger_reader=reader)
    assert isinstance(verdict, GateReject)
    ids = {v.invariant_id for v in verdict.violations}
    assert "G5" in ids
