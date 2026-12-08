"""
WQ-202 — Test Compression Fields on MemoryEventConstructionGate

Validates that optional compression fields (compression_marker, compressed_range)
are correctly validated when present and do not affect existing events when absent.
"""

import pytest
from .construction_gates import (
    MemoryEventConstructionGate,
    INVALID_COMPRESSION_MARKER,
    MISSING_COMPRESSED_RANGE,
    INVALID_COMPRESSED_RANGE,
)


def _valid_memory_event(**overrides):
    """Build a valid memory event with all required fields."""
    event = {
        "what": "candidate formed",
        "when": "2025-04-05T14:30:00Z",
        "why": "formation successful",
        "who": ["claude"],
        "where": "candidate_formation",
        "how": "construction_gates.validate()",
        "memory_admissibility_marker": {
            "admissible": True,
            "source_turn_id": "turn_5",
            "admitted_at": "2025-04-05T14:30:00Z",
            "authority_class": "context",
        },
    }
    event.update(overrides)
    return event


class TestWQ202CompressionFields:
    """Tests for WQ-202 compression field validation on MemoryEventConstructionGate."""

    def setup_method(self):
        self.gate = MemoryEventConstructionGate()

    def test_event_without_compression_fields_passes(self):
        """Normal memory event without compression fields passes unchanged."""
        event = _valid_memory_event()
        result = self.gate.validate(event)
        assert result.ok is True

    def test_valid_compression_marker_and_range_passes(self):
        """Event with valid compression_marker + compressed_range passes."""
        event = _valid_memory_event(
            compression_marker="summary",
            compressed_range={
                "start": "2025-04-01T00:00:00Z",
                "end": "2025-04-05T00:00:00Z",
                "source_count": 5,
            },
        )
        result = self.gate.validate(event)
        assert result.ok is True

    def test_compression_marker_without_compressed_range_rejected(self):
        """Event with compression_marker but no compressed_range is rejected."""
        event = _valid_memory_event(compression_marker="summary")
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == MISSING_COMPRESSED_RANGE

    def test_compressed_range_without_compression_marker_rejected(self):
        """Event with compressed_range but no compression_marker is rejected."""
        event = _valid_memory_event(
            compressed_range={
                "start": "2025-04-01T00:00:00Z",
                "end": "2025-04-05T00:00:00Z",
                "source_count": 5,
            },
        )
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == MISSING_COMPRESSED_RANGE

    def test_invalid_compression_marker_value_rejected(self):
        """Event with invalid compression_marker value is rejected."""
        event = _valid_memory_event(
            compression_marker="archive",
            compressed_range={
                "start": "2025-04-01T00:00:00Z",
                "end": "2025-04-05T00:00:00Z",
                "source_count": 5,
            },
        )
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == INVALID_COMPRESSION_MARKER

    def test_compressed_range_missing_source_count_rejected(self):
        """Event with compressed_range missing source_count is rejected."""
        event = _valid_memory_event(
            compression_marker="summary",
            compressed_range={
                "start": "2025-04-01T00:00:00Z",
                "end": "2025-04-05T00:00:00Z",
                # source_count missing
            },
        )
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == INVALID_COMPRESSED_RANGE
        assert "compressed_range.source_count" in result.missing_fields

    def test_source_count_zero_rejected(self):
        """Event with source_count = 0 is rejected."""
        event = _valid_memory_event(
            compression_marker="summary",
            compressed_range={
                "start": "2025-04-01T00:00:00Z",
                "end": "2025-04-05T00:00:00Z",
                "source_count": 0,
            },
        )
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == INVALID_COMPRESSED_RANGE
        assert "compressed_range.source_count" in result.missing_fields

    def test_source_count_negative_rejected(self):
        """Event with source_count = -1 is rejected."""
        event = _valid_memory_event(
            compression_marker="summary",
            compressed_range={
                "start": "2025-04-01T00:00:00Z",
                "end": "2025-04-05T00:00:00Z",
                "source_count": -1,
            },
        )
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == INVALID_COMPRESSED_RANGE
        assert "compressed_range.source_count" in result.missing_fields
