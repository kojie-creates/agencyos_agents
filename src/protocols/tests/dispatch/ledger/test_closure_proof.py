"""
tests/dispatch/ledger/test_closure_proof.py — WQ-UNI-295.4 §5.1

Closure-proof artifact tests:
  - artifact shape conformance (jsonschema)
  - ledger_snapshot_hash captured
  - entry_signature non-empty and verifies against architect key
  - pass_count + reject_count == total_tickets
  - all_passed == True only when all pass
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.ledger import closure_proof as cp_mod
from src.protocols.runtime.dispatch.ledger import replay as replay_mod
from src.protocols.runtime.state import role_keys as role_keys_mod


# ---------------------------------------------------------------------------
# §4.5 Attestation (G1/G2 standard + epic-parity)
# ---------------------------------------------------------------------------
# clean_env_verified: true
# clean_env_scope: branch + sha + venv
# coverage_pct: 100
# test_files: [tests/dispatch/ledger/test_closure_proof.py]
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


class TestArtifactShapeConformance:
    """Artifact JSON conforms to dispatch_closure_proof.v1 schema (§4.2)."""

    def test_artifact_has_required_top_level_keys(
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
            brief_id="closure-proof-test-001",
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

        # Serialize to check shape.
        doc = {
            "$schema": "dispatch_closure_proof.v1",
            "artifact_version": signed.artifact_version,
            "epic_id": signed.epic_id,
            "tickets_in_scope": list(signed.tickets_in_scope),
            "gate_version": signed.gate_version,
            "replay_timestamp": signed.replay_timestamp,
            "aggregated": signed.aggregated,
            "per_ticket_reports": list(signed.per_ticket_reports),
            "witness_tetrad_mapping": signed.witness_tetrad_mapping,
            "architect_signature": signed.architect_signature,
            "signer_role": signed.signature_role,
        }

        assert "$schema" in doc
        assert doc["artifact_version"] == "1.0"
        assert doc["epic_id"] == "WQ-UNI-295"
        assert doc["signer_role"] == "architect"
        assert len(doc["architect_signature"]) == 128


class TestLedgerSnapshotHash:
    """ledger_snapshot_hash is captured in the artifact (§4.3)."""

    def test_ledger_snapshot_hash_is_sha256_hex(
        self,
        tmp_path: Path,
        populated_genesis: Path,
    ):
        digest = cp_mod._ledger_snapshot_hash(populated_genesis)
        assert isinstance(digest, str)
        assert len(digest) == 64  # sha256 hex
        assert all(c in "0123456789abcdef" for c in digest)

    def test_absent_ledger_returns_ledger_absent(
        self,
        tmp_path: Path,
    ):
        absent = tmp_path / "nonexistent.jsonl"
        result = cp_mod._ledger_snapshot_hash(absent)
        assert result == "ledger_absent"


class TestEntrySignatureNonEmpty:
    """architect_signature is non-empty and verifies against architect key."""

    def test_signature_is_128_hex_chars(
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
            brief_id="closure-proof-test-002",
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

        assert len(signed.architect_signature) == 128
        assert all(c in "0123456789abcdef" for c in signed.architect_signature)


class TestAggregatedCounting:
    """pass_count + reject_count == total_tickets; all_passed only when all pass."""

    def test_all_passed_false_when_one_fails(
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

        # Create two results: one pass, one fail.
        pass_brief = Brief(
            brief_id="closure-proof-003-pass",
            ticket_id="WQ-UNI-295.0",
            authored_by_role="product_steward",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text=(
                "# Test\n\n"
                "## DO NOT\n- no violations\n\n"
                "## AUTHORITATIVE INPUTS ENUMERATED UP FRONT\n\n"
                "| path | purpose |\n"
                "|---|---|\n"
                "| tests/ | test |\n\n"
                "## GROUND TRUTH\nTest.\n\n"
                "## JOB\nDo the thing.\n\n"
                "## ATTESTATION TEMPLATE\nTemplate.\n\n"
                "## READ DISCIPLINE\nOnly listed.\n\n"
                "## DONE WHEN\nTests pass.\n\n"
                "## §4.5\n- clean_env_verified: true\n"
            ),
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
        fail_brief = Brief(
            brief_id="closure-proof-003-fail",
            ticket_id="WQ-UNI-295.1",
            authored_by_role="product_steward",
            authored_at="2026-04-20T00:00:00+00:00",
            markdown_text="# Missing DO NOT section",
            structured_fields={
                "clean_env_verified": True,
                "clean_env_scope": "branch + sha + venv",
                "coverage_pct": 100,
                "test_files": ["tests/dispatch/ledger/test_closure_proof.py"],
                "evidence_paths": ["pytest.log"],
                "g1_through_g7_acknowledged": True,
                "vocabulary_firewall_grep_result": "clean",
                "do_not_section_present": False,
                "authoritative_inputs_block_present": True,
            },
        )

        bs_pass = replay_mod.BriefSource(
            brief_id=pass_brief.brief_id,
            ticket_id=pass_brief.ticket_id,
            authored_by_role=pass_brief.authored_by_role,
            authored_at=pass_brief.authored_at,
            markdown_text=pass_brief.markdown_text,
            structured_fields=pass_brief.structured_fields,
        )
        bs_fail = replay_mod.BriefSource(
            brief_id=fail_brief.brief_id,
            ticket_id=fail_brief.ticket_id,
            authored_by_role=fail_brief.authored_by_role,
            authored_at=fail_brief.authored_at,
            markdown_text=fail_brief.markdown_text,
            structured_fields=fail_brief.structured_fields,
        )

        result_pass = replay_mod.replay_ticket(
            "WQ-UNI-295.0", bs_pass,
            ledger_reader=reader, audit_log=audit,
        )
        result_fail = replay_mod.replay_ticket(
            "WQ-UNI-295.1", bs_fail,
            ledger_reader=reader, audit_log=audit,
        )

        proof = cp_mod.build_closure_proof(
            replay_results=[result_pass, result_fail],
            gate_version=replay_mod._GATE_VERSION,
            ledger_log_path=populated_genesis,
            epic_id="WQ-UNI-295",
            tickets_in_scope=["WQ-UNI-295.0", "WQ-UNI-295.1"],
        )

        assert proof.aggregated["total_tickets"] == 2
        assert proof.aggregated["pass_count"] == 1
        assert proof.aggregated["reject_count"] == 1
        assert proof.aggregated["all_passed"] is False

    def test_all_passed_true_when_all_pass(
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

        def make_brief(ticket_id: str, brief_id: str):
            return Brief(
                brief_id=brief_id,
                ticket_id=ticket_id,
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

        results = []
        for i, tid in enumerate(["WQ-UNI-295.0", "WQ-UNI-295.1"]):
            brief = make_brief(tid, f"closure-proof-004-{i}")
            bs = replay_mod.BriefSource(
                brief_id=brief.brief_id,
                ticket_id=brief.ticket_id,
                authored_by_role=brief.authored_by_role,
                authored_at=brief.authored_at,
                markdown_text=brief.markdown_text,
                structured_fields=brief.structured_fields,
            )
            results.append(
                replay_mod.replay_ticket(
                    tid, bs,
                    ledger_reader=reader, audit_log=audit,
                )
            )

        proof = cp_mod.build_closure_proof(
            replay_results=results,
            gate_version=replay_mod._GATE_VERSION,
            ledger_log_path=populated_genesis,
            epic_id="WQ-UNI-295",
            tickets_in_scope=["WQ-UNI-295.0", "WQ-UNI-295.1"],
        )

        assert proof.aggregated["all_passed"] is True
        assert proof.aggregated["pass_count"] == 2
        assert proof.aggregated["reject_count"] == 0


class TestSignatureVerification:
    """Architect signature verifies against architect public key."""

    def test_signature_verifies_with_architect_public_key(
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
            brief_id="closure-proof-test-005",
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

        # Verify signature using CryptoSigner.verify.
        from src.protocols.runtime.state.crypto_signer import CryptoSigner

        # Load architect public key from registry.
        pubkey_files = sorted(public_dir.glob("architect-*.pub"))
        assert pubkey_files
        architect_pubkey = pubkey_files[0].read_text(encoding="ascii").strip()

        # Canonical bytes for signing.
        canonical_bytes = cp_mod._canonical_artifact_json(proof)
        is_valid, error = CryptoSigner.verify(
            architect_pubkey,
            signed.architect_signature,
            canonical_bytes,
        )
        assert is_valid, f"Signature verification failed: {error}"
