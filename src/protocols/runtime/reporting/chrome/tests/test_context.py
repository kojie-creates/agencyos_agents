"""Tests for ChromeContext dataclass and DocType enum."""

from __future__ import annotations

import dataclasses

from src.protocols.runtime.reporting.chrome._context import ChromeContext, DocType, PdfShiftConfig


class TestDocType:
    """DocType enum has the 9 required members."""

    def test_has_all_members(self):
        expected = {
            "MATRIX",
            "ASSESSMENT",
            "FRIA",
            "DPIA",
            "ANNEX_IV",
            "EU_AI_ACT_MAPPING",
            "UK_REGULATORY_PACK",
            "SOC2",
            "ACR",
        }
        actual = {m.name for m in DocType}
        assert actual == expected

    def test_values_uppercase(self):
        for member in DocType:
            assert member.value == member.name


class TestChromeContext:
    """ChromeContext dataclass is frozen and has all required fields."""

    def test_is_frozen(self):
        ctx = ChromeContext(
            doc_type=DocType.FRIA,
            practitioner_name="Jane Doe",
            client_org="Acme Corp",
            report_ref="FRIA-001",
            date="2026-05-05",
            title="FRIA Report",
            subtitle="Risk Assessment",
            disclaimer_text="Confidential",
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.title = "Changed"

    def test_default_sha256_hash_is_empty(self):
        ctx = ChromeContext(
            doc_type=DocType.MATRIX,
            practitioner_name="P",
            client_org="C",
            report_ref="R",
            date="2026-05-05",
            title="T",
            subtitle="S",
            disclaimer_text="D",
        )
        assert ctx.sha256_hash == ""

    def test_all_fields_present(self):
        ctx = ChromeContext(
            doc_type=DocType.ASSESSMENT,
            practitioner_name="Alice Smith",
            client_org="Beta Ltd",
            report_ref="ASSESS-042",
            date="2026-05-05",
            title="Assessment Report",
            subtitle="EU AI Act Compliance",
            disclaimer_text="Confidential. For internal use only.",
            sha256_hash="abc123",
            page_count=12,
            footer_text="Custom footer",
        )
        assert ctx.doc_type == DocType.ASSESSMENT
        assert ctx.practitioner_name == "Alice Smith"
        assert ctx.client_org == "Beta Ltd"
        assert ctx.report_ref == "ASSESS-042"
        assert ctx.date == "2026-05-05"
        assert ctx.title == "Assessment Report"
        assert ctx.subtitle == "EU AI Act Compliance"
        assert ctx.disclaimer_text == "Confidential. For internal use only."
        assert ctx.sha256_hash == "abc123"
        assert ctx.page_count == 12
        assert ctx.footer_text == "Custom footer"


class TestPdfShiftConfig:
    """PdfShiftConfig dataclass defaults match design requirements."""

    def test_defaults(self):
        config = PdfShiftConfig()
        assert config.landscape is False
        assert config.use_print is False
        assert config.format == "Letter"

    def test_is_frozen(self):
        config = PdfShiftConfig()
        with pytest.raises(dataclasses.FrozenInstanceError):
            config.landscape = True


# Import pytest for FrozenInstanceError detection
import pytest  # noqa: E402
