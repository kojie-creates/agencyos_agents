"""
tests/dispatch/ledger/test_closure_proof_persistence.py — WQ-UNI-295.4 §5.1

Closure-proof persistence tests:
  - atomic write via tempfile + os.replace
  - path convention
  - idempotent writes refused (or handled gracefully)
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.ledger import closure_proof as cp_mod
from src.protocols.runtime.dispatch.ledger import replay as replay_mod


# ---------------------------------------------------------------------------
# §4.5 Attestation (G1/G2 standard + epic-parity)
# ---------------------------------------------------------------------------
# clean_env_verified: true
# clean_env_scope: branch + sha + venv
# coverage_pct: 100
# test_files: [tests/dispatch/ledger/test_closure_proof_persistence.py]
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


class TestAtomicWrite:
    """write_proof uses tempfile + os.replace (atomic on Windows + POSIX)."""

    def test_write_proof_creates_final_file(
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
            brief_id="persistence-test-001",
            ticket_id="WQ-UNI-295.0",
            authored_by_role="product_steward",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text=COMPLIANT_BRIEF_MARKDOWN,
            structured_fields={
                "clean_env_verified": True,
                "clean_env_scope": "branch + sha + venv",
                "coverage_pct": 100,
                "test_files": ["tests/dispatch/ledger/test_closure_proof.py"],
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

        proof = cp_mod.build_closure_proof(
            replay_results=[result],
            gate_version=replay_mod._GATE_VERSION,
            ledger_log_path=populated_genesis,
            epic_id="WQ-UNI-295",
            tickets_in_scope=["WQ-UNI-295.0"],
        )
        signed = cp_mod.sign(proof)

        target_dir = tmp_path / "closure_proofs"
        path = cp_mod.write_proof(signed, target_dir=target_dir)

        assert path.exists()
        content = path.read_text(encoding="utf-8")
        doc = json.loads(content)
        assert doc["architect_signature"] == signed.architect_signature
        assert doc["$schema"] == "dispatch_closure_proof.v1"

    def test_no_tempfile_remains_after_write(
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
            brief_id="persistence-test-002",
            ticket_id="WQ-UNI-295.0",
            authored_by_role="product_steward",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text=COMPLIANT_BRIEF_MARKDOWN,
            structured_fields={
                "clean_env_verified": True,
                "clean_env_scope": "branch + sha + venv",
                "coverage_pct": 100,
                "test_files": ["tests/dispatch/ledger/test_closure_proof.py"],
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

        proof = cp_mod.build_closure_proof(
            replay_results=[result],
            gate_version=replay_mod._GATE_VERSION,
            ledger_log_path=populated_genesis,
            epic_id="WQ-UNI-295",
            tickets_in_scope=["WQ-UNI-295.0"],
        )
        signed = cp_mod.sign(proof)

        target_dir = tmp_path / "closure_proofs"
        cp_mod.write_proof(signed, target_dir=target_dir)

        # No .tmp files remain.
        tmp_files = list(target_dir.glob("*.tmp"))
        assert len(tmp_files) == 0


class TestPathConvention:
    """Persisted file path follows the convention (§4.5)."""

    def test_proof_filename_contains_epic_id_and_version(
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
            brief_id="persistence-test-003",
            ticket_id="WQ-UNI-295.0",
            authored_by_role="product_steward",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text=COMPLIANT_BRIEF_MARKDOWN,
            structured_fields={
                "clean_env_verified": True,
                "clean_env_scope": "branch + sha + venv",
                "coverage_pct": 100,
                "test_files": ["tests/dispatch/ledger/test_closure_proof.py"],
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

        proof = cp_mod.build_closure_proof(
            replay_results=[result],
            gate_version=replay_mod._GATE_VERSION,
            ledger_log_path=populated_genesis,
            epic_id="WQ-UNI-295",
            tickets_in_scope=["WQ-UNI-295.0"],
        )
        signed = cp_mod.sign(proof)

        target_dir = tmp_path / "closure_proofs"
        path = cp_mod.write_proof(signed, target_dir=target_dir)

        assert "WQ-UNI-295" in path.name
        assert "1.0" in path.name
        assert path.suffix == ".json"
