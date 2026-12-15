"""Tests for OBEXGATE filename generation."""

from __future__ import annotations

import re

from src.protocols.runtime.reporting.chrome._context import DocType
from src.protocols.runtime.reporting.chrome._filename import generate_filename


class TestGenerateFilename:
    """Filename follows OBEXGATE_[DocType]_[client-slug]_[reportRef]_[YYYYMMDD].pdf."""

    PATTERN = re.compile(
        r"^OBEXGATE_([A-Z_]+)_([a-z0-9-]+)_([A-Za-z0-9_-]+)_(\d{8})\.pdf$"
    )

    def test_conforms_to_pattern(self):
        filename = generate_filename(DocType.MATRIX, "acme-corp", "MAT-001")
        assert self.PATTERN.match(filename)

    def test_includes_doc_type(self):
        filename = generate_filename(DocType.FRIA, "client-x", "FR-99")
        assert filename.startswith("OBEXGATE_FRIA_")

    def test_includes_client_slug(self):
        filename = generate_filename(DocType.ASSESSMENT, "my-client", "A-1")
        assert "_my-client_" in filename

    def test_includes_report_ref(self):
        filename = generate_filename(DocType.DPIA, "c", "DPIA-2026-001")
        assert "_DPIA-2026-001_" in filename

    def test_ends_with_date_and_pdf(self):
        filename = generate_filename(DocType.ANNEX_IV, "x", "r1")
        # Match: OBEXGATE_ANNEX_IV_x_r1_YYYYMMDD.pdf
        assert filename.endswith(".pdf")
        date_part = filename.replace(".pdf", "").split("_")[-1]
        assert len(date_part) == 8
        assert date_part.isdigit()

    def test_soc2_doc_type(self):
        filename = generate_filename(DocType.SOC2, "audit-client", "SOC-2026")
        assert filename.startswith("OBEXGATE_SOC2_")

    def test_acr_doc_type(self):
        filename = generate_filename(DocType.ACR, "gov-org", "ACR-01")
        assert filename.startswith("OBEXGATE_ACR_")

    def test_uk_pack_doc_type(self):
        filename = generate_filename(
            DocType.UK_REGULATORY_PACK, "uk-org", "UK-001"
        )
        assert filename.startswith("OBEXGATE_UK_REGULATORY_PACK_")

    def test_eu_mapping_doc_type(self):
        filename = generate_filename(
            DocType.EU_AI_ACT_MAPPING, "eu-client", "EU-MAP-1"
        )
        assert filename.startswith("OBEXGATE_EU_AI_ACT_MAPPING_")
