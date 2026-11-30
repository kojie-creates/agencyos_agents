"""Tests for tools/ci_cbom_check.py — WQ-UNI-284.

All tests mock the CBOM generator so they do not depend on runtime state.
Target: 100% coverage of ci_cbom_check.py.
"""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers to build fixture CBOM dicts
# ---------------------------------------------------------------------------

def _make_component(cid: str, name: str = "mod", tracked: bool = False) -> dict:
    props = [
        {"name": "algorithm", "value": "SHA-256"},
        {"name": "primitive", "value": "crypto"},
    ]
    if tracked:
        props.append({"name": "ticket_ref", "value": "WQ-UNI-001"})
    return {"id": cid, "name": name, "type": "cryptographic-asset", "properties": props}


def _make_cbom(components: list[dict]) -> dict:
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {"timestamp": "2026-01-01T00:00:00+00:00", "tools": []},
        "components": components,
    }


# ---------------------------------------------------------------------------
# Import the module under test
# ---------------------------------------------------------------------------

import importlib
import importlib.util
import sys as _sys

# Add tools/ to sys.path so ci_cbom_check can be imported by name
_TOOLS_DIR = str(Path(__file__).resolve().parent)
if _TOOLS_DIR not in _sys.path:
    _sys.path.insert(0, _TOOLS_DIR)

import ci_cbom_check  # noqa: E402


# ---------------------------------------------------------------------------
# Unit tests for helper functions
# ---------------------------------------------------------------------------

class TestGetProp:
    def test_found(self):
        c = {"properties": [{"name": "ticket_ref", "value": "WQ-123"}]}
        assert ci_cbom_check._get_prop(c, "ticket_ref") == "WQ-123"

    def test_not_found(self):
        c = {"properties": [{"name": "algorithm", "value": "SHA-256"}]}
        assert ci_cbom_check._get_prop(c, "ticket_ref") == ""

    def test_empty_properties(self):
        assert ci_cbom_check._get_prop({}, "ticket_ref") == ""

    def test_value_none_returns_empty(self):
        c = {"properties": [{"name": "ticket_ref", "value": None}]}
        assert ci_cbom_check._get_prop(c, "ticket_ref") == ""


class TestIsTracked:
    def test_tracked_via_ticket_ref(self):
        c = _make_component("X-001", tracked=True)
        assert ci_cbom_check._is_tracked(c) is True

    def test_tracked_via_wq_id(self):
        c = {"id": "X-002", "properties": [{"name": "wq_id", "value": "WQ-UNI-099"}]}
        assert ci_cbom_check._is_tracked(c) is True

    def test_untracked(self):
        c = _make_component("X-003", tracked=False)
        assert ci_cbom_check._is_tracked(c) is False


class TestComputeNewPrimitives:
    def test_no_new(self):
        c1 = _make_component("A-001")
        current = _make_cbom([c1])
        baseline = _make_cbom([c1])
        assert ci_cbom_check.compute_new_primitives(current, baseline) == []

    def test_one_new(self):
        c1 = _make_component("A-001")
        c2 = _make_component("A-002")
        current = _make_cbom([c1, c2])
        baseline = _make_cbom([c1])
        result = ci_cbom_check.compute_new_primitives(current, baseline)
        assert len(result) == 1
        assert result[0]["id"] == "A-002"

    def test_empty_baseline(self):
        c1 = _make_component("A-001")
        current = _make_cbom([c1])
        baseline = _make_cbom([])
        result = ci_cbom_check.compute_new_primitives(current, baseline)
        assert len(result) == 1

    def test_empty_current(self):
        c1 = _make_component("A-001")
        current = _make_cbom([])
        baseline = _make_cbom([c1])
        assert ci_cbom_check.compute_new_primitives(current, baseline) == []


# ---------------------------------------------------------------------------
# Tests for load_cbom
# ---------------------------------------------------------------------------

class TestLoadCbom:
    def test_loads_valid_file(self, tmp_path):
        cbom = _make_cbom([])
        p = tmp_path / "cbom.json"
        p.write_text(json.dumps(cbom), encoding="utf-8")
        result = ci_cbom_check.load_cbom(str(p))
        assert result["bomFormat"] == "CycloneDX"

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            ci_cbom_check.load_cbom(str(tmp_path / "missing.json"))


# ---------------------------------------------------------------------------
# Tests for main()
# ---------------------------------------------------------------------------

MOCK_TARGET = "ci_cbom_check.generate_current_cbom"


class TestMainNoBaseline:
    def test_prints_cbom_and_exits_0(self, capsys):
        current = _make_cbom([_make_component("A-001")])
        with patch(MOCK_TARGET, return_value=current):
            rc = ci_cbom_check.main([])
        assert rc == 0
        out = capsys.readouterr().out
        assert "CycloneDX" in out

    def test_output_is_valid_json(self, capsys):
        current = _make_cbom([])
        with patch(MOCK_TARGET, return_value=current):
            ci_cbom_check.main([])
        out = capsys.readouterr().out
        parsed = json.loads(out)
        assert parsed["bomFormat"] == "CycloneDX"


class TestMainWithBaseline:
    def test_no_new_primitives_exits_0(self, tmp_path, capsys):
        c1 = _make_component("A-001")
        current = _make_cbom([c1])
        baseline = _make_cbom([c1])
        p = tmp_path / "baseline.json"
        p.write_text(json.dumps(baseline), encoding="utf-8")
        with patch(MOCK_TARGET, return_value=current):
            rc = ci_cbom_check.main(["--baseline", str(p)])
        assert rc == 0
        assert "no new" in capsys.readouterr().out

    def test_new_tracked_primitive_exits_0(self, tmp_path, capsys):
        c1 = _make_component("A-001")
        c2 = _make_component("A-002", tracked=True)
        current = _make_cbom([c1, c2])
        baseline = _make_cbom([c1])
        p = tmp_path / "baseline.json"
        p.write_text(json.dumps(baseline), encoding="utf-8")
        with patch(MOCK_TARGET, return_value=current):
            rc = ci_cbom_check.main(["--baseline", str(p)])
        assert rc == 0
        out = capsys.readouterr().out
        assert "ticket_ref" in out or "passed" in out

    def test_new_untracked_primitive_exits_1(self, tmp_path, capsys):
        c1 = _make_component("A-001")
        c2 = _make_component("A-002", tracked=False)
        current = _make_cbom([c1, c2])
        baseline = _make_cbom([c1])
        p = tmp_path / "baseline.json"
        p.write_text(json.dumps(baseline), encoding="utf-8")
        with patch(MOCK_TARGET, return_value=current):
            rc = ci_cbom_check.main(["--baseline", str(p)])
        assert rc == 1
        out = capsys.readouterr().out
        assert "FAILED" in out
        assert "A-002" in out

    def test_multiple_untracked_listed(self, tmp_path, capsys):
        c1 = _make_component("A-001")
        c2 = _make_component("A-002", tracked=False)
        c3 = _make_component("A-003", tracked=False)
        current = _make_cbom([c1, c2, c3])
        baseline = _make_cbom([c1])
        p = tmp_path / "baseline.json"
        p.write_text(json.dumps(baseline), encoding="utf-8")
        with patch(MOCK_TARGET, return_value=current):
            rc = ci_cbom_check.main(["--baseline", str(p)])
        assert rc == 1
        out = capsys.readouterr().out
        assert "A-002" in out
        assert "A-003" in out

    def test_wq_id_counts_as_tracked(self, tmp_path, capsys):
        c1 = _make_component("A-001")
        c2 = {
            "id": "A-002",
            "name": "mod",
            "type": "cryptographic-asset",
            "properties": [{"name": "wq_id", "value": "WQ-UNI-284"}],
        }
        current = _make_cbom([c1, c2])
        baseline = _make_cbom([c1])
        p = tmp_path / "baseline.json"
        p.write_text(json.dumps(baseline), encoding="utf-8")
        with patch(MOCK_TARGET, return_value=current):
            rc = ci_cbom_check.main(["--baseline", str(p)])
        assert rc == 0
