"""
WQ-128 — Test Queue Ingestion Gate

Validates that no inadmissible work item can enter work_queue.md through
parsing, normalization, rehydration, or status transition paths.

Tests confirm:
  - Malformed or partial records are quarantined before reaching selection.
  - open items are admissible at every ingestion path.
  - Speculative source language is rejected.
  - Non-executable statuses (draft/closed/speculative/blocked) are skipped, not violated.
  - Unknown statuses are quarantined.
  - Normalization cannot coerce invalid input into valid open items.
  - validate_queue_batch covers all items in a batch.
"""

import pytest
from .queue_ingestion_gate import QueueIngestionGate, IngestionResult, INGESTION_PATHS


class TestQueueIngestionGateAdmittedItems:
    """Items that must be admitted."""

    def setup_method(self):
        self.gate = QueueIngestionGate()

    def _valid_open_item(self):
        return {
            "id": "WQ-999",
            "source": "observed runtime friction in session 14",
            "admissibility_basis": "blocking issue confirmed in three separate runs",
            "date": "2026-04-05",
            "priority": "P1",
            "signal": "implementation",
            "primary_owner": "Engineering",
            "goal": "implement existence gating",
            "success_criteria": ["all constructors fail on missing fields"],
            "constraints": ["do not auto-fill missing fields"],
            "status": "open",
            "source_reference": [
                {
                    "artifact_path": "context/governance/formation_admissibility_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ],
        }

    def test_valid_open_item_admitted_parse(self):
        result = self.gate.validate_parsed_item(self._valid_open_item())
        assert result.ok is True
        assert result.status == "admitted"
        assert result.item_id == "WQ-999"

    def test_valid_open_item_admitted_rehydration(self):
        result = self.gate.validate_rehydrated_item(self._valid_open_item())
        assert result.ok is True
        assert result.status == "admitted"

    def test_valid_open_item_admitted_normalization(self):
        result = self.gate.validate_normalized_item(self._valid_open_item())
        assert result.ok is True
        assert result.status == "admitted"

    def test_valid_in_progress_item_admitted(self):
        item = self._valid_open_item()
        item["status"] = "in_progress"
        result = self.gate.validate_parsed_item(item)
        assert result.ok is True
        assert result.status == "admitted"

    def test_transition_to_open_admitted(self):
        item = self._valid_open_item()
        item["status"] = "draft"
        result = self.gate.validate_transition_to_open(item)
        assert result.ok is True
        assert result.status == "admitted"


class TestQueueIngestionGateSkippedItems:
    """Non-executable statuses must be skipped, not quarantined."""

    def setup_method(self):
        self.gate = QueueIngestionGate()

    def test_draft_item_skipped(self):
        result = self.gate.validate_parsed_item({"id": "WQ-001", "status": "draft"})
        assert result.ok is True
        assert result.status == "skipped"

    def test_closed_item_skipped(self):
        result = self.gate.validate_parsed_item({"id": "WQ-001", "status": "closed"})
        assert result.ok is True
        assert result.status == "skipped"

    def test_speculative_item_skipped(self):
        result = self.gate.validate_parsed_item(
            {"id": "WQ-001", "status": "speculative"}
        )
        assert result.ok is True
        assert result.status == "skipped"

    def test_blocked_item_skipped(self):
        result = self.gate.validate_parsed_item({"id": "WQ-001", "status": "blocked"})
        assert result.ok is True
        assert result.status == "skipped"


class TestQueueIngestionGateQuarantinedItems:
    """Inadmissible open items must be quarantined."""

    def setup_method(self):
        self.gate = QueueIngestionGate()

    def _valid_open_item(self):
        return {
            "id": "WQ-999",
            "source": "observed runtime friction in session 14",
            "admissibility_basis": "blocking issue confirmed in three separate runs",
            "date": "2026-04-05",
            "priority": "P1",
            "signal": "implementation",
            "primary_owner": "Engineering",
            "goal": "implement existence gating",
            "success_criteria": ["all constructors fail on missing fields"],
            "constraints": ["do not auto-fill missing fields"],
            "status": "open",
        }

    def test_missing_source_quarantined(self):
        item = self._valid_open_item()
        del item["source"]
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_missing_admissibility_basis_quarantined(self):
        item = self._valid_open_item()
        del item["admissibility_basis"]
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_missing_goal_quarantined(self):
        item = self._valid_open_item()
        del item["goal"]
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_missing_success_criteria_quarantined(self):
        item = self._valid_open_item()
        del item["success_criteria"]
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_missing_constraints_quarantined(self):
        item = self._valid_open_item()
        del item["constraints"]
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_invalid_signal_quarantined(self):
        item = self._valid_open_item()
        item["signal"] = "made_up_signal"
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_empty_source_string_quarantined(self):
        item = self._valid_open_item()
        item["source"] = ""
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_empty_success_criteria_list_quarantined(self):
        item = self._valid_open_item()
        item["success_criteria"] = []
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_not_a_dict_quarantined(self):
        result = self.gate.validate_parsed_item("not a dict")
        assert result.ok is False
        assert result.status == "quarantined"

    def test_unknown_status_quarantined(self):
        item = self._valid_open_item()
        item["status"] = "pending_review"
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"


class TestQueueIngestionGateSpeculativeSource:
    """Speculative source language must be quarantined."""

    def setup_method(self):
        self.gate = QueueIngestionGate()

    def _valid_open_item(self):
        return {
            "id": "WQ-999",
            "source": "observed runtime friction in session 14",
            "admissibility_basis": "blocking issue confirmed",
            "date": "2026-04-05",
            "priority": "P1",
            "signal": "implementation",
            "primary_owner": "Engineering",
            "goal": "implement gating",
            "success_criteria": ["gate rejects missing fields"],
            "constraints": ["no auto-fill"],
            "status": "open",
            "source_reference": [
                {
                    "artifact_path": "context/governance/formation_admissibility_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ],
        }

    def test_speculative_source_quarantined(self):
        item = self._valid_open_item()
        item["source"] = "speculative reasoning about future gaps"
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"
        assert result.failure_type == "MISSING_SOURCE_GROUNDING"

    def test_inferred_source_quarantined(self):
        item = self._valid_open_item()
        item["source"] = "inferred from patterns in session logs"
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"

    def test_derived_from_wiki_source_quarantined(self):
        item = self._valid_open_item()
        item["source"] = "derived from wiki summary of prior work"
        result = self.gate.validate_parsed_item(item)
        assert result.ok is False
        assert result.status == "quarantined"


class TestQueueIngestionGateTransition:
    """Transition-to-open gate must block draft items missing required fields."""

    def setup_method(self):
        self.gate = QueueIngestionGate()

    def test_draft_missing_goal_cannot_transition(self):
        item = {
            "id": "WQ-999",
            "status": "draft",
            "source": "observed runtime friction",
            "admissibility_basis": "confirmed blocking issue",
            "date": "2026-04-05",
            "priority": "P1",
            "signal": "implementation",
            "primary_owner": "Engineering",
            # goal missing
            "success_criteria": ["gate rejects"],
            "constraints": ["no auto-fill"],
        }
        result = self.gate.validate_transition_to_open(item)
        assert result.ok is False
        assert result.status == "quarantined"
        assert "goal" in result.missing_fields

    def test_draft_with_all_fields_can_transition(self):
        item = {
            "id": "WQ-999",
            "status": "draft",
            "source": "observed runtime friction in session 14",
            "admissibility_basis": "confirmed blocking issue",
            "date": "2026-04-05",
            "priority": "P1",
            "signal": "implementation",
            "primary_owner": "Engineering",
            "goal": "implement gating",
            "success_criteria": ["gate rejects missing fields"],
            "constraints": ["no auto-fill"],
            "source_reference": [
                {
                    "artifact_path": "context/governance/formation_admissibility_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ],
        }
        result = self.gate.validate_transition_to_open(item)
        assert result.ok is True
        assert result.status == "admitted"

    def test_transition_not_a_dict_quarantined(self):
        result = self.gate.validate_transition_to_open("not a dict")
        assert result.ok is False
        assert result.status == "quarantined"


class TestQueueIngestionGateBatch:
    """Batch validation must handle all items correctly."""

    def setup_method(self):
        self.gate = QueueIngestionGate()

    def _valid_item(self, item_id="WQ-001"):
        return {
            "id": item_id,
            "source": "observed runtime friction in session 14",
            "admissibility_basis": "confirmed blocking issue",
            "date": "2026-04-05",
            "priority": "P1",
            "signal": "implementation",
            "primary_owner": "Engineering",
            "goal": "implement gating",
            "success_criteria": ["gate rejects missing fields"],
            "constraints": ["no auto-fill"],
            "status": "open",
            "source_reference": [
                {
                    "artifact_path": "context/governance/formation_admissibility_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ],
        }

    def test_batch_all_valid(self):
        items = [self._valid_item("WQ-001"), self._valid_item("WQ-002")]
        results = self.gate.validate_queue_batch(items)
        assert len(results) == 2
        assert all(r.ok for r in results)

    def test_batch_mixed_valid_and_invalid(self):
        valid = self._valid_item("WQ-001")
        invalid = {"id": "WQ-002", "status": "open"}  # missing most fields
        results = self.gate.validate_queue_batch([valid, invalid])
        assert results[0].ok is True
        assert results[1].ok is False
        assert results[1].status == "quarantined"

    def test_batch_with_draft_skipped(self):
        draft = {"id": "WQ-003", "status": "draft"}
        results = self.gate.validate_queue_batch([self._valid_item(), draft])
        assert results[0].ok is True
        assert results[1].ok is True
        assert results[1].status == "skipped"

    def test_batch_empty_list(self):
        results = self.gate.validate_queue_batch([])
        assert results == []

    def test_batch_preserves_item_order(self):
        items = [self._valid_item(f"WQ-{i:03d}") for i in range(5)]
        results = self.gate.validate_queue_batch(items)
        assert [r.item_id for r in results] == [f"WQ-{i:03d}" for i in range(5)]


class TestIngestionClosureReport:
    """Verify ingestion closure report enumerates all paths."""

    def test_closure_report_has_required_paths(self):
        paths = {p["path"] for p in INGESTION_PATHS}
        required = {
            "direct_construction",
            "markdown_parse",
            "rehydration",
            "status_transition_to_open",
            "normalization",
            "manual_append",
        }
        assert required.issubset(paths), f"Missing paths: {required - paths}"

    def test_all_paths_have_enforcement_status(self):
        for path_def in INGESTION_PATHS:
            assert "enforcement_status" in path_def
            assert path_def["enforcement_status"]

    def test_all_paths_have_enforced_by(self):
        for path_def in INGESTION_PATHS:
            assert "enforced_by" in path_def
            assert path_def["enforced_by"]


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
