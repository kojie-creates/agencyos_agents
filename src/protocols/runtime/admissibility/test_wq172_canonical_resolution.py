"""
WQ-172 — Tests for context reference resolution in QueueIngestionGate.

Covers:
  - Valid context reference (exists on disk) -> admitted, no warnings
  - Non-existent context reference -> admitted with warning
  - No context reference in item -> admitted, no warnings
"""

from __future__ import annotations

import pytest

from .queue_ingestion_gate import QueueIngestionGate


def _make_open_item(**overrides):
    """Return a minimal valid open queue item dict, with overrides applied."""
    base = {
        "id": "WQ-TEST",
        "date": "2026-04-06",
        "status": "open",
        "priority": "P1",
        "signal": "implementation",
        "primary_owner": "engineering",
        "goal": "Test goal",
        "success_criteria": "Tests pass",
        "constraints": "None",
        "source": "Observed runtime friction",
        "admissibility_basis": "Grounded in context contract",
        "source_reference": [
            {
                "artifact_path": "context/governance/source_resolution_contract.md",
                "artifact_class": "context",
                "resolution_status": "resolved",
            }
        ],
    }
    base.update(overrides)
    return base


@pytest.fixture
def gate():
    return QueueIngestionGate()


class TestcontextReferenceResolution:
    """WQ-172: context reference resolution produces warnings, not rejections."""

    def test_valid_context_reference_no_warnings(self, gate):
        """A reference to an existing context artifact produces no warnings."""
        # context/governance/queue_admissibility_contract.md is known to exist
        item = _make_open_item(
            source="Defined in context/governance/queue_admissibility_contract.md",
        )
        result = gate.validate_parsed_item(item)
        assert result.ok is True
        assert result.status == "admitted"
        assert result.warnings == []

    def test_nonexistent_context_reference_produces_warning(self, gate):
        """A reference to a non-existent context artifact produces a warning."""
        item = _make_open_item(
            source="Authority from context/governance/does_not_exist_xyz.md",
        )
        result = gate.validate_parsed_item(item)
        assert result.ok is True, "Item must still be admitted (warning only)"
        assert result.status == "admitted"
        assert len(result.warnings) == 1
        assert "does_not_exist_xyz.md" in result.warnings[0]
        assert "unresolvable context reference" in result.warnings[0]

    def test_no_context_reference_passes_clean(self, gate):
        """An item with no context/ paths in source or admissibility_basis passes with no warnings."""
        item = _make_open_item(
            source="Observed friction during manual testing",
            admissibility_basis="Direct observation by product steward",
        )
        result = gate.validate_parsed_item(item)
        assert result.ok is True
        assert result.status == "admitted"
        assert result.warnings == []

    def test_warning_in_admissibility_basis_field(self, gate):
        """Unresolvable reference in admissibility_basis also produces a warning."""
        item = _make_open_item(
            admissibility_basis="Per context/governance/nonexistent_contract.md section 2",
        )
        result = gate.validate_parsed_item(item)
        assert result.ok is True
        assert result.status == "admitted"
        assert len(result.warnings) == 1
        assert "admissibility_basis" in result.warnings[0]

    def test_multiple_unresolvable_references(self, gate):
        """Multiple bad references produce multiple warnings."""
        item = _make_open_item(
            source="See context/governance/fake_a.md and context/governance/fake_b.md",
        )
        result = gate.validate_parsed_item(item)
        assert result.ok is True
        assert len(result.warnings) == 2

    def test_non_executable_status_skips_context_check(self, gate):
        """Draft items are skipped entirely -- no context resolution is run."""
        item = _make_open_item(
            status="draft",
            source="References context/governance/does_not_exist_xyz.md",
        )
        result = gate.validate_parsed_item(item)
        assert result.ok is True
        assert result.status == "skipped"
        assert result.warnings == []
