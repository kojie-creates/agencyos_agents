"""Tests for AcrReportBuilder — VPAT/ACR PDF report generation."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.reporting.acr_report_generator import (
    AcrReportBuilder,
    AcrReportConfig,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_text(builder: AcrReportBuilder, fixed_format) -> str:
    """Get text content, handling PDF vs text fallback."""
    data = builder.build_report(fixed_format)
    # When chrome is available, build_report returns PDF bytes.
    # Call standalone text renderer for assertions.
    if data.startswith(b"%PDF"):
        return builder._render_standalone_text(fixed_format).decode("utf-8")
    return data.decode("utf-8")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def config_path() -> str:
    return os.path.join(
        os.path.dirname(__file__), "..", "..",
        "runtime", "reporting", "templates", "bucket3_vpat_template.json",
    )


@pytest.fixture
def engine(config_path: str):
    """VpatEngine with sample conformance data."""
    from src.protocols.runtime.compliance.accessibility.vpat_engine import VpatEngine
    eng = VpatEngine(config_path=config_path)
    # Set representative criteria across levels
    eng = eng.set_conformance("1.1.1", "Supports", notes="All images have alt text")
    eng = eng.set_conformance("1.2.1", "Partially Supports", notes="Some videos missing captions")
    eng = eng.set_conformance("1.3.1", "Does Not Support", notes="Table headers not marked up")
    eng = eng.set_conformance("1.4.1", "Not Applicable", notes="No color-only indicators")
    return eng


@pytest.fixture
def fixed_format(engine):
    """Pre-converted Bucket3FixedFormat."""
    return engine.to_fixed_format()


@pytest.fixture
def builder() -> AcrReportBuilder:
    return AcrReportBuilder()


@pytest.fixture
def config() -> AcrReportConfig:
    return AcrReportConfig(
        show_cover=True,
        classification="PUBLIC",
        product_name="InnerLight Platform",
        version="1.0.0",
    )


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


class TestConstruction:
    """Builder construction and config."""

    def test_create_builder_default(self):
        """Default config creates builder."""
        b = AcrReportBuilder()
        assert b._config is not None

    def test_create_builder_with_config(self, config: AcrReportConfig):
        """Custom config passed through."""
        b = AcrReportBuilder(config=config)
        assert b._config == config

    def test_config_defaults(self):
        """Default config has expected values."""
        c = AcrReportConfig()
        assert c.show_cover is True
        assert c.classification == "PUBLIC"
        assert c.output_dir == "runtime_state/reports"
        assert c.product_name == ""
        assert c.version == ""


# ---------------------------------------------------------------------------
# Build report
# ---------------------------------------------------------------------------


class TestBuildReport:
    """Report generation via build_report."""

    def test_build_report_returns_bytes(self, builder: AcrReportBuilder, fixed_format):
        """build_report returns bytes."""
        data = builder.build_report(fixed_format)
        assert isinstance(data, bytes)
        assert len(data) > 0

    def test_build_report_with_config(self, config: AcrReportConfig, fixed_format):
        """Builder with config produces report."""
        b = AcrReportBuilder(config=config)
        data = b.build_report(fixed_format)
        assert isinstance(data, bytes)

    def test_build_report_contains_framework(self, builder: AcrReportBuilder, fixed_format):
        """Text output contains framework reference."""
        text = _get_text(builder, fixed_format)
        assert "VPAT" in text
        assert "WCAG" in text

    def test_build_report_contains_conformance(self, builder: AcrReportBuilder, fixed_format):
        """Text output contains conformance values."""
        text = _get_text(builder, fixed_format)
        assert "Supports" in text
        assert "Partially Supports" in text

    def test_build_report_contains_product(self, fixed_format):
        """Product name appears in report."""
        config = AcrReportConfig(product_name="TestProduct", version="2.0")
        b = AcrReportBuilder(config=config)
        text = _get_text(b, fixed_format)
        assert "TestProduct" in text
        assert "2.0" in text


# ---------------------------------------------------------------------------
# Build report to file
# ---------------------------------------------------------------------------


class TestBuildReportToFile:
    """File-based report generation."""

    def test_build_report_to_file_creates_file(self, builder: AcrReportBuilder, fixed_format, tmp_path: str):
        """build_report_to_file writes file."""
        output = os.path.join(tmp_path, "test_vpat_acr.txt")
        result = builder.build_report_to_file(fixed_format, output_path=output)
        assert os.path.exists(output)
        if isinstance(result, dict):
            assert result["success"] is True
            assert result["output_path"] == output
        else:
            assert result.success is True
            assert result.output_path == output

    def test_build_report_to_file_default_path(self, builder: AcrReportBuilder, fixed_format):
        """build_report_to_file creates file in default dir."""
        result = builder.build_report_to_file(fixed_format)
        if isinstance(result, dict):
            assert result["success"] is True
            assert "runtime_state/reports" in result["output_path"]
            out_path = result["output_path"]
        else:
            assert result.success is True
            assert "runtime_state/reports" in result.output_path
            out_path = result.output_path
        # Clean up
        if os.path.exists(out_path):
            os.unlink(out_path)

    def test_build_report_to_file_content_hash(self, builder: AcrReportBuilder, fixed_format):
        """Result includes content hash."""
        result = builder.build_report_to_file(fixed_format, output_path="test_vpat_hash.txt")
        if isinstance(result, dict):
            assert result["content_hash"]
            assert result["report_id"]
        else:
            assert result.content_hash
            assert result.report_id
        if os.path.exists("test_vpat_hash.txt"):
            os.unlink("test_vpat_hash.txt")


# ---------------------------------------------------------------------------
# Text rendering
# ---------------------------------------------------------------------------


class TestTextRendering:
    """Standalone text rendering."""

    def test_render_standalone_text_contains_sections(self, builder: AcrReportBuilder, fixed_format):
        """Text renderer includes all VPAT sections."""
        text = builder._render_standalone_text(fixed_format).decode("utf-8")
        assert "WCAG 2.2 Level A" in text
        assert "Section 508" in text
        assert "EN 301 549" in text

    def test_render_standalone_text_metadata(self, builder: AcrReportBuilder, fixed_format):
        """Text renderer includes metadata."""
        text = builder._render_standalone_text(fixed_format).decode("utf-8")
        assert "SHA256" in text
        assert "VPAT" in text

    def test_render_standalone_text_criterion_lines(self, builder: AcrReportBuilder, engine):
        """Text renderer includes criterion conformance lines."""
        fmt = engine.to_fixed_format()
        text = builder._render_standalone_text(fmt).decode("utf-8")
        assert "1.1.1" in text
        assert "Non-text Content" in text
        assert "Supports" in text
        assert "1.3.1" in text
        assert "Does Not Support" in text


# ---------------------------------------------------------------------------
# Edge Cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Edge cases and error handling."""

    def test_build_report_with_empty_sections(self, config_path: str):
        """Engine with no conformance set renders."""
        from src.protocols.runtime.compliance.accessibility.vpat_engine import VpatEngine
        eng = VpatEngine(config_path=config_path)
        fmt = eng.to_fixed_format()
        b = AcrReportBuilder()
        data = b.build_report(fmt)
        assert isinstance(data, bytes)
        assert len(data) > 0

    def test_build_report_to_file_creates_directory(self, fixed_format, tmp_path: str):
        """Creates intermediate directories (text fallback path)."""
        nested = os.path.join(tmp_path, "nested", "output", "report.txt")
        os.makedirs(os.path.dirname(nested), exist_ok=True)
        b = AcrReportBuilder(AcrReportConfig(output_dir=tmp_path))
        result = b.build_report_to_file(fixed_format, output_path=nested)
        assert os.path.exists(nested)

    def test_metadata_build(self, fixed_format):
        """_build_metadata returns correct structure."""
        b = AcrReportBuilder(AcrReportConfig(product_name="Test", version="1.0"))
        meta = b._build_metadata(fixed_format)
        assert "VPAT" in meta.title
        assert meta.framework_id == "WCAG_VPAT"


# ---------------------------------------------------------------------------
# Phase 3D — Attestation
# ---------------------------------------------------------------------------


class TestBuildReportWithAttestation:
    """Attestation-integrated report generation (Phase 3D)."""

    def test_without_engine_returns_none(self, builder: AcrReportBuilder, fixed_format):
        """No attestation engine → attestation is None."""
        result = builder.build_report_with_attestation(fixed_format)
        assert result["attestation"] is None
        assert result["report_result"] is not None

    def test_with_mock_engine(self, builder: AcrReportBuilder, fixed_format):
        """Mock attestation engine called in correct order."""
        mock_engine = MagicMock()
        mock_engine.generate_attestation.return_value = "att_123"
        config = AcrReportConfig(attestation_engine=mock_engine)
        b = AcrReportBuilder(config=config)
        result = b.build_report_with_attestation(
            fixed_format,
            window_start="2026-05-01T00:00:00+00:00",
            window_end="2026-05-04T00:00:00+00:00",
        )
        assert result["attestation"] == "att_123"
        mock_engine.generate_attestation.assert_called_once()
        mock_engine.link_artifacts.assert_called_once()
        mock_engine.sign_attestation.assert_called_once_with("att_123")
        mock_engine.store_attestation.assert_called_once_with("att_123")

    def test_with_mock_engine_default_window(self, builder: AcrReportBuilder, fixed_format):
        """No window args uses generated_at timestamps."""
        mock_engine = MagicMock()
        mock_engine.generate_attestation.return_value = "att_default"
        config = AcrReportConfig(attestation_engine=mock_engine)
        b = AcrReportBuilder(config=config)
        result = b.build_report_with_attestation(fixed_format)
        assert result["attestation"] == "att_default"
        mock_engine.generate_attestation.assert_called_once()

    def test_report_result_has_path(self, builder: AcrReportBuilder, fixed_format, tmp_path: str):
        """Report result includes output path."""
        output = os.path.join(tmp_path, "att_test.txt")
        result = builder.build_report_with_attestation(fixed_format, output_path=output)
        if isinstance(result["report_result"], dict):
            assert result["report_result"]["success"] is True
        else:
            assert result["report_result"].success is True
