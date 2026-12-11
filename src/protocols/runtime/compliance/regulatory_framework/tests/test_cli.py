# WQ-UNI-3545
"""Tests for CLI — argument parsing, JSON loading, integration."""

from __future__ import annotations

import json
import os
import sys
import tempfile

import pytest

from src.protocols.runtime.compliance.regulatory_framework import cli as cli_module
from src.protocols.runtime.compliance.regulatory_framework.ingestion import IngestionEngine
from src.protocols.runtime.compliance.regulatory_framework.mapping import MappingEngine
from src.protocols.runtime.compliance.regulatory_framework.schema import FrameworkDefinition
from src.protocols.runtime.compliance.regulatory_framework.staleness import StalenessDetector


# ---------------------------------------------------------------------------
# Fixture: reset CLI module-level engines between tests
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_engines(monkeypatch):
    """Reset the CLI's module-level engines before each test for isolation."""
    ingestion = IngestionEngine()
    mapping = MappingEngine()
    detector = StalenessDetector(ingestion, mapping)
    monkeypatch.setattr(cli_module, "_ingestion", ingestion)
    monkeypatch.setattr(cli_module, "_mapping", mapping)
    monkeypatch.setattr(cli_module, "_detector", detector)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mk_ingest_json(fw_id: str = "EU_AI_ACT", ver_id: str = "V1") -> dict:
    return {
        "framework": {
            "framework_id": fw_id,
            "name": "EU AI Act",
            "jurisdiction": "EU",
            "authority": "European Commission",
            "description": "Risk-based AI regulation",
        },
        "version": {
            "version_id": ver_id,
            "version_label": "Regulation (EU) 2024/1689",
            "published_date": "2024-06-12T00:00:00Z",
            "effective_date": "2024-08-01T00:00:00Z",
            "change_summary": "Initial ingestion",
            "source_ref": "https://example.com",
            "controls": [
                {
                    "control_id": f"{ver_id}_Art5",
                    "framework_id": fw_id,
                    "version_id": ver_id,
                    "control_ref": "Article 5",
                    "title": "Prohibited AI Practices",
                    "description": "Certain practices are prohibited",
                    "category": "prohibited_practice",
                }
            ],
        },
    }


def _mk_map_json(fw_id: str = "EU_AI_ACT", ver_id: str = "V1") -> dict:
    return {
        "mappings": [
            {
                "mapping_id": "MAP_1",
                "framework_id": fw_id,
                "version_id": ver_id,
                "control_id": f"{ver_id}_Art5",
                "internal_rule_id": "prohibited_practices_gate",
                "mapping_type": "direct",
                "rationale": "Direct 1:1",
                "mapped_by": "human:kojie",
                "staleness": "current",
            }
        ]
    }


def _run_cli(monkeypatch, *args: str):
    """Run cli_module.main() with monkeypatched argv."""
    monkeypatch.setattr(sys, "argv", ["cli"] + list(args))
    cli_module.main()


# ---------------------------------------------------------------------------
# Ingest command tests
# ---------------------------------------------------------------------------


class TestCLIIngest:
    def test_ingest_valid_json(self, monkeypatch):
        data = _mk_ingest_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data, f)
            tmp_path = f.name

        try:
            _run_cli(monkeypatch, "ingest", tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_ingest_file_not_found(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "ingest", "/nonexistent/file.json"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1

    def test_ingest_invalid_json(self, monkeypatch):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            f.write("not json {{{")
            tmp_path = f.name

        try:
            monkeypatch.setattr(sys, "argv", ["cli", "ingest", tmp_path])
            with pytest.raises(SystemExit) as exc_info:
                cli_module.main()
            assert exc_info.value.code == 1
        finally:
            os.unlink(tmp_path)

    def test_ingest_missing_framework_key(self, monkeypatch):
        data = {
            "version": {
                "version_id": "V1",
                "controls": [],
            }
        }
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data, f)
            tmp_path = f.name

        try:
            monkeypatch.setattr(sys, "argv", ["cli", "ingest", tmp_path])
            with pytest.raises(SystemExit) as exc_info:
                cli_module.main()
            assert exc_info.value.code == 1
        finally:
            os.unlink(tmp_path)

    def test_ingest_no_args(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "ingest"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1


# ---------------------------------------------------------------------------
# Map command tests
# ---------------------------------------------------------------------------


class TestCLIMap:
    def test_map_valid_json(self, monkeypatch):
        # First ingest a framework so the mapping has something to reference
        ingest_data = _mk_ingest_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(ingest_data, f)
            ingest_path = f.name

        map_data = _mk_map_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(map_data, f)
            map_path = f.name

        try:
            _run_cli(monkeypatch, "ingest", ingest_path)
            _run_cli(monkeypatch, "map", map_path)
        finally:
            os.unlink(ingest_path)
            os.unlink(map_path)

    def test_map_file_not_found(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "map", "/nonexistent/file.json"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1

    def test_map_invalid_json(self, monkeypatch):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            f.write("not json {{{")
            tmp_path = f.name
        try:
            monkeypatch.setattr(sys, "argv", ["cli", "map", tmp_path])
            with pytest.raises(SystemExit) as exc_info:
                cli_module.main()
            assert exc_info.value.code == 1
        finally:
            os.unlink(tmp_path)

    def test_map_missing_mappings_key(self, monkeypatch):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump({"mappings": "not_a_list"}, f)
            tmp_path = f.name
        try:
            monkeypatch.setattr(sys, "argv", ["cli", "map", tmp_path])
            with pytest.raises(SystemExit) as exc_info:
                cli_module.main()
            assert exc_info.value.code == 1
        finally:
            os.unlink(tmp_path)

    def test_map_duplicate_mapping(self, monkeypatch):
        # Ingest framework, create first mapping, then try duplicate
        ingest_data = _mk_ingest_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(ingest_data, f)
            ingest_path = f.name
        map_data = _mk_map_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(map_data, f)
            map_path = f.name
        try:
            _run_cli(monkeypatch, "ingest", ingest_path)
            _run_cli(monkeypatch, "map", map_path)
            # Second map with same data → duplicate
            monkeypatch.setattr(sys, "argv", ["cli", "map", map_path])
            with pytest.raises(SystemExit) as exc_info:
                cli_module.main()
            assert exc_info.value.code == 1
        finally:
            os.unlink(ingest_path)
            os.unlink(map_path)

    def test_map_no_args(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "map"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1


# ---------------------------------------------------------------------------
# List command tests
# ---------------------------------------------------------------------------


class TestCLIList:
    def test_list_empty(self, monkeypatch):
        _run_cli(monkeypatch, "list")
        # Should print "No frameworks registered." and not raise

    def test_list_after_ingest(self, monkeypatch):
        data = _mk_ingest_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data, f)
            tmp_path = f.name

        try:
            _run_cli(monkeypatch, "ingest", tmp_path)
            _run_cli(monkeypatch, "list")
        finally:
            os.unlink(tmp_path)

    def test_list_framework_no_versions(self, monkeypatch):
        """Register a framework via CLI but with no versions — tests the
        KeyError catch path in _cmd_list."""
        # Manually register a framework without ingesting versions
        fw_data = {
            "framework_id": "NO_VER_FW",
            "name": "No Version Framework",
            "jurisdiction": "XX",
            "authority": "Test",
            "description": "desc",
        }
        # Use ingest to register (the framework part)
        full_data = {
            "framework": fw_data,
            "version": None,  # will trigger error, but framework is registered
        }
        # Actually, register directly via the engine
        cli_module._ingestion.register_framework(
            cli_module.FrameworkDefinition(
                framework_id="NO_VER_FW",
                name="No Version Framework",
                jurisdiction="XX",
                authority="Test",
                description="desc",
                created_at="2024-01-01T00:00:00Z",
                updated_at="2024-01-01T00:00:00Z",
            )
        )
        _run_cli(monkeypatch, "list")


# ---------------------------------------------------------------------------
# List-versions command tests
# ---------------------------------------------------------------------------


class TestCLIListVersions:
    def test_list_versions(self, monkeypatch):
        data = _mk_ingest_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data, f)
            tmp_path = f.name

        try:
            _run_cli(monkeypatch, "ingest", tmp_path)
            _run_cli(monkeypatch, "list-versions", "EU_AI_ACT")
        finally:
            os.unlink(tmp_path)

    def test_list_versions_missing_framework(self, monkeypatch):
        # list_versions returns empty for unregistered frameworks
        # (no SystemExit — just prints "No versions")
        _run_cli(monkeypatch, "list-versions", "NONEXISTENT")

    def test_list_versions_no_args(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "list-versions"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1


# ---------------------------------------------------------------------------
# Diff command tests
# ---------------------------------------------------------------------------


class TestCLIDiff:
    def test_diff_two_versions(self, monkeypatch):
        data_v1 = _mk_ingest_json(ver_id="V1")
        data_v2 = _mk_ingest_json(ver_id="V2")
        data_v2["version"]["controls"][0]["control_id"] = "V2_Art5"
        data_v2["version"]["controls"][0]["version_id"] = "V2"
        data_v2["version"]["controls"].append(
            {
                "control_id": "V2_Art6",
                "framework_id": "EU_AI_ACT",
                "version_id": "V2",
                "control_ref": "Article 6",
                "title": "High-Risk Classification",
                "description": "Classification rules",
                "category": "risk_management",
            }
        )

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data_v1, f)
            path_v1 = f.name
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data_v2, f)
            path_v2 = f.name

        try:
            _run_cli(monkeypatch, "ingest", path_v1)
            _run_cli(monkeypatch, "ingest", path_v2)
            _run_cli(monkeypatch, "diff", "V1", "V2")
        finally:
            os.unlink(path_v1)
            os.unlink(path_v2)

    def test_diff_unknown_version(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "diff", "UNKNOWN_V1", "UNKNOWN_V2"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1

    def test_diff_no_args(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "diff"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1

    def test_diff_one_arg(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "diff", "only_one"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1

    def test_diff_modified_controls(self, monkeypatch):
        """Diff with modified control (changed description) exercises
        the controls_modified print branch.  Keep same control_id so
        the diff engine detects a modification, not add+remove."""
        data_v1 = _mk_ingest_json(ver_id="V1")
        data_v2 = _mk_ingest_json(ver_id="V2")
        # Force same control_id in both versions (override the ver_id prefix)
        data_v1["version"]["controls"][0]["control_id"] = "SHARED_Art5"
        data_v1["version"]["controls"][0]["version_id"] = "V1"
        data_v2["version"]["controls"][0]["control_id"] = "SHARED_Art5"
        data_v2["version"]["controls"][0]["version_id"] = "V2"
        data_v2["version"]["controls"][0]["framework_id"] = "EU_AI_ACT"
        data_v2["version"]["controls"][0]["description"] = "CHANGED DESCRIPTION"

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data_v1, f)
            path_v1 = f.name
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data_v2, f)
            path_v2 = f.name

        try:
            _run_cli(monkeypatch, "ingest", path_v1)
            _run_cli(monkeypatch, "ingest", path_v2)
            _run_cli(monkeypatch, "diff", "V1", "V2")
        finally:
            os.unlink(path_v1)
            os.unlink(path_v2)


# ---------------------------------------------------------------------------
# Staleness command tests
# ---------------------------------------------------------------------------


class TestCLIStaleness:
    def test_staleness_empty(self, monkeypatch):
        _run_cli(monkeypatch, "staleness")
        # Should run and report no stale mappings

    def test_staleness_after_ingest_and_map(self, monkeypatch):
        data = _mk_ingest_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data, f)
            ingest_path = f.name

        map_data = _mk_map_json()
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(map_data, f)
            map_path = f.name

        try:
            _run_cli(monkeypatch, "ingest", ingest_path)
            _run_cli(monkeypatch, "map", map_path)
            _run_cli(monkeypatch, "staleness")
        finally:
            os.unlink(ingest_path)
            os.unlink(map_path)

    def test_staleness_with_stale_mappings(self, monkeypatch):
        """Ingest v1 → map → ingest v2 → staleness should report stale."""
        data_v1 = _mk_ingest_json(ver_id="V1")
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data_v1, f)
            path_v1 = f.name

        data_v2 = _mk_ingest_json(ver_id="V2")
        data_v2["version"]["controls"][0]["control_id"] = "V2_Art5"
        data_v2["version"]["controls"][0]["version_id"] = "V2"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data_v2, f)
            path_v2 = f.name

        map_data = _mk_map_json(ver_id="V1")
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(map_data, f)
            map_path = f.name

        try:
            _run_cli(monkeypatch, "ingest", path_v1)
            _run_cli(monkeypatch, "map", map_path)
            _run_cli(monkeypatch, "ingest", path_v2)
            _run_cli(monkeypatch, "staleness")
        finally:
            os.unlink(path_v1)
            os.unlink(path_v2)
            os.unlink(map_path)


# ---------------------------------------------------------------------------
# Help / unknown command tests
# ---------------------------------------------------------------------------


class TestCLIHelp:
    def test_no_args_prints_doc(self, monkeypatch):
        with pytest.raises(SystemExit) as exc_info:
            _run_cli(monkeypatch)
        assert exc_info.value.code == 0

    def test_help_flag(self, monkeypatch):
        _run_cli(monkeypatch, "--help")

    def test_h_flag(self, monkeypatch):
        _run_cli(monkeypatch, "-h")

    def test_help_command(self, monkeypatch):
        _run_cli(monkeypatch, "help")

    def test_unknown_command(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["cli", "unknown_cmd"])
        with pytest.raises(SystemExit) as exc_info:
            cli_module.main()
        assert exc_info.value.code == 1
