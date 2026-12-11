"""
WQ-059 — context Signal Validation Suite: Care / Insight Boundary
Tests the care-vs-insight disambiguation rule in _read_signal():

  When both care and insight score non-zero:
    - presence of exhaustion/capacity language (_CARE_EXHAUSTION_CUES)
      reduces insight by 0.3, tipping the outcome toward care
    - absence of such language leaves insight to hold its scored position

9 boundary scenarios from the validated informal test set.
"""

import sys
import unittest

sys.path.insert(0, ".")
from src.protocols.runtime.signal.signal_engine import SignalEngine


class TestCareInsightBoundary(unittest.TestCase):
    """
    Validates care vs. insight disambiguation behavior across 9 boundary scenarios.
    Tests are grouped into two blocks:
      - Exhaustion present: care must win
      - Exhaustion absent: insight must hold
    """

    def setUp(self):
        self.engine = SignalEngine()

    # ------------------------------------------------------------------
    # Block A — Exhaustion language present: care must win (5 scenarios)
    # ------------------------------------------------------------------

    def test_pure_exhaustion_resolves_care(self):
        """
        Pure exhaustion/capacity language must resolve as care.
        No insight phrases present.
        """
        ctx = self.engine.process(
            "i'm exhausted and completely drained — i need a break from all of this"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "care",
                "Pure exhaustion input must resolve as care",
            )

    def test_exhaustion_plus_pattern_tips_care(self):
        """
        Exhaustion + pattern language must tip toward care, not insight.
        'exhausted' exhaustion cue overrides insight pattern signal.
        """
        ctx = self.engine.process(
            "i'm exhausted and i keep noticing this pattern but i can't keep going like this"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "care",
                "Exhaustion + pattern language must resolve as care, not insight",
            )

    def test_drained_plus_something_off_tips_care(self):
        """
        'completely drained' + 'something feels off' must tip toward care.
        'drained' is an exhaustion cue that overrides the insight phrase.
        """
        ctx = self.engine.process(
            "i'm completely drained and something feels off — i need to recover first"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "care",
                "'drained' exhaustion cue must tip care vs insight toward care",
            )

    def test_running_on_empty_overrides_single_insight_phrase(self):
        """
        'running on empty' must override a single insight phrase.
        After disambiguation (-0.3), a single insight phrase (0.4 → 0.1) falls
        below care (0.4) so care must dominate.
        'running on empty' is a _CARE_EXHAUSTION_CUES member.
        """
        ctx = self.engine.process(
            "i'm running on empty and something feels off about this"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "care",
                "'running on empty' exhaustion cue must tip toward care when insight has one phrase match",
            )

    def test_need_to_recover_overrides_rethink(self):
        """
        'need to recover' + 'rethink' must resolve as care.
        'need to recover' is an exhaustion cue; 'rethink' is an insight phrase.
        """
        ctx = self.engine.process(
            "i need to recover, i need to step back — i think i need to rethink this whole thing"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "care",
                "'need to recover' is an exhaustion cue and must tip toward care",
            )

    # ------------------------------------------------------------------
    # Block B — No exhaustion language: insight must hold (4 scenarios)
    # ------------------------------------------------------------------

    def test_pure_insight_resolves_insight(self):
        """
        Pure insight phrase-layer language without any exhaustion cues
        must resolve as insight.
        """
        ctx = self.engine.process(
            "something feels fundamentally off about how i've been seeing this"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "insight",
                "Pure insight input without exhaustion must resolve as insight",
            )

    def test_pattern_plus_misreading_no_exhaustion_resolves_insight(self):
        """
        Pattern recognition + misreading language without exhaustion
        must stay insight.
        """
        ctx = self.engine.process(
            "i'm realizing there's a pattern here and i've been misreading this situation"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "insight",
                "Pattern + misreading without exhaustion must resolve as insight",
            )

    def test_seeing_differently_no_exhaustion_resolves_insight(self):
        """
        'Seeing this differently' + structural framing without exhaustion
        must resolve as insight.
        """
        ctx = self.engine.process(
            "i'm seeing this differently now — the whole thing might be structured wrong"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "insight",
                "'seeing this differently' without exhaustion must resolve as insight",
            )

    def test_rethink_without_exhaustion_resolves_insight(self):
        """
        'Need to rethink' + 'been thinking wrong' without exhaustion cues
        must resolve as insight, not care.
        """
        ctx = self.engine.process(
            "i need to rethink this — i've been thinking about this wrong the whole time"
        )
        if not ctx.clarification_needed:
            self.assertEqual(
                ctx.dominant_signal,
                "insight",
                "Insight-only input without exhaustion context must resolve as insight",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
