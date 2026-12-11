"""
WQ-059 — context Signal Validation Suite: Charged-Moment Entry Validation
Tests that natural, emotionally-charged language correctly resolves to the
expected dominant signal using the phrase-layer scoring introduced in WQ-056/057.

5 scenarios (one per signal category) validated informally before formalization.
"""

import sys
import unittest

sys.path.insert(0, ".")
from src.protocols.runtime.signal.signal_engine import SignalEngine


class TestChargedMomentEntry(unittest.TestCase):
    """
    Validates that charged-moment inputs resolve cleanly to their intended
    signal without requiring clarification.  Each scenario uses phrase-layer
    language that must produce a dominant signal, not a clarification request.
    """

    def setUp(self):
        self.engine = SignalEngine()

    def test_charged_boundary_resolves(self):
        """
        Strong boundary phrase-layer input must resolve as boundary.
        Input uses: 'dismissed everything i said', 'don't know how to respond'.
        """
        ctx = self.engine.process(
            "they dismissed everything i said and i don't know how to respond"
        )
        self.assertFalse(
            ctx.clarification_needed,
            "Charged boundary input must not require clarification",
        )
        self.assertEqual(
            ctx.dominant_signal,
            "boundary",
            "Charged boundary input must resolve as boundary",
        )

    def test_charged_decision_resolves(self):
        """
        Strong decision phrase-layer input must resolve as decision.
        Input uses: 'i keep going back and forth', 'don't trust my own read'.
        """
        ctx = self.engine.process(
            "i keep going back and forth and i don't trust my own read on this"
        )
        self.assertFalse(
            ctx.clarification_needed,
            "Charged decision input must not require clarification",
        )
        self.assertEqual(
            ctx.dominant_signal,
            "decision",
            "Charged decision input must resolve as decision",
        )

    def test_charged_creation_resolves(self):
        """
        Strong creation phrase-layer input must resolve as creation.
        Input uses: 'keep starting and stopping', 'can't get traction'.
        """
        ctx = self.engine.process(
            "i keep starting and stopping on this — i just can't get traction"
        )
        self.assertFalse(
            ctx.clarification_needed,
            "Charged creation input must not require clarification",
        )
        self.assertEqual(
            ctx.dominant_signal,
            "creation",
            "Charged creation input must resolve as creation",
        )

    def test_charged_care_resolves(self):
        """
        Strong care phrase-layer input must resolve as care.
        Input uses: 'i'm exhausted', 'completely drained', 'i need a break'.
        """
        ctx = self.engine.process(
            "i'm exhausted and completely drained — i need a break from all of this"
        )
        self.assertFalse(
            ctx.clarification_needed,
            "Charged care input must not require clarification",
        )
        self.assertEqual(
            ctx.dominant_signal,
            "care",
            "Charged care input must resolve as care",
        )

    def test_charged_insight_resolves(self):
        """
        Strong insight phrase-layer input must resolve as insight.
        Input uses: 'something feels fundamentally off', 'been thinking about this wrong'.
        """
        ctx = self.engine.process(
            "something feels fundamentally off — i've been thinking about this wrong the whole time"
        )
        self.assertFalse(
            ctx.clarification_needed,
            "Charged insight input must not require clarification",
        )
        self.assertEqual(
            ctx.dominant_signal,
            "insight",
            "Charged insight input must resolve as insight",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
