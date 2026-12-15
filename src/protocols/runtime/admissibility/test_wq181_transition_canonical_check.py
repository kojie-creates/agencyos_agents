"""Tests for WQ-181 — context reference check on validate_transition_to_open."""

from __future__ import annotations

import unittest
from pathlib import Path

from .queue_ingestion_gate import QueueIngestionGate


_RUNTIME_ROOT = Path(__file__).resolve().parents[2]


class TestTransitioncontextCheck(unittest.TestCase):
    """Verify context reference warnings fire on transition-to-open path."""

    def _make_open_item(self, source: str, admissibility_basis: str = "") -> dict:
        return {
            "id": "WQ-TEST-181",
            "date": "2026-04-07",
            "status": "open",
            "signal": "implementation",
            "primary_owner": "Engineering",
            "priority": "P1",
            "source": source,
            "admissibility_basis": admissibility_basis or source,
            "goal": "Test goal",
            "success_criteria": "Test criteria",
            "constraints": "Test constraints",
            "source_reference": [
                {
                    "artifact_path": "context/governance/test.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ],
        }

    def test_transition_with_nonexistent_ref_produces_warning(self):
        gate = QueueIngestionGate()
        item = self._make_open_item(
            source="context/governance/this_does_not_exist_wq181.md"
        )
        result = gate.validate_transition_to_open(item)
        self.assertTrue(result.ok)
        self.assertEqual(result.status, "admitted")
        self.assertTrue(len(result.warnings) > 0)
        self.assertTrue(any("this_does_not_exist_wq181" in w for w in result.warnings))

    def test_transition_with_valid_ref_no_warning(self):
        gate = QueueIngestionGate()
        # Use a context file that exists
        item = self._make_open_item(source="context/governance/admissibility_schema.md")
        result = gate.validate_transition_to_open(item)
        self.assertTrue(result.ok)
        self.assertEqual(result.status, "admitted")
        self.assertEqual(len(result.warnings), 0)

    def test_transition_without_context_ref_no_warning(self):
        gate = QueueIngestionGate()
        item = self._make_open_item(
            source="QA observation from testing — no context path here"
        )
        result = gate.validate_transition_to_open(item)
        self.assertTrue(result.ok)
        self.assertEqual(len(result.warnings), 0)

    def test_transition_warning_in_admissibility_basis(self):
        gate = QueueIngestionGate()
        item = self._make_open_item(
            source="Valid source text",
            admissibility_basis="context/governance/nonexistent_contract_wq181.md",
        )
        result = gate.validate_transition_to_open(item)
        self.assertTrue(result.ok)
        self.assertTrue(len(result.warnings) > 0)
        self.assertTrue(any("nonexistent_contract_wq181" in w for w in result.warnings))


if __name__ == "__main__":
    unittest.main()
