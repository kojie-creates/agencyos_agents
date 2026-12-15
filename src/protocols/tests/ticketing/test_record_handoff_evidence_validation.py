"""WQ-UNI-3443: record_handoff evidence schema validation tests.

Covers the six cases enumerated in
`team/handoffs/WQ-UNI-3443_architect_design.md` §10:

 (a) well-formed engineering -> qa_tester accepted
 (b) missing required key rejected with missing_keys populated
 (c) malformed test_summary_line rejected (vitest)
 (d) distinct schema selection for product_steward -> architect
 (e) pytest framework regex routing accepted
 (f) unknown transition strict-rejected

All tests stub the backend insert so validation runs in isolation,
and assert that the insert is never called on rejection paths.
"""
from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

from tools.ticketing.client import EvidenceValidationError, TicketingClient


def _build_client() -> TicketingClient:
    client = TicketingClient("http://localhost", "fake-key")
    # Default insert stub: returns a row payload sufficient for _parse_handoff.
    client._backend = MagicMock()
    client._backend.select.return_value = []
    client._backend.insert.return_value = [{
        "id": 1,
        "wq_id": "WQ-UNI-3443",
        "from_stage": "engineering",
        "to_stage": "qa_tester",
        "from_owner": "eng",
        "to_owner": "qa",
        "packet": {},
        "created_at": "2026-05-19T00:00:00Z",
        "created_by": "test",
    }]
    # Bypass post-insert verification (tested elsewhere).
    return client


def _engineering_to_qa_evidence(**overrides):
    base = {
        "engineering_report": "team/handoffs/X_engineering_report.md",
        "files_created": ["a.py"],
        "files_modified": ["b.py"],
        "test_summary_line": "Tests  6 passed",
        "tsc_status": "n/a",
        "req_coverage": {"REQ-001": "covered"},
        "tool_uses": 12,
        "test_framework": "vitest",
        "files_touched": 3,
        "tests_run": 6,
        "qa_gate_result": "PASS",
        "verify_artifacts_result": "PASS",
        "worktree_path": ".claude/worktrees/test-worktree",
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _enforce_on():
    with patch.dict(os.environ, {"LIFECYCLE_EVIDENCE_GATE_ENFORCE": "1", "ORIN_AGENT_ID": ""}):
        yield


class TestRecordHandoffEvidenceValidation:
    def test_case_a_well_formed_engineering_to_qa_accepted(self):
        """(a) well-formed evidence packet inserts and returns Handoff."""
        client = _build_client()
        handoff = client.record_handoff(
            "WQ-UNI-3443",
            from_stage="engineering",
            to_stage="qa_tester",
            from_owner="engineering",
            to_owner="qa-tester",
            created_by="test",
            packet={"evidence": _engineering_to_qa_evidence()},
            verify=False,
        )
        assert handoff.id == 1
        assert client._backend.insert.called

    def test_case_b_missing_tool_uses_rejected(self):
        """(b) missing required key raises with missing_keys populated."""
        client = _build_client()
        evidence = _engineering_to_qa_evidence()
        del evidence["tool_uses"]
        with pytest.raises(EvidenceValidationError) as exc_info:
            client.record_handoff(
                "WQ-UNI-3443",
                from_stage="engineering",
                to_stage="qa_tester",
                packet={"evidence": evidence},
                verify=False,
            )
        assert "tool_uses" in exc_info.value.missing_keys
        assert not client._backend.insert.called

    def test_case_c_malformed_test_summary_line_rejected(self):
        """(c) test_summary_line that does not match vitest regex rejected."""
        client = _build_client()
        evidence = _engineering_to_qa_evidence(
            test_summary_line="Tests 0 failed",
            test_framework="vitest",
        )
        with pytest.raises(EvidenceValidationError) as exc_info:
            client.record_handoff(
                "WQ-UNI-3443",
                from_stage="engineering",
                to_stage="qa_tester",
                packet={"evidence": evidence},
                verify=False,
            )
        assert exc_info.value.regex_field == "test_summary_line"
        assert not client._backend.insert.called

    def test_case_d_ps_to_architect_distinct_schema(self):
        """(d) product_steward -> architect: only its own required keys checked."""
        client = _build_client()
        client._backend.insert.return_value = [{
            "id": 2,
            "wq_id": "WQ-UNI-3443",
            "from_stage": "product_steward",
            "to_stage": "architect",
            "from_owner": "ps",
            "to_owner": "architect",
            "packet": {},
            "created_at": "2026-05-19T00:00:00Z",
            "created_by": "test",
        }]
        handoff = client.record_handoff(
            "WQ-UNI-3443",
            from_stage="product_steward",
            to_stage="architect",
            packet={"evidence": {
                "handoff_doc": "team/handoffs/X_ps_routing.md",
                "routing_summary": "structural",
                "target_files": ["tools/ticketing/client.py"],
                "tool_uses": 0,
            }},
            verify=False,
        )
        assert handoff.id == 2

    def test_case_e_pytest_framework_regex_routing_accepted(self):
        """(e) pytest test_summary_line matches pytest regex."""
        client = _build_client()
        evidence = _engineering_to_qa_evidence(
            test_summary_line="========= 17 passed in 0.42s =========",
            test_framework="pytest",
        )
        handoff = client.record_handoff(
            "WQ-UNI-3443",
            from_stage="engineering",
            to_stage="qa_tester",
            packet={"evidence": evidence},
            verify=False,
        )
        assert handoff.id == 1

    def test_case_f_unknown_transition_strict_rejected(self):
        """(f) unknown (from, to) pair raises with schema_name='<unknown>'."""
        client = _build_client()
        with pytest.raises(EvidenceValidationError) as exc_info:
            client.record_handoff(
                "WQ-UNI-3443",
                from_stage="foo",
                to_stage="bar",
                packet={"evidence": {"anything": 1}},
                verify=False,
            )
        assert exc_info.value.schema_name == "<unknown>"
        assert "no schema defined" in str(exc_info.value)
        assert not client._backend.insert.called

    def test_product_steward_to_closed_schema_accepts_closure_evidence(self):
        """Product Steward can perform final closure with explicit evidence."""
        client = _build_client()
        client._backend.insert.return_value = [{
            "id": 3,
            "wq_id": "WQ-UNI-3443",
            "from_stage": "product_steward",
            "to_stage": "closed",
            "from_owner": "product_steward",
            "to_owner": "product_steward",
            "packet": {},
            "created_at": "2026-05-19T00:00:00Z",
            "created_by": "test",
        }]

        handoff = client.record_handoff(
            "WQ-UNI-3443",
            from_stage="product_steward",
            to_stage="closed",
            packet={"evidence": {
                "closure_report": "team/handoffs/X_product_steward_closure.md",
                "closure_verdict": "closed",
                "closure_state_target": "status=closed stage=closed current_owner=product_steward",
                "closure_gate_result": "[closure-gate] PASS",
                "report_contradictions_result": "Gate [report-contradictions]: PASS",
                "tool_uses": ["closure_gate", "report-contradictions"],
            }},
            verify=False,
        )

        assert handoff.id == 3

    def test_product_steward_to_closed_schema_requires_closure_state_target(self):
        """Final closure cannot omit the intended final-state target."""
        client = _build_client()

        with pytest.raises(EvidenceValidationError) as exc_info:
            client.record_handoff(
                "WQ-UNI-3443",
                from_stage="product_steward",
                to_stage="closed",
                packet={"evidence": {
                    "closure_report": "team/handoffs/X_product_steward_closure.md",
                    "closure_verdict": "closed",
                    "closure_gate_result": "[closure-gate] PASS",
                    "report_contradictions_result": "Gate [report-contradictions]: PASS",
                    "tool_uses": ["closure_gate", "report-contradictions"],
                }},
                verify=False,
            )

        assert "closure_state_target" in exc_info.value.missing_keys
        assert not client._backend.insert.called
