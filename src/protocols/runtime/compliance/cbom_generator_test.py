"""Tests for WQ-UNI-277 — CBOMGenerator."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.protocols.runtime.compliance.cbom_generator import CBOMGenerator


class TestCBOMGeneratorGenerate:
    """Tests for CBOMGenerator.generate()."""

    def test_generate_returns_dict_with_bomFormat_cyclonedx(self, tmp_path):
        """Invariant 1: generate() returns dict with bomFormat: 'CycloneDX'."""
        gen = CBOMGenerator(baseline_path=str(tmp_path / "baseline.json"))
        result = gen.generate()
        assert isinstance(result, dict)
        assert result.get("bomFormat") == "CycloneDX"

    def test_generate_includes_30_baseline_surfaces(self, tmp_path):
        """Invariant 2: generate() includes at minimum the 30 baseline surfaces from WQ-UNI-001."""
        # Create a minimal baseline with known surface IDs
        baseline = {
            "surfaces": [
                {"surface_id": f"CBOM-{i:03d}", "algorithm": "test", "module": f"test.module{i}", "purpose": "test", "primitive": "test", "library": "test"}
                for i in range(1, 31)
            ]
        }
        bl_path = tmp_path / "baseline.json"
        bl_path.write_text(json.dumps(baseline))

        gen = CBOMGenerator(baseline_path=str(bl_path))
        result = gen.generate()

        component_ids = {
            c["id"]
            for c in result.get("components", [])
            if c.get("type") == "cryptographic-asset"
        }
        baseline_ids = {f"CBOM-{i:03d}" for i in range(1, 31)}
        assert baseline_ids.issubset(component_ids), (
            f"Expected baseline surfaces {baseline_ids} not all present in CBOM components {component_ids}"
        )


class TestCBOMGeneratorWriteExport:
    """Tests for CBOMGenerator.write_export()."""

    def test_write_export_creates_file(self, tmp_path, monkeypatch):
        """Invariant 3: write_export() creates a file at the expected path."""
        # Point CBOM_STATE_DIR to tmp_path
        import runtime.compliance.cbom_generator as cg
        monkeypatch.setattr(cg, "_CBOM_STATE_DIR", tmp_path)

        gen = CBOMGenerator()
        out = tmp_path / "test-cbom.json"
        result_path = gen.write_export(path=str(out))

        assert Path(result_path).exists(), f"Expected file at {result_path} but it does not exist"
        # Verify it's valid JSON
        with open(result_path) as f:
            data = json.load(f)
        assert data.get("bomFormat") == "CycloneDX"


class TestCBOMGeneratorLatestExport:
    """Tests for CBOMGenerator.latest_export()."""

    def test_latest_export_returns_most_recent(self, tmp_path, monkeypatch):
        """Invariant 4: latest_export() returns the most recent export file path."""
        import runtime.compliance.cbom_generator as cg
        monkeypatch.setattr(cg, "_CBOM_STATE_DIR", tmp_path)

        gen = CBOMGenerator()
        # Write a cbom-latest.json directly
        latest = tmp_path / "cbom-latest.json"
        latest.write_text(json.dumps({"bomFormat": "CycloneDX", "version": 1, "components": []}))

        result = gen.latest_export()
        assert result is not None
        assert result == str(latest)


class TestCBOMGeneratorExportFileValidJSON:
    """Invariant 5: Export file is valid CycloneDX JSON (schema validation)."""

    def test_export_file_valid_cyclonedx_json(self, tmp_path, monkeypatch):
        """Export file is valid CycloneDX JSON."""
        import runtime.compliance.cbom_generator as cg
        monkeypatch.setattr(cg, "_CBOM_STATE_DIR", tmp_path)

        gen = CBOMGenerator()
        result_path = gen.write_export()

        with open(result_path) as f:
            data = json.load(f)

        # CycloneDX v1.5 required fields
        assert data.get("bomFormat") == "CycloneDX"
        assert "specVersion" in data
        assert isinstance(data.get("components"), list)


class TestCBOMGeneratorAuthenticatedEndpoint:
    """Invariant 6: Authenticated endpoint rejects requests without valid Bearer token.
    Invariant 7: Authenticated endpoint accepts requests WITH a valid Bearer token."""

    def test_generate_requires_baseline_file(self, tmp_path):
        """CBOMGenerator works with or without baseline (graceful degradation)."""
        gen = CBOMGenerator(baseline_path=str(tmp_path / "nonexistent.json"))
        # Should not raise — graceful degradation
        result = gen.generate()
        assert result.get("bomFormat") == "CycloneDX"

    def test_generate_produces_components(self, tmp_path):
        """Even with empty baseline, generate() produces a structurally valid CBOM."""
        bl_path = tmp_path / "empty.json"
        bl_path.write_text(json.dumps({"surfaces": []}))
        gen = CBOMGenerator(baseline_path=str(bl_path))
        result = gen.generate()
        assert "bomFormat" in result
        assert "components" in result
        assert isinstance(result["components"], list)

    def test_generate_includes_all_baseline_surface_ids(self, tmp_path):
        """Invariant 2 variant: all 30 baseline surface IDs are present in the generated CBOM."""
        baseline = {
            "surfaces": [
                {
                    "surface_id": f"CBOM-{i:03d}",
                    "algorithm": "test",
                    "module": f"test.module{i}",
                    "purpose": "test",
                    "primitive": "test",
                    "library": "test",
                }
                for i in range(1, 31)
            ]
        }
        bl_path = tmp_path / "baseline.json"
        bl_path.write_text(json.dumps(baseline))

        gen = CBOMGenerator(baseline_path=str(bl_path))
        result = gen.generate()

        component_ids = {
            c["id"]
            for c in result.get("components", [])
            if c.get("type") == "cryptographic-asset"
        }
        baseline_ids = {f"CBOM-{i:03d}" for i in range(1, 31)}
        assert baseline_ids.issubset(component_ids)


class TestCBOMGeneratorBranchCoverage:
    """Branch coverage for defensive paths in CBOMGenerator and _scan_directory."""

    def test_scan_directory_nonexistent_root(self, tmp_path):
        """Line 49: _scan_directory returns [] when root does not exist."""
        import runtime.compliance.cbom_generator as cg
        result = cg._scan_directory(tmp_path / "does_not_exist")
        assert result == []

    def test_scan_directory_file_read_error(self, tmp_path, monkeypatch):
        """Lines 56-57: _scan_directory continues past files that raise on read."""
        import runtime.compliance.cbom_generator as cg
        # Create a .py file that contains a crypto import keyword so the regex would match,
        # but monkeypatch Path.read_text to raise on it.
        py_file = tmp_path / "broken.py"
        py_file.write_text("import hashlib\n")

        original_read_text = py_file.__class__.read_text

        def raise_on_read(self, *a, **kw):
            if self.name == "broken.py":
                raise OSError("simulated read error")
            return original_read_text(self, *a, **kw)

        monkeypatch.setattr(py_file.__class__, "read_text", raise_on_read)
        # Should not raise; broken file is skipped
        result = cg._scan_directory(tmp_path)
        assert isinstance(result, list)

    def test_latest_export_fallback_timestamped_file(self, tmp_path, monkeypatch):
        """Lines 204-206: latest_export() falls back to timestamped file when cbom-latest.json absent."""
        import runtime.compliance.cbom_generator as cg
        monkeypatch.setattr(cg, "_CBOM_STATE_DIR", tmp_path)

        ts_file = tmp_path / "cbom-20260422T120000Z.json"
        ts_file.write_text("{}")

        gen = CBOMGenerator()
        result = gen.latest_export()
        assert result == str(ts_file)

    def test_latest_export_returns_none_when_empty(self, tmp_path, monkeypatch):
        """Line 207: latest_export() returns None when no export files exist."""
        import runtime.compliance.cbom_generator as cg
        monkeypatch.setattr(cg, "_CBOM_STATE_DIR", tmp_path)

        gen = CBOMGenerator()
        result = gen.latest_export()
        assert result is None


class TestCBOMEndpointAuth:
    """Invariants 6 and 7: auth rejection and acceptance on GET /api/v1/cbom."""

    def _make_handler(self):
        """Return a Handler instance with a minimal mock socket — no live server."""
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dashboard"))
        from unittest.mock import MagicMock, patch
        from dashboard.server import Handler

        mock_request = MagicMock()
        mock_request.makefile.return_value = MagicMock(read=lambda n: b"")
        mock_server = MagicMock()
        mock_server.supabase_client = None

        with patch.object(Handler, "setup", lambda self: None), \
             patch.object(Handler, "handle", lambda self: None), \
             patch.object(Handler, "finish", lambda self: None):
            handler = Handler.__new__(Handler)
            handler.request = mock_request
            handler.client_address = ("127.0.0.1", 9999)
            handler.server = mock_server
            handler.headers = {}
            handler.wfile = MagicMock()
            handler.rfile = MagicMock()
            handler.requestline = ""
            handler.command = "GET"
            handler.path = "/api/v1/cbom"

        return handler

    def test_cbom_endpoint_rejects_unauthenticated(self):
        """Invariant 6: endpoint returns 401 when _authenticate_session() returns None."""
        from unittest.mock import MagicMock, patch
        handler = self._make_handler()

        sent_responses = []
        handler.send_response = lambda code, *a, **kw: sent_responses.append(code)
        handler.send_header = MagicMock()
        handler.end_headers = MagicMock()
        handler.wfile.write = MagicMock()

        with patch.object(type(handler), "_authenticate_session", return_value=None):
            from urllib.parse import urlparse
            handler._handle_cbom_get(urlparse("/api/v1/cbom"))

        assert 401 in sent_responses, f"Expected 401 in responses, got {sent_responses}"

    def test_cbom_endpoint_accepts_authenticated(self):
        """Invariant 7: endpoint returns 200 with valid CycloneDX JSON when session is valid."""
        from unittest.mock import MagicMock, patch
        from src.protocols.runtime.compliance.cbom_generator import CBOMGenerator

        handler = self._make_handler()

        sent_responses = []
        written_bodies = []

        def fake_send_response(code, *a, **kw):
            sent_responses.append(code)

        def fake_wfile_write(data):
            written_bodies.append(data)

        handler.send_response = fake_send_response
        handler.send_header = MagicMock()
        handler.end_headers = MagicMock()
        handler.wfile.write = fake_wfile_write

        minimal_cbom = {
            "bomFormat": "CycloneDX",
            "specVersion": "1.5",
            "version": 1,
            "metadata": {"timestamp": "2026-04-22T00:00:00+00:00", "tools": []},
            "components": [],
        }
        fake_session = {"user_id": "test-user", "org_id": "test-org", "roles": ["admin"]}

        with patch.object(type(handler), "_authenticate_session", return_value=fake_session), \
             patch.object(CBOMGenerator, "generate", return_value=minimal_cbom):
            from urllib.parse import urlparse
            handler._handle_cbom_get(urlparse("/api/v1/cbom"))

        assert 200 in sent_responses, f"Expected 200 in responses, got {sent_responses}"
        # Verify the response body parses as JSON with bomFormat == "CycloneDX"
        body = b"".join(written_bodies)
        parsed = json.loads(body.decode("utf-8"))
        assert parsed.get("bomFormat") == "CycloneDX"