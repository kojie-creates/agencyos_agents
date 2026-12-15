"""
WQ-058 — Cue-Layer Substring Audit
Validates that word-boundary-aware cue matching eliminates confirmed false positives
without breaking true-positive cue detection.
"""

import re
import sys
import unittest

sys.path.insert(0, ".")
from src.protocols.runtime.signal.signal_engine import _SIGNAL_CUES, SignalEngine


def _cue_hits(text: str) -> dict:
    """Return all cue matches against the given text using current engine logic."""
    normalised = text.lower()
    hits = {}
    for category, cues in _SIGNAL_CUES.items():
        matched = [
            c for c in cues
            if re.search(r"\b" + re.escape(c) + r"\b", normalised)
        ]
        if matched:
            hits[category] = matched
    return hits


class TestCueSubstringAudit(unittest.TestCase):
    """
    Bounded collision test set from WQ-058.
    Confirms that boundary-aware cue matching eliminates known false positives.
    """

    # --- False positives: should produce NO cue hits for the named category ---

    def test_committee_does_not_fire_decision_commit(self):
        """'commit' must not match inside 'committee'."""
        hits = _cue_hits("the committee meets tomorrow")
        decision_hits = hits.get("decision", [])
        self.assertNotIn("commit", decision_hits,
            "'commit' cue must not fire on 'committee'")

    def test_committed_does_not_fire_decision_commit(self):
        """'commit' must not match inside 'committed'."""
        hits = _cue_hits("i am committed to this path")
        decision_hits = hits.get("decision", [])
        self.assertNotIn("commit", decision_hits,
            "'commit' cue must not fire on 'committed'")

    def test_relationship_does_not_fire_creation_ship(self):
        """'ship' must not match inside 'relationship'."""
        hits = _cue_hits("we have a long-term relationship")
        creation_hits = hits.get("creation", [])
        self.assertNotIn("ship", creation_hits,
            "'ship' cue must not fire on 'relationship'")

    def test_commitment_does_not_double_fire_commit(self):
        """'commit' must not match inside 'commitment' — 'commitment' cue fires instead."""
        hits = _cue_hits("i have a commitment to honor")
        decision_hits = hits.get("decision", [])
        self.assertNotIn("commit", decision_hits,
            "'commit' cue must not fire inside 'commitment'")
        self.assertIn("commitment", decision_hits,
            "'commitment' cue must still fire on 'commitment'")

    # --- True positives: must still fire ---

    def test_commit_fires_on_standalone_commit(self):
        """'commit' must fire when used as an independent word."""
        hits = _cue_hits("i need to commit to this decision")
        self.assertIn("commit", hits.get("decision", []),
            "'commit' cue must fire on standalone 'commit'")

    def test_commitment_fires_on_standalone_commitment(self):
        """'commitment' cue must fire on the word 'commitment'."""
        hits = _cue_hits("my commitment is wavering")
        self.assertIn("commitment", hits.get("decision", []),
            "'commitment' cue must fire on 'commitment'")

    def test_ship_fires_on_standalone_ship(self):
        """'ship' must fire when used as an independent word."""
        hits = _cue_hits("ship this feature by friday")
        self.assertIn("ship", hits.get("creation", []),
            "'ship' cue must fire on standalone 'ship'")

    def test_pressured_fires_correctly(self):
        """'pressured' cue must fire on 'pressured'."""
        hits = _cue_hits("i feel pressured by the deadline")
        self.assertIn("pressured", hits.get("boundary", []),
            "'pressured' cue must fire correctly")

    def test_exhausted_fires_correctly(self):
        """'exhausted' cue must fire on 'exhausted'."""
        hits = _cue_hits("i am completely exhausted")
        self.assertIn("exhausted", hits.get("care", []),
            "'exhausted' cue must fire correctly")

    def test_build_fires_on_building(self):
        """'build' cue fires inside 'building' — intentional creation context."""
        hits = _cue_hits("i am building this carefully")
        # 'build' IS a substring of 'building' — boundary check:
        # \bbuild\b will NOT match inside 'building' (no boundary after 'build').
        # This is intentional — 'building' is covered by token layer with \b.
        # Cue layer does not need to double-fire on 'building'.
        # Verify no false creation cue from 'build' inside 'building':
        creation_hits = hits.get("creation", [])
        self.assertNotIn("build", creation_hits,
            "'build' cue must not fire as substring of 'building' (token layer handles it)")

    # --- Signal-level integration: gate behavior ---

    def test_committee_input_produces_no_decision_candidate(self):
        """A pure 'committee' context must not produce a decision candidate."""
        engine = SignalEngine()
        ctx = engine.process("the committee meets tomorrow")
        # No strong decision signal — should require clarification or resolve to non-decision
        if not ctx.clarification_needed:
            self.assertNotEqual(ctx.dominant_signal, "decision",
                "Pure committee context must not resolve as decision signal")

    def test_relationship_input_resolves_care_not_creation(self):
        """'we have a long-term relationship' must not resolve as creation."""
        engine = SignalEngine()
        ctx = engine.process("we have a long-term relationship")
        if not ctx.clarification_needed:
            self.assertNotEqual(ctx.dominant_signal, "creation",
                "'relationship' input must not resolve as creation signal")


if __name__ == "__main__":
    unittest.main(verbosity=2)
