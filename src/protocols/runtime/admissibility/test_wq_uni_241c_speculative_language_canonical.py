"""
WQ-UNI-241c — Identity check: all three consumers resolve the same pattern list.

Success criterion #4 from the ticket:
  "New test proves the three consumers resolve the same pattern list
   (e.g., identity check via shared import)."
"""

from __future__ import annotations

import runtime.admissibility.external_action_hold as _eah
import runtime.compliance.control_violation_writer as _cvw
import runtime.compliance.invariant.role_to_human_escalation as _rhe
from src.protocols.runtime.admissibility.speculative_language import SPECULATIVE_PATTERNS


def test_canonical_constant_is_tuple_of_nine_entries() -> None:
    assert isinstance(SPECULATIVE_PATTERNS, tuple)
    assert len(SPECULATIVE_PATTERNS) == 9


def test_all_consumers_resolve_same_pattern_list() -> None:
    """Each consumer module's _SPECULATIVE_PATTERNS is the canonical constant."""
    assert _eah._SPECULATIVE_PATTERNS is SPECULATIVE_PATTERNS
    assert _cvw._SPECULATIVE_PATTERNS is SPECULATIVE_PATTERNS
    assert _rhe._SPECULATIVE_PATTERNS is SPECULATIVE_PATTERNS


def test_all_consumers_identity_equal() -> None:
    """Cross-consumer equality: all three resolve the same object."""
    assert _eah._SPECULATIVE_PATTERNS is _cvw._SPECULATIVE_PATTERNS
    assert _cvw._SPECULATIVE_PATTERNS is _rhe._SPECULATIVE_PATTERNS
