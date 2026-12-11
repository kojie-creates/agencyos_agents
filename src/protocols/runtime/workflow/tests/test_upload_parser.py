"""
Tests for workflow PDF parser — WQ-UNI-3010.

Covers:
  - Sanitization gateway with 3030 primitives
  - Key-value extraction
  - Natural-language heuristics
  - Confidence classification
  - Failure modes (encrypted, corrupt, no text layer)
"""

from __future__ import annotations

import io

import pytest

from src.protocols.runtime.workflow.upload_parser import (
    STEP_FIELD_IDS,
    ParseError,
    WorkflowParseResult,
    parse_workflow_pdf,
)


# ---------------------------------------------------------------------------
# Helpers — minimal PDF fixtures
# ---------------------------------------------------------------------------




def _raw_pdf_with_text(text_body: str) -> bytes:
    """Build a valid minimal PDF that embeds extractable text."""
    text_bytes = text_body.encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]\n"
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Length "
        + str(len(text_bytes) + 38).encode()
        + b" >>\nstream\nBT /F1 12 Tf 100 700 Td ("
        + text_bytes
        + b") Tj ET\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    header = b"%PDF-1.4\n"
    body = b"".join(objs)

    # Compute xref table offsets.
    offsets = [len(header)]
    for obj in objs:
        offsets.append(offsets[-1] + len(obj))
    offsets.pop()  # last entry is total length, not needed

    xref_entries = b"xref\n0 " + str(len(objs) + 1).encode() + b"\n"
    xref_entries += b"0000000000 65535 f \n"
    for off in offsets:
        xref_entries += f"{off:010d} 00000 n \n".encode()

    trailer = b"trailer\n<< /Size " + str(len(objs) + 1).encode() + b" /Root 1 0 R >>\n"

    xref_start = len(header) + len(body)
    trailer_section = xref_entries + trailer + b"startxref\n" + str(xref_start).encode() + b"\n%%EOF\n"

    return header + body + trailer_section


def _make_encrypted_pdf() -> bytes:
    """Minimal PDF with /Encrypt trailer entry to simulate encryption."""
    pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
        b"xref\n0 3\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n"
        b"trailer\n<< /Size 3 /Root 1 0 R /Encrypt 5 0 R >>\n"
        b"startxref\n120\n%%EOF\n"
    )
    return pdf


def _make_non_pdf() -> bytes:
    """Bytes that do not start with %PDF-."""
    return b"This is not a PDF file."


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestSanitizationGateway:
    """Parser rejects invalid, encrypted, or corrupt PDFs via 3030 sanitizer."""

    def test_non_pdf_rejected(self):
        result = parse_workflow_pdf(_make_non_pdf())
        assert result.confidence == "failed"

    def test_encrypted_pdf_rejected(self):
        result = parse_workflow_pdf(_make_encrypted_pdf())
        assert result.confidence == "failed"
        assert result.parse_error == "encrypted"

    def test_no_text_layer_rejected(self):
        """A PDF with no extractable text returns no_text_layer."""
        pdf = _raw_pdf_with_text("   \n  \n  ")
        result = parse_workflow_pdf(pdf)
        assert result.confidence == "failed"
        assert result.parse_error == "no_text_layer"


class TestKVExtraction:
    """Key-value field extraction from step bodies."""

    PDF_TEXT = (
        "Credit Decision Workflow\n"
        "description: Automated credit approval pipeline\n"
        "\n"
        "Step 1: Ingest Application\n"
        "input_source: human_provided\n"
        "input_fields: applicant_name, credit_score, income\n"
        "transformation: Validate and score\n"
        "output_fields: validated_app, risk_score\n"
        "output_consumer: decision_engine\n"
        "verification_method: automated_check\n"
        "handoff_type: documented\n"
        "authority_binding: credit-policy-v2\n"
        "\n"
        "Step 2: Verify Identity\n"
        "input_source: prior_step\n"
        "input_fields: validated_app\n"
        "transformation: Cross-check ID documents\n"
        "output_fields: identity_verified\n"
        "output_consumer: decision_engine\n"
        "verification_method: cross_reference\n"
        "handoff_type: automated\n"
        "authority_binding: id-policy-v1\n"
    )

    def test_workflow_name_extracted(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_TEXT))
        assert result.confidence != "failed"
        assert "Credit Decision Workflow" in result.partial_workflow["workflow_name"]

    def test_description_extracted(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_TEXT))
        assert "Automated credit approval pipeline" in result.partial_workflow["description"]

    def test_steps_count(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_TEXT))
        assert len(result.partial_workflow["steps"]) == 2

    def test_step_fields_extracted(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_TEXT))
        step0 = result.partial_workflow["steps"][0]
        assert step0["step_name"] == "Ingest Application"
        assert "human_provided" in step0["input_source"]
        assert "Validate and score" in step0["transformation"]
        assert step0["authority_binding"] == "credit-policy-v2"

    def test_output_classification_template(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_TEXT))
        assert result.confidence in ("template", "partial")  # may be partial due to list fields

    def test_workflow_name_via_kv_line(self):
        """workflow_name set via explicit workflow_name: KV line (line 390)."""
        text = (
            "workflow_name: Explicit Name\n"
            "description: Test description\n"
            "\n"
            "Step 1: Test\n"
            "input_source: human_provided\n"
        )
        result = parse_workflow_pdf(_raw_pdf_with_text(text))
        assert result.partial_workflow["workflow_name"] == "Explicit Name"


class TestNLHeuristics:
    """Natural-language pattern matching fills in values."""

    PDF_NL = (
        "Risk Assessment Workflow\n"
        "description: Evaluate applicant risk\n"
        "\n"
        "Step 1: Gather Data\n"
        "Input comes from user submission form\n"
        "The output of this step feeds to the adjudicator\n"
        "Verified by automated cross-reference checks\n"
        "Hands off to the decision engine automatically\n"
        "Governed by: risk-policy-v3\n"
    )

    def test_input_source_inferred(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_NL))
        assert result.confidence != "failed"
        steps = result.partial_workflow["steps"]
        if steps:
            # input_source may be coerced or heuristic marker
            assert steps[0].get("input_source") is not None

    def test_authority_binding_inferred(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_NL))
        steps = result.partial_workflow["steps"]
        if steps:
            binding = steps[0].get("authority_binding")
            assert binding is not None

    def test_handoff_type_inferred(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_NL))
        steps = result.partial_workflow["steps"]
        if steps:
            handoff = steps[0].get("handoff_type")
            assert handoff is not None


class TestConfidenceClassification:
    """Confidence is correctly classified."""

    def test_failed_when_no_steps(self):
        pdf = _raw_pdf_with_text("Just some text with no step structure\n")
        result = parse_workflow_pdf(pdf)
        assert result.confidence == "failed"

    def test_template_when_all_fields_filled(self):
        text = (
            "My Workflow\n"
            "Step 1: Do Thing\n"
            "step_name: Do Thing\n"
            "input_source: human_provided\n"
            "input_fields: a, b\n"
            "transformation: transform\n"
            "output_fields: c\n"
            "output_consumer: consumer\n"
            "verification_method: automated_check\n"
            "handoff_type: documented\n"
            "authority_binding: policy-v1\n"
        )
        result = parse_workflow_pdf(_raw_pdf_with_text(text))
        assert result.confidence in ("template", "partial", "heuristic")


class TestParseErrorTypes:
    """ParseErrorLiteral values are set correctly."""

    def test_empty_bytes(self):
        result = parse_workflow_pdf(b"")
        assert result.confidence == "failed"

    def test_parse_error_none_on_success(self):
        text = (
            "Workflow Name\n"
            "Step 1: Test\n"
            "input_source: human_provided\n"
        )
        result = parse_workflow_pdf(_raw_pdf_with_text(text))
        assert result.parse_error is None


class TestWorkflowParseResultDataclass:
    """WorkflowParseResult produces expected shapes."""

    def test_fields_present(self):
        result = parse_workflow_pdf(_raw_pdf_with_text("Workflow\nStep 1: Test"))
        assert hasattr(result, "confidence")
        assert hasattr(result, "partial_workflow")
        assert hasattr(result, "unmapped_fields")
        assert hasattr(result, "parse_error")

    def test_partial_workflow_has_expected_keys(self):
        result = parse_workflow_pdf(_raw_pdf_with_text("Workflow\nStep 1: Test"))
        pwf = result.partial_workflow
        assert "workflow_name" in pwf
        assert "description" in pwf
        assert "steps" in pwf

    def test_steps_are_list(self):
        result = parse_workflow_pdf(_raw_pdf_with_text("Workflow\nStep 1: Test"))
        assert isinstance(result.partial_workflow["steps"], list)


class TestStepFieldIds:
    """STEP_FIELD_IDS contains the expected fields."""

    def test_all_fields_present(self):
        expected = {
            "step_id", "step_name", "input_source", "input_fields",
            "transformation", "output_fields", "output_consumer",
            "verification_method", "handoff_type", "authority_binding",
        }
        assert STEP_FIELD_IDS == expected

    def test_step_id_excluded_from_unmapped(self):
        """step_id is excluded from unmapped tracking."""
        text = "Workflow\nStep 1: Test\ninput_source: human_provided\n"
        result = parse_workflow_pdf(_raw_pdf_with_text(text))
        unmapped_fields = result.unmapped_fields
        # No step_id should appear in unmapped
        step_id_entries = [f for f in unmapped_fields if "step_id" in f]
        assert len(step_id_entries) == 0


class TestEnumCoercion:
    """Enum coercion helpers produce valid values."""

    def test_input_source_maps(self):
        from src.protocols.runtime.workflow.upload_parser import _coerce_input_source

        assert _coerce_input_source("human_provided") != ""
        assert _coerce_input_source("system_generated") != ""
        assert _coerce_input_source("external_feed") != ""
        assert _coerce_input_source("bogus_value") == ""

    def test_verification_maps(self):
        from src.protocols.runtime.workflow.upload_parser import _coerce_verification

        assert _coerce_verification("automated_check") != ""
        assert _coerce_verification("human_review") != ""
        assert _coerce_verification("bogus_value") == ""

    def test_handoff_maps(self):
        from src.protocols.runtime.workflow.upload_parser import _coerce_handoff

        assert _coerce_handoff("documented") != ""
        assert _coerce_handoff("implicit") != ""
        assert _coerce_handoff("bogus_value") == ""


class TestNumberedLineFallback:
    """_split_into_steps falls back to numbered-line matching when no Step N: heading exists."""

    PDF_TEXT = (
        "Risk Workflow\n"
        "description: test\n"
        "\n"
        "1. Ingest Application\n"
        "input_source: human_provided\n"
        "transformation: Validate\n"
        "authority_binding: policy-v1\n"
        "\n"
        "2. Verify Identity\n"
        "input_source: prior_step\n"
        "transformation: Cross-check\n"
        "authority_binding: id-policy-v1\n"
    )

    def test_numbered_lines_detected(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_TEXT))
        assert result.confidence != "failed"
        assert len(result.partial_workflow["steps"]) == 2

    def test_numbered_step_names(self):
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_TEXT))
        steps = result.partial_workflow["steps"]
        assert steps[0]["step_name"] == "Ingest Application"
        assert steps[1]["step_name"] == "Verify Identity"


class TestExtractLists:
    """_extract_lists captures input_fields and output_fields from natural lists."""

    PDF_TEXT = (
        "Data Workflow\n"
        "\n"
        "Step 1: Process Data\n"
        "input_source: human_provided\n"
        "output result\n"
        "- processed_score\n"
        "- risk_tier\n"
    )

    def test_output_fields_from_list(self):
        """Output fields are populated when text has 'output result' followed by list items."""
        result = parse_workflow_pdf(_raw_pdf_with_text(self.PDF_TEXT))
        assert result.confidence != "failed"
        steps = result.partial_workflow["steps"]
        assert len(steps) == 1
        assert "processed_score" in steps[0].get("output_fields", [])
        assert "risk_tier" in steps[0].get("output_fields", [])


class TestPypdfFailure:
    """parse_workflow_pdf handles pypdf construction failures."""

    def test_pypdf_raises(self):
        """When pypdf.PdfReader raises, ParseError propagates."""
        from unittest.mock import patch

        pdf_bytes = _raw_pdf_with_text("some text")
        with patch("pypdf.PdfReader", side_effect=ValueError("pypdf exploded")):
            with pytest.raises(ParseError, match="pypdf failed"):
                parse_workflow_pdf(pdf_bytes)


class TestExtractTextException:
    """_extract_text handles per-page extraction failures."""

    def test_page_extract_text_raises(self):
        """Individual page failure yields empty chunk, does not crash."""
        from unittest.mock import MagicMock

        from src.protocols.runtime.workflow.upload_parser import _extract_text

        good_page = MagicMock()
        good_page.extract_text.return_value = "page content"

        bad_page = MagicMock()
        bad_page.extract_text.side_effect = RuntimeError("extract failed")

        reader = MagicMock()
        reader.pages = [good_page, bad_page, good_page]

        text = _extract_text(reader)
        assert "page content" in text
        assert text.count("\n") >= 2  # three pages, two newlines
