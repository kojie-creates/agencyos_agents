"""
Tests for RedactionPipeline — WQ-UNI-222
=========================================
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.reporting.redaction_pipeline import RedactionPipeline
from src.protocols.runtime.reporting.schemas import RedactionMetadata


class TestRedactionPipeline:
    """Tests for WQ-UNI-194 redaction integration."""

    def test_redact_report_returns_tuple(self):
        payload = {
            "report_id": "r1",
            "org_id": "acme",
            "region": "US-CA",
            "jurisdiction": "US-CA",
            "summary": {"total": 10},
        }
        result = RedactionPipeline.redact_report(payload)
        assert isinstance(result, tuple)
        assert len(result) == 2
        redacted_payload, metadata = result
        assert isinstance(redacted_payload, dict)
        assert isinstance(metadata, RedactionMetadata)

    def test_redacted_payload_is_dict(self):
        payload = {
            "report_type": "compliance_posture",
            "report_id": "r1",
        }
        redacted_payload, _ = RedactionPipeline.redact_report(payload)
        assert isinstance(redacted_payload, dict)

    def test_correlation_hash_returned(self):
        payload = {
            "report_id": "r1",
            "org_id": "acme",
        }
        _, metadata = RedactionPipeline.redact_report(payload)
        assert metadata.correlation_hash is not None
        assert len(metadata.correlation_hash) == 64  # SHA-256 hex

    def test_metadata_counts_are_non_negative(self):
        payload = {
            "report_id": "r1",
            "org_id": "acme",
        }
        _, metadata = RedactionPipeline.redact_report(payload)
        assert metadata.hashed_count >= 0
        assert metadata.dropped_count >= 0
        assert metadata.retained_count >= 0
