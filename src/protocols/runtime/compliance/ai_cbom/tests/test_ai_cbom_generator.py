"""
Tests for AI Control CBOM generation — MOCK-BR-001.

Validates:
  - generate_ai_control_cbom() document structure
  - Summary statistics (counts, gap scores, framework coverage)
  - Integration with ControlInventoryStore and CoverageMapper
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.control_inventory import (
    ControlEntry,
    ControlInventoryStore,
    ControlStatus,
)
from src.protocols.runtime.compliance.cbom_generator import (
    generate_ai_control_cbom,
    write_ai_control_cbom,
    _compute_framework_coverage,
)
from src.protocols.runtime.compliance.ai_cbom.coverage_mapper import CoverageMapper


@pytest.fixture
def store(tmp_path: str) -> ControlInventoryStore:
    """A store with a mix of controls for CBOM generation."""
    p = tmp_path / "test_ai_cbom_store.json"
    s = ControlInventoryStore(data_path=p)
    now = datetime.now(timezone.utc).isoformat()

    s.add_control(ControlEntry(
        control_id="CTRL-001",
        name="Access Control Policy",
        framework_refs=["SOC2_TSC", "HIPAA"],
        last_updated=now,
        version="1.0.0",
        status=ControlStatus.active,
        gap_score=0.0,
    ))
    s.add_control(ControlEntry(
        control_id="CTRL-002",
        name="Encryption Standard",
        framework_refs=["SOC2_TSC"],
        last_updated=now,
        version="1.0.0",
        status=ControlStatus.active,
        gap_score=0.2,
    ))
    s.add_control(ControlEntry(
        control_id="CTRL-003",
        name="Retention Policy",
        framework_refs=["HIPAA", "LGPD"],
        last_updated=now,
        version="1.0.0",
        status=ControlStatus.needs_review,
        excluded=True,
        exclusion_rationale="Awaiting legal review",
    ))
    s.add_control(ControlEntry(
        control_id="CTRL-004",
        name="Deprecated Control",
        framework_refs=["LGPD"],
        last_updated=now,
        version="0.9.0",
        status=ControlStatus.deprecated,
        gap_score=1.0,
    ))
    return s


class TestGenerateAIControlCBOM:
    """generate_ai_control_cbom() document structure."""

    def test_top_level_fields(self, store: ControlInventoryStore):
        """Document has required top-level fields."""
        doc = generate_ai_control_cbom(store)
        assert doc["bomFormat"] == "OBEXGATE-AI-CBOM"
        assert doc["specVersion"] == "1.0"
        assert isinstance(doc["version"], int)
        assert "metadata" in doc
        assert "controls" in doc
        assert "summary" in doc

    def test_metadata_structure(self, store: ControlInventoryStore):
        """Metadata has timestamp, tools, and source."""
        doc = generate_ai_control_cbom(store)
        meta = doc["metadata"]
        assert "timestamp" in meta
        assert "source" in meta
        assert meta["source"] == "control_inventory"
        assert len(meta["tools"]) >= 1
        assert meta["tools"][0]["name"] == "OBEXGATE AI CBOM Generator"

    def test_controls_list(self, store: ControlInventoryStore):
        """Controls list contains all control entries."""
        doc = generate_ai_control_cbom(store)
        assert len(doc["controls"]) == 4

    def test_control_entry_structure(self, store: ControlInventoryStore):
        """Each control has required fields."""
        doc = generate_ai_control_cbom(store)
        for entry in doc["controls"]:
            assert "control_id" in entry
            assert "name" in entry
            assert "framework_mappings" in entry
            assert "status" in entry
            assert "last_updated" in entry

    def test_summary_total_controls(self, store: ControlInventoryStore):
        """Summary total_controls matches count."""
        doc = generate_ai_control_cbom(store)
        assert doc["summary"]["total_controls"] == 4

    def test_summary_status_counts(self, store: ControlInventoryStore):
        """Summary status counts are correct."""
        doc = generate_ai_control_cbom(store)
        assert doc["summary"]["active"] == 2
        assert doc["summary"]["needs_review"] == 1
        assert doc["summary"]["deprecated"] == 1

    def test_summary_excluded_count(self, store: ControlInventoryStore):
        """Summary excluded count is correct."""
        doc = generate_ai_control_cbom(store)
        assert doc["summary"]["excluded"] == 1

    def test_summary_average_gap_score(self, store: ControlInventoryStore):
        """Summary average_gap_score is computed correctly."""
        doc = generate_ai_control_cbom(store)
        # CTRL-001: 0.0, CTRL-002: 0.2, CTRL-004: 1.0 => avg = 1.2 / 3 = 0.4
        assert doc["summary"]["average_gap_score"] == 0.4

    def test_summary_framework_coverage(self, store: ControlInventoryStore):
        """Summary has framework_coverage with per-framework stats."""
        doc = generate_ai_control_cbom(store)
        coverage = doc["summary"]["framework_coverage"]
        assert isinstance(coverage, dict)
        # At minimum SOC2_TSC, HIPAA, and LGPD should appear
        for fw_id in ("SOC2_TSC", "HIPAA", "LGPD"):
            assert fw_id in coverage
            assert "total" in coverage[fw_id]
            assert "covered" in coverage[fw_id]
            assert "coverage_pct" in coverage[fw_id]

    def test_empty_store(self, tmp_path: str):
        """Empty store produces valid document with zero counts."""
        p = tmp_path / "test_empty_ai.json"
        s = ControlInventoryStore(data_path=p)
        doc = generate_ai_control_cbom(s)
        assert doc["summary"]["total_controls"] == 0
        assert doc["summary"]["active"] == 0
        assert doc["summary"]["average_gap_score"] == 0.0
        assert doc["controls"] == []


class TestWriteAIControlCBOM:
    """write_ai_control_cbom() file output."""

    def test_writes_file(self, store: ControlInventoryStore, tmp_path: str):
        """write_ai_control_cbom() writes a JSON file."""
        output = tmp_path / "ai-cbom-test.json"
        result = write_ai_control_cbom(store, path=str(output))
        assert output.exists()
        assert result == str(output)

    def test_writes_valid_json(self, store: ControlInventoryStore, tmp_path: str):
        """Written file is valid JSON."""
        output = tmp_path / "ai-cbom-valid.json"
        write_ai_control_cbom(store, path=str(output))
        data = json.loads(output.read_text(encoding="utf-8"))
        assert data["bomFormat"] == "OBEXGATE-AI-CBOM"
        assert len(data["controls"]) == 4

    def test_writes_ai_cbom_latest_in_state_dir(self, store: ControlInventoryStore):
        """write_ai_control_cbom() writes an ai-cbom-latest.json in the state dir."""
        from src.protocols.runtime.compliance.cbom_generator import _CBOM_STATE_DIR

        output = _CBOM_STATE_DIR / "ai-cbom-copy.json"
        write_ai_control_cbom(store, path=str(output))
        latest = _CBOM_STATE_DIR / "ai-cbom-latest.json"
        assert latest.exists(), f"Expected latest copy at {latest}"
        data = json.loads(latest.read_text(encoding="utf-8"))
        assert data["bomFormat"] == "OBEXGATE-AI-CBOM"
        # Clean up
        if output.exists():
            output.unlink()
        if latest.exists():
            latest.unlink()


class TestComputeFrameworkCoverage:
    """_compute_framework_coverage() helper."""

    def test_returns_dict(self, store: ControlInventoryStore):
        """_compute_framework_coverage() returns a dict."""
        mapper = CoverageMapper(store)
        result = _compute_framework_coverage(mapper)
        assert isinstance(result, dict)

    def test_per_framework_fields(self, store: ControlInventoryStore):
        """Each framework entry has total, covered, coverage_pct."""
        mapper = CoverageMapper(store)
        result = _compute_framework_coverage(mapper)
        for fw_data in result.values():
            assert "total" in fw_data
            assert "covered" in fw_data
            assert "coverage_pct" in fw_data
