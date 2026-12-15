"""Tests for Section3ReportBuilder — SOC 2 Section III PDF report generation."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.reporting.section3_report_generator import (
    Section3ReportBuilder,
    Section3ReportConfig,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_pdf(data: bytes) -> bool:
    """Check if bytes are PDF format."""
    return data.startswith(b"%PDF")


def _get_text(builder: Section3ReportBuilder, fixed_format) -> str:
    """Get text content, handling PDF vs text fallback.

    When chrome is available, build_report returns PDF bytes.
    We call the standalone text renderer directly for assertions.
    """
    data = builder.build_report(fixed_format)
    if _is_pdf(data):
        return builder._render_standalone_text(fixed_format).decode("utf-8")
    return data.decode("utf-8")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def config_path() -> str:
    return os.path.join(
        os.path.dirname(__file__), "..", "..",
        "runtime", "reporting", "templates", "bucket3_soc2_section3.json",
    )


@pytest.fixture
def engine(config_path: str):
    """Section3DescriptionEngine with sample data."""
    from src.protocols.runtime.compliance.soc2.section3_system_description import (
        Section3DescriptionEngine,
    )
    eng = Section3DescriptionEngine(config_path=config_path)
    eng = eng.set_element("org_description", "FinTech SaaS platform.")
    eng = eng.set_element("system_boundary", "AWS us-east-1 infrastructure.")
    eng = eng.set_element("system_components", "EC2, RDS, Python 3.12.")
    eng = eng.set_element("control_environment", "COSO 2013 framework.")
    eng = eng.set_element("monitoring", "Datadog continuous monitoring.")
    return eng


@pytest.fixture
def builder() -> Section3ReportBuilder:
    return Section3ReportBuilder()


@pytest.fixture
def config() -> Section3ReportConfig:
    return Section3ReportConfig(show_cover=True, classification="CONFIDENTIAL")


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------

class TestConstruction:
    """Builder construction and config."""

    def test_create_builder_default(self):
        """Default config creates builder."""
        b = Section3ReportBuilder()
        assert b._config is not None

    def test_create_builder_with_config(self, config: Section3ReportConfig):
        """Custom config passed through."""
        b = Section3ReportBuilder(config=config)
        assert b._config == config

    def test_config_defaults(self):
        """Default config has expected values."""
        c = Section3ReportConfig()
        assert c.show_cover is True
        assert c.classification == "PUBLIC"
        assert c.output_dir == "runtime_state/reports"


# ---------------------------------------------------------------------------
# Build report (text fallback)
# ---------------------------------------------------------------------------

class TestBuildReportText:
    """build_report output with chrome unavailable."""

    def test_build_report_returns_bytes(self, builder: Section3ReportBuilder, engine):
        """build_report returns bytes."""
        ff = engine.to_fixed_format()
        result = builder.build_report(ff)
        assert isinstance(result, bytes)

    def test_build_report_contains_section_titles(self, builder: Section3ReportBuilder, engine):
        """Output includes section headings."""
        ff = engine.to_fixed_format()
        text = _get_text(builder, ff)
        assert "Organization Description" in text
        assert "System Boundary" in text
        assert "System Components" in text
        assert "Control Environment" in text
        assert "Monitoring" in text

    def test_build_report_contains_framework(self, builder: Section3ReportBuilder, engine):
        """Output includes framework identifier."""
        ff = engine.to_fixed_format()
        text = _get_text(builder, ff)
        assert "SOC 2" in text

    def test_build_report_contains_body(self, builder: Section3ReportBuilder, engine):
        """Output includes element body content."""
        ff = engine.to_fixed_format()
        text = _get_text(builder, ff)
        assert "FinTech SaaS platform" in text

    def test_build_report_empty_body(self, builder: Section3ReportBuilder, config_path: str):
        """Empty elements render without error."""
        from src.protocols.runtime.compliance.soc2.section3_system_description import (
            Section3DescriptionEngine,
        )
        eng = Section3DescriptionEngine(config_path=config_path)
        ff = eng.to_fixed_format()
        result = builder.build_report(ff)
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_build_report_with_metadata(self, builder: Section3ReportBuilder, engine):
        """Custom metadata passed to build_report."""
        from src.protocols.runtime.reporting.shared_chrome import ReportMetadata
        meta = ReportMetadata(
            report_id="test-123",
            title="Custom Title",
            subtitle="SOC 2 Section III",
            version="2.0",
            generated_at=datetime.now(timezone.utc).isoformat(),
            generated_by="Test Suite",
            framework_id="SOC2",
        )
        ff = engine.to_fixed_format()
        result = builder.build_report(ff, metadata=meta)
        assert isinstance(result, bytes)


# ---------------------------------------------------------------------------
# Build report to file
# ---------------------------------------------------------------------------

class TestBuildReportToFile:
    """build_report_to_file output."""

    def _normalize_result(self, result):
        """Convert ChromeGenerationResult to dict for uniform assertions."""
        return result.to_dict() if hasattr(result, "to_dict") else result

    def test_build_report_to_file_returns_result(self, builder: Section3ReportBuilder, engine, tmp_path):
        """build_report_to_file returns ChromeGenerationResult or dict."""
        ff = engine.to_fixed_format()
        output = os.path.join(tmp_path, "soc2_section3.txt")
        result = self._normalize_result(builder.build_report_to_file(ff, output_path=output))
        assert result["success"] is True
        assert result["output_path"] == output

    def test_build_report_to_file_writes_file(self, builder: Section3ReportBuilder, engine, tmp_path):
        """File is actually written."""
        ff = engine.to_fixed_format()
        output = os.path.join(tmp_path, "soc2_section3.txt")
        builder.build_report_to_file(ff, output_path=output)
        assert os.path.exists(output)
        assert os.path.getsize(output) > 0

    def test_build_report_to_file_default_output(self, builder: Section3ReportBuilder, engine):
        """Default output path generates file in config dir."""
        ff = engine.to_fixed_format()
        result = self._normalize_result(builder.build_report_to_file(ff))
        assert result["success"] is True
        assert result["output_path"] is not None


# ---------------------------------------------------------------------------
# Report with chrome available
# ---------------------------------------------------------------------------

class TestBuildReportWithChrome:
    """build_report when chrome infrastructure is available."""

    @patch("runtime.reporting.section3_report_generator._CHROME_AVAILABLE", True)
    @patch("runtime.reporting.section3_report_generator.SharedChromeRenderer")
    def test_build_report_calls_renderer(self, mock_renderer_cls, builder: Section3ReportBuilder, engine):
        """With chrome available, calls renderer.render()."""
        mock_instance = MagicMock()
        mock_instance.render.return_value = b"PDF content"
        mock_renderer_cls.return_value = mock_instance

        ff = engine.to_fixed_format()
        result = builder.build_report(ff)
        assert result == b"PDF content"
        mock_instance.render.assert_called_once()

    @patch("runtime.reporting.section3_report_generator._CHROME_AVAILABLE", True)
    @patch("runtime.reporting.section3_report_generator.SharedChromeRenderer")
    def test_build_report_to_file_calls_render_to_file(self, mock_renderer_cls, builder: Section3ReportBuilder, engine):
        """With chrome available, calls renderer.render_to_file()."""
        mock_instance = MagicMock()
        mock_result = MagicMock()
        mock_result.success = True
        mock_instance.render_to_file.return_value = mock_result
        mock_renderer_cls.return_value = mock_instance

        ff = engine.to_fixed_format()
        result = builder.build_report_to_file(ff)
        mock_instance.render_to_file.assert_called_once()


# ---------------------------------------------------------------------------
# Config variants
# ---------------------------------------------------------------------------

class TestConfigVariants:
    """Different config combinations."""

    def test_no_cover(self, engine):
        """show_cover=False builds without cover."""
        config = Section3ReportConfig(show_cover=False)
        builder = Section3ReportBuilder(config=config)
        ff = engine.to_fixed_format()
        result = builder.build_report(ff)
        assert isinstance(result, bytes)

    def test_custom_classification(self, engine):
        """Custom classification appears in output."""
        config = Section3ReportConfig(classification="RESTRICTED")
        builder = Section3ReportBuilder(config=config)
        ff = engine.to_fixed_format()
        text = _get_text(builder, ff)
        assert "RESTRICTED" in text


# ---------------------------------------------------------------------------
# Attestation integration — Phase 3B
# ---------------------------------------------------------------------------

class TestAttestation:
    """build_report_with_attestation."""

    def test_no_engine_returns_none_attestation(self, builder: Section3ReportBuilder, engine):
        """No attestation_engine returns attestation=None."""
        ff = engine.to_fixed_format()
        result = builder.build_report_with_attestation(ff)
        assert result["attestation"] is None
        assert result["report_result"].success is True

    def test_with_engine_generates_attestation(self, engine, tmp_path):
        """With attestation_engine, generates signed attestation."""
        mock_engine = MagicMock()
        mock_engine.generate_attestation.return_value = {
            "attestation_id": "test-att-001",
            "generated_at": "2026-05-04T12:00:00",
            "window_start": "2026-01-01T00:00:00",
            "window_end": "2026-05-04T12:00:00",
            "status": "no_violations",
            "violation_count": 0,
            "violations": [],
            "linked_artifact_ids": [],
            "signature": None,
            "verifiable": False,
        }
        mock_engine.sign_attestation.return_value = {
            "attestation_id": "test-att-001",
            "signature": "abc123",
            "verifiable": True,
        }
        mock_engine.store_attestation.return_value = "/tmp/att.json"

        config = Section3ReportConfig(attestation_engine=mock_engine)
        builder = Section3ReportBuilder(config=config)
        ff = engine.to_fixed_format()

        result = builder.build_report_with_attestation(
            ff,
            window_start="2026-01-01T00:00:00",
            window_end="2026-05-04T12:00:00",
        )
        assert result["report_result"].success is True
        assert result["attestation"] is not None
        mock_engine.generate_attestation.assert_called_once()
        mock_engine.sign_attestation.assert_called_once()
        mock_engine.store_attestation.assert_called_once()

    def test_with_engine_links_report_artifact(self, engine):
        """Attestation links report format_id as artifact."""
        mock_engine = MagicMock()
        mock_engine.generate_attestation.return_value = {
            "attestation_id": "test-att-002",
            "generated_at": "2026-05-04T12:00:00",
            "window_start": "",
            "window_end": "",
            "status": "no_violations",
            "violation_count": 0,
            "violations": [],
            "linked_artifact_ids": [],
            "signature": None,
            "verifiable": False,
        }
        mock_engine.sign_attestation.return_value = {
            "attestation_id": "test-att-002",
            "signature": "def456",
            "verifiable": True,
        }
        mock_engine.store_attestation.return_value = "/tmp/att.json"

        config = Section3ReportConfig(attestation_engine=mock_engine)
        builder = Section3ReportBuilder(config=config)
        ff = engine.to_fixed_format()

        builder.build_report_with_attestation(ff)
        # Should have linked the format_id
        link_call = mock_engine.link_artifacts.call_args
        assert link_call is not None
        artifact_ids = link_call[0][1]
        assert ff.format_id in artifact_ids
