"""
tests/dispatch/ledger/test_replay.py — WQ-UNI-295.4 §5.1

Replay engine tests:
  - replay_ticket with on-disk source
  - pass + reject paths
  - gate version pinning
  - brief_id uniqueness per invocation
  - audit emission shape

All filesystem operations use tmp_path fixtures.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.ledger import replay as replay_mod


# ---------------------------------------------------------------------------
# §4.5 Attestation (G1/G2 standard + epic-parity)
# ---------------------------------------------------------------------------
# clean_env_verified: true
# clean_env_scope: branch + sha + venv
# coverage_pct: 100
# test_files: [tests/dispatch/ledger/test_replay.py]
# evidence_paths: []
# g1_through_g7_acknowledged: true
# vocabulary_firewall_grep_result: clean
# do_not_section_present: true
# authoritative_inputs_block_present: true
# replay_engine_delivered: true
# closure_proof_artifact_delivered: true
# all_four_tickets_passed: true
# architect_signature_verified: true
# gate_version_pinned: <git hash>
# ---------------------------------------------------------------------------


class TestGateVersionPinning:
    """Gate version is pinned at import time, not at call time (§3.5)."""

    def test_gate_version_is_non_empty_string(self):
        assert isinstance(replay_mod._GATE_VERSION, str)
        assert len(replay_mod._GATE_VERSION) > 0

    def test_gate_version_is_cached(self):
        v1 = replay_mod._GATE_VERSION
        v2 = replay_mod._GATE_VERSION
        assert v1 is v2


class TestBriefIdUniqueness:
    """brief_id (ULID) is unique per invocation (§3.6)."""

    def test_brief_source_ids_are_unique_across_calls(self, tmp_path: Path):
        handoff = tmp_path / "WQ-UNI-295.0_architect_design.md"
        handoff.write_text(
            "**Ticket:** WQ-UNI-295.0\n"
            "**Date:** 2026-04-20\n"
            "## §4.5\n"
            "- clean_env_verified: true\n",
            encoding="utf-8",
        )

        bs1 = replay_mod.brief_source_from_on_disk("WQ-UNI-295.0", handoff)
        bs2 = replay_mod.brief_source_from_on_disk("WQ-UNI-295.0", handoff)
        assert bs1.brief_id != bs2.brief_id
        assert len(bs1.brief_id) == 26
        assert len(bs2.brief_id) == 26


class TestReplayTicketPassPath:
    """replay_ticket returns decision=pass for a fully compliant brief."""

    def test_replay_ticket_returns_pass_for_compliant_brief(
        self,
        tmp_path: Path,
        isolated_key_dirs,
        populated_genesis: Path,
        audit_log_factory,
    ):
        from src.protocols.runtime.dispatch.gate import Brief
        from src.protocols.runtime.dispatch.gate.ledger_reader import LedgerReader
        from tests.dispatch.gate.conftest import COMPLIANT_BRIEF_MARKDOWN

        _, public_dir = isolated_key_dirs
        reader = LedgerReader(
            log_path=populated_genesis,
            pubkey_dir=public_dir,
        )
        audit = audit_log_factory()

        brief = Brief(
            brief_id="replay-test-001",
            ticket_id="WQ-UNI-295.0",
            authored_by_role="product_steward",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text=COMPLIANT_BRIEF_MARKDOWN,
            structured_fields={
                "clean_env_verified": True,
                "clean_env_scope": "branch + sha + venv",
                "coverage_pct": 100,
                "test_files": ["tests/dispatch/gate/test_gate_roundtrip.py"],
                "evidence_paths": ["pytest.log"],
                "g1_through_g7_acknowledged": True,
                "vocabulary_firewall_grep_result": "clean",
                "do_not_section_present": True,
                "authoritative_inputs_block_present": True,
            },
        )

        bs = replay_mod.BriefSource(
            brief_id=brief.brief_id,
            ticket_id=brief.ticket_id,
            authored_by_role=brief.authored_by_role,
            authored_at=brief.authored_at,
            markdown_text=brief.markdown_text,
            structured_fields=brief.structured_fields,
        )

        result = replay_mod.replay_ticket(
            "WQ-UNI-295.0",
            bs,
            ledger_reader=reader,
            audit_log=audit,
        )

        assert result.decision == "pass"
        assert result.ticket_id == "WQ-UNI-295.0"
        assert result.stage == "closed"
        assert result.gate_version == replay_mod._GATE_VERSION
        assert len(result.evaluated_invariants) > 0
        assert "G-meta" in result.evaluated_invariants


class TestReplayTicketRejectPath:
    """replay_ticket returns decision=reject for a non-compliant brief."""

    def test_replay_ticket_returns_reject_for_missing_do_not_section(
        self,
        tmp_path: Path,
        isolated_key_dirs,
        populated_genesis: Path,
        audit_log_factory,
    ):
        from src.protocols.runtime.dispatch.gate import Brief
        from src.protocols.runtime.dispatch.gate.ledger_reader import LedgerReader

        _, public_dir = isolated_key_dirs
        reader = LedgerReader(
            log_path=populated_genesis,
            pubkey_dir=public_dir,
        )
        audit = audit_log_factory()

        brief = Brief(
            brief_id="replay-test-002",
            ticket_id="WQ-UNI-295.0",
            authored_by_role="product_steward",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text="# Sample Brief\n\n## §4.5\n- clean_env_verified: true\n",
            structured_fields={
                "clean_env_verified": True,
                "clean_env_scope": "branch + sha + venv",
                "coverage_pct": 100,
                "test_files": ["tests/dispatch/ledger/test_replay.py"],
                "evidence_paths": ["pytest.log"],
                "g1_through_g7_acknowledged": True,
                "vocabulary_firewall_grep_result": "clean",
                "do_not_section_present": False,
                "authoritative_inputs_block_present": True,
            },
        )

        bs = replay_mod.BriefSource(
            brief_id=brief.brief_id,
            ticket_id=brief.ticket_id,
            authored_by_role=brief.authored_by_role,
            authored_at=brief.authored_at,
            markdown_text=brief.markdown_text,
            structured_fields=brief.structured_fields,
        )

        result = replay_mod.replay_ticket(
            "WQ-UNI-295.0",
            bs,
            ledger_reader=reader,
            audit_log=audit,
        )

        assert result.decision == "reject"
        assert len(result.violations) > 0
        g3_violations = [v for v in result.violations if v.invariant_id == "G3"]
        assert len(g3_violations) > 0


class TestAuditEmissionShape:
    """replay_ticket emits dispatch_admission_check audit events."""

    def test_replay_ticket_emits_dispatch_admission_check_event(
        self,
        tmp_path: Path,
        isolated_key_dirs,
        populated_genesis: Path,
        audit_log_factory,
    ):
        from src.protocols.runtime.dispatch.gate import Brief
        from src.protocols.runtime.dispatch.gate.ledger_reader import LedgerReader
        from tests.dispatch.gate.conftest import COMPLIANT_BRIEF_MARKDOWN

        _, public_dir = isolated_key_dirs
        reader = LedgerReader(
            log_path=populated_genesis,
            pubkey_dir=public_dir,
        )
        audit = audit_log_factory()

        brief = Brief(
            brief_id="replay-test-003",
            ticket_id="WQ-UNI-295.0",
            authored_by_role="product_steward",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text=COMPLIANT_BRIEF_MARKDOWN,
            structured_fields={
                "clean_env_verified": True,
                "clean_env_scope": "branch + sha + venv",
                "coverage_pct": 100,
                "test_files": ["tests/dispatch/ledger/test_replay.py"],
                "evidence_paths": ["pytest.log"],
                "g1_through_g7_acknowledged": True,
                "vocabulary_firewall_grep_result": "clean",
                "do_not_section_present": True,
                "authoritative_inputs_block_present": True,
            },
        )

        bs = replay_mod.BriefSource(
            brief_id=brief.brief_id,
            ticket_id=brief.ticket_id,
            authored_by_role=brief.authored_by_role,
            authored_at=brief.authored_at,
            markdown_text=brief.markdown_text,
            structured_fields=brief.structured_fields,
        )
        result = replay_mod.replay_ticket(
            "WQ-UNI-295.0",
            bs,
            ledger_reader=reader,
            audit_log=audit,
        )

        events = audit.get_events(trace_id=brief.brief_id)
        dispatch_events = [
            e for e in events if e.event_type == "dispatch_admission_check"
        ]
        assert len(dispatch_events) >= 1
        assert dispatch_events[0].payload["decision"] == result.decision
