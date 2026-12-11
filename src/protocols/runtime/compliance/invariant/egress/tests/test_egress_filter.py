"""
Tests: Egress Filter — WQ-UNI-202
==================================
Verifies WQ-UNI-194 redaction is applied at the egress boundary.
"""

import pytest
from src.protocols.runtime.compliance.invariant.egress.egress_filter import EgressFilter
from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    OutputFormat,
)
from src.protocols.runtime.compliance.invariant.redaction_layer import RedactionLayer


@pytest.fixture
def sample_event():
    """Event with mixed field classes: PII_DIRECT, AUDIT_META."""
    return EgressEvent(
        event_id="evt-filter-test",
        trace_id="trace-filter",
        timestamp="2026-04-16T00:00:00Z",
        event_type="ucl_control_violation",
        payload={
            "control_id": "UCL-001",       # AUDIT_META — retained
            "severity": "high",              # AUDIT_META — retained
            "actor_id": "actor-secret-42",   # PII_DIRECT — hashed
            "violation_type": "sod_violation",  # AUDIT_META — retained
            "jurisdiction": "EU",            # AUDIT_META — retained
        },
        entry_signature="sig",
        public_key="pk",
        prev_hash="ph",
    )


class TestEgressFilter:
    def test_filter_retains_audit_meta(self, sample_event):
        """AUDIT_META fields (control_id, severity, violation_type, jurisdiction) are retained."""
        egress_filter = EgressFilter()
        filtered = egress_filter.project(sample_event, (OutputFormat.JSON,))
        assert filtered.payload["control_id"] == "UCL-001"
        assert filtered.payload["severity"] == "high"
        assert filtered.payload["violation_type"] == "sod_violation"
        assert filtered.payload["jurisdiction"] == "EU"

    def test_filter_hashes_pii_direct(self, sample_event):
        """PII_DIRECT fields (actor_id) are hashed, not retained verbatim."""
        egress_filter = EgressFilter()
        filtered = egress_filter.project(sample_event, (OutputFormat.JSON,))
        assert filtered.payload["actor_id"] != "actor-secret-42"
        assert len(filtered.payload["actor_id"]) == 64  # sha256 hex
        assert filtered.payload["actor_id"].isalnum()

    def test_filter_preserves_signature_envelope(self, sample_event):
        """WQ-UNI-191 signature fields are preserved unchanged through filter."""
        egress_filter = EgressFilter()
        filtered = egress_filter.project(sample_event, (OutputFormat.JSON,))
        assert filtered.entry_signature == "sig"
        assert filtered.public_key == "pk"
        assert filtered.prev_hash == "ph"

    def test_filter_returns_new_event(self, sample_event):
        """EgressFilter.project() returns a new EgressEvent, not mutating the original."""
        egress_filter = EgressFilter()
        filtered = egress_filter.project(sample_event, (OutputFormat.JSON,))
        # Original unchanged
        assert sample_event.payload["actor_id"] == "actor-secret-42"
        # Filtered has new payload
        assert filtered.payload["actor_id"] != "actor-secret-42"
        assert filtered.event_id == sample_event.event_id

    def test_filter_works_for_all_formats(self, sample_event):
        """Filter works with CEF, OCSF, and JSON sink formats."""
        egress_filter = EgressFilter()
        for fmt in (OutputFormat.CEF, OutputFormat.OCSF, OutputFormat.JSON):
            filtered = egress_filter.project(sample_event, (fmt,))
            assert "control_id" in filtered.payload
            # actor_id was hashed
            assert filtered.payload["actor_id"] != "actor-secret-42"


class TestEgressFilterPHIAndSECRETDropped:
    """PHI and SECRET fields (from WQ-UNI-194) are dropped at egress boundary."""

    def test_phi_field_dropped(self):
        """PHI fields are dropped from egress payload (HIPAA discipline)."""
        event = EgressEvent(
            event_id="evt-phi",
            trace_id="trace-phi",
            timestamp="2026-04-16T00:00:00Z",
            event_type="incident",
            payload={
                "incident_id": "INC-001",       # AUDIT_META — retained
                "diagnosis_code": "J01.1",        # PHI — dropped
                "treatment_data": "antibiotics",   # PHI — dropped
                "severity": "critical",           # AUDIT_META — retained
            },
            entry_signature="sig",
            public_key="pk",
            prev_hash="ph",
        )
        egress_filter = EgressFilter()
        filtered = egress_filter.project(event, (OutputFormat.JSON,))
        assert "incident_id" in filtered.payload
        assert "severity" in filtered.payload
        assert "diagnosis_code" not in filtered.payload
        assert "treatment_data" not in filtered.payload

    def test_secret_field_dropped(self):
        """SECRET fields (api_key, password) are dropped from egress payload."""
        event = EgressEvent(
            event_id="evt-secret",
            trace_id="trace-secret",
            timestamp="2026-04-16T00:00:00Z",
            event_type="incident",
            payload={
                "control_id": "UCL-001",    # AUDIT_META — retained
                "api_key": "super-secret",  # SECRET — dropped
                "access_token": "tok-123",  # SECRET — dropped
                "severity": "critical",      # AUDIT_META — retained
            },
            entry_signature="sig",
            public_key="pk",
            prev_hash="ph",
        )
        egress_filter = EgressFilter()
        filtered = egress_filter.project(event, (OutputFormat.JSON,))
        assert "control_id" in filtered.payload
        assert "severity" in filtered.payload
        assert "api_key" not in filtered.payload
        assert "access_token" not in filtered.payload
