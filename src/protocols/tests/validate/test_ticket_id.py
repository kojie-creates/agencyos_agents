"""Tests for the canonical lifecycle ticket-id pattern (WQ-TOOL-001).

Covers the widening (alpha-suffixed ids), the original verify_artifacts bug, the
no-regression digit case, and the single-source-of-truth wiring across the 3 validators.
"""
from __future__ import annotations

import pytest

from tools.validate.ticket_id import TICKET_ID_RE, extract_ticket_id


@pytest.mark.parametrize("ticket", [
    "WQ-UNI-3479",        # digit suffix (regression-safe)
    "WQ-INTEL-A1b",       # alpha+digit+alpha (the bug)
    "WQ-INTEL-A2",        # alpha+digit
    "WQ-INTEL-UMBRELLA",  # alpha-only suffix
    "WQ-CC-007",          # short family + zero-padded
    "WQ-DISCO-P2b",       # mixed
    "MOCK-JW-008",        # MOCK prefix
])
def test_matches_all_id_shapes(ticket):
    assert extract_ticket_id(ticket) == ticket


def test_extract_from_handoff_filename_the_original_bug():
    # verify_artifacts._ticket_id fed this exact name and got None pre-fix.
    assert extract_ticket_id("WQ-INTEL-A1b_architect_design.md") == "WQ-INTEL-A1b"
    assert extract_ticket_id("WQ-UNI-3479_engineering_to_qa.md") == "WQ-UNI-3479"


@pytest.mark.parametrize("text", ["no ticket here", "", "WQ--3", "lowercase-wq-uni-1"])
def test_non_ticket_text_returns_none(text):
    assert extract_ticket_id(text) is None


def test_suffix_terminates_at_underscore():
    # must not swallow the trailing _architect into the id
    assert extract_ticket_id("see WQ-INTEL-A2_final_report.md now") == "WQ-INTEL-A2"


class TestSingleSourceOfTruth:
    """R2: all 3 validators import the canonical pattern, not a private copy."""

    def test_verify_artifacts_uses_canonical_extractor(self):
        from tools.validate import verify_artifacts, ticket_id
        assert verify_artifacts.extract_ticket_id is ticket_id.extract_ticket_id

    def test_structural_sanity_uses_canonical_regex(self):
        from tools.validate import structural_sanity, ticket_id
        assert structural_sanity.TICKET_ID_RE is ticket_id.TICKET_ID_RE

    def test_handoff_complete_uses_canonical_pattern(self):
        from tools.validate import handoff_complete, ticket_id
        assert handoff_complete.TICKET_ID_PATTERN == ticket_id.TICKET_ID_PATTERN
