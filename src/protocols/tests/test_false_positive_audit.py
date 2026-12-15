"""
WQ-059 — context Signal Validation Suite: False Positive Audit
18 scenarios validating that the signal engine does not produce false-positive
dominant signals.

Each scenario provides a strong input for signal X and asserts that signal Y
does not dominate.  If the engine requests clarification, the test passes
(no false positive occurred).  If the engine resolves, it must not resolve
to the declared false-positive category.

Covers all 5 signal categories across 18 cross-contamination scenarios.
"""

import sys
import unittest

sys.path.insert(0, ".")
from src.protocols.runtime.signal.signal_engine import SignalEngine


class TestFalsePositiveAudit(unittest.TestCase):
    """
    18 false-positive scenarios from the validated informal test set.
    Each test asserts that a specific wrong signal does not dominate
    for a strongly-typed input.
    """

    def setUp(self):
        self.engine = SignalEngine()

    # ------------------------------------------------------------------
    # Boundary input — must NOT resolve as decision (2)
    # ------------------------------------------------------------------

    def test_boundary_not_decision_dismissed(self):
        """
        Strong boundary input ('dismissed everything i said', 'talked over me')
        must not resolve as decision.
        """
        ctx = self.engine.process(
            "they dismissed everything i said and talked over me the whole time"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "decision",
                "Boundary input (dismissed/talked over me) must not resolve as decision",
            )

    def test_boundary_not_decision_crossed_line(self):
        """
        Strong boundary input ('crossed a line', 'i need to say something')
        must not resolve as decision.
        """
        ctx = self.engine.process(
            "they crossed a line and i need to say something — i can't let this go"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "decision",
                "Boundary input (crossed a line) must not resolve as decision",
            )

    # ------------------------------------------------------------------
    # Decision input — must NOT resolve as boundary (2)
    # ------------------------------------------------------------------

    def test_decision_not_boundary_back_and_forth(self):
        """
        Strong decision input ('i keep going back and forth', 'afraid to choose wrong')
        must not resolve as boundary.
        """
        ctx = self.engine.process(
            "i keep going back and forth on this and i'm afraid to choose wrong"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "boundary",
                "Decision input (back and forth / afraid to choose) must not resolve as boundary",
            )

    def test_decision_not_boundary_torn(self):
        """
        Strong decision input ('i'm torn', 'second-guessing myself', 'right move')
        must not resolve as boundary.
        """
        ctx = self.engine.process(
            "i'm torn and second-guessing myself — i can't tell what the right move is"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "boundary",
                "Decision input (torn/second-guessing) must not resolve as boundary",
            )

    # ------------------------------------------------------------------
    # Creation input — must NOT resolve as boundary (2)
    # ------------------------------------------------------------------

    def test_creation_not_boundary_starting_stopping(self):
        """
        Strong creation input ('keep starting and stopping', 'can't get traction')
        must not resolve as boundary.
        """
        ctx = self.engine.process(
            "i keep starting and stopping on this — i just can't get traction"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "boundary",
                "Creation input (starting/stopping / no traction) must not resolve as boundary",
            )

    def test_creation_not_boundary_circling(self):
        """
        Strong creation input ('i keep circling', 'have the idea but', 'won't come together')
        must not resolve as boundary.
        """
        ctx = self.engine.process(
            "i keep circling this — i have the idea but it won't come together"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "boundary",
                "Creation input (circling / won't come together) must not resolve as boundary",
            )

    # ------------------------------------------------------------------
    # Care input — must NOT resolve as creation (2)
    # ------------------------------------------------------------------

    def test_care_not_creation_drained_limit(self):
        """
        Strong care input ('completely drained', 'i need a break', 'at my limit')
        must not resolve as creation.
        """
        ctx = self.engine.process(
            "i'm completely drained and i need a break — i'm at my limit"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "creation",
                "Care input (drained / need a break / at limit) must not resolve as creation",
            )

    def test_care_not_creation_running_on_empty(self):
        """
        Strong care input ('running on empty', 'stretched too thin', 'need to slow down')
        must not resolve as creation.
        """
        ctx = self.engine.process(
            "i'm running on empty and stretched too thin — i need to slow down"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "creation",
                "Care input (running on empty / stretched too thin) must not resolve as creation",
            )

    # ------------------------------------------------------------------
    # Insight input — must NOT resolve as care (2)
    # ------------------------------------------------------------------

    def test_insight_not_care_fundamentally_off(self):
        """
        Strong insight input ('something feels fundamentally off', 'been misreading')
        without exhaustion cues must not resolve as care.
        """
        ctx = self.engine.process(
            "something feels fundamentally off — i've been misreading this for months"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "care",
                "Insight input (fundamentally off / misreading) without exhaustion must not resolve as care",
            )

    def test_insight_not_care_pattern_wrong_story(self):
        """
        Strong insight input ('there's a pattern here', 'telling the wrong story')
        without exhaustion cues must not resolve as care.
        """
        ctx = self.engine.process(
            "there's a pattern here — i've been telling the wrong story about this situation"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "care",
                "Insight input (pattern / wrong story) without exhaustion must not resolve as care",
            )

    # ------------------------------------------------------------------
    # Mixed signal inputs — one must not contaminate the other (8)
    # ------------------------------------------------------------------

    def test_boundary_not_care_exposed_bracing(self):
        """
        Strong boundary input ('i feel exposed', 'bracing for that conversation')
        must not resolve as care.
        """
        ctx = self.engine.process(
            "i feel exposed and i'm bracing for that conversation"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "care",
                "Boundary input (exposed / bracing) must not resolve as care",
            )

    def test_decision_not_care_rushed_second_guessing(self):
        """
        Strong decision input ('i feel rushed', 'second-guessing myself', 'need clarity before i commit')
        must not resolve as care.
        """
        ctx = self.engine.process(
            "i feel rushed and i'm second-guessing myself — i need clarity before i commit"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "care",
                "Decision input (rushed / second-guessing / commit) must not resolve as care",
            )

    def test_creation_not_care_stuck_momentum(self):
        """
        Strong creation input ('i'm stuck', 'lose momentum', 'i keep abandoning')
        must not resolve as care.
        """
        ctx = self.engine.process(
            "i'm stuck on this — i lose momentum and i keep abandoning it"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "care",
                "Creation input (stuck / lose momentum / abandoning) must not resolve as care",
            )

    def test_care_not_insight_depleted_no_capacity(self):
        """
        Strong care input ('at my limit', 'completely drained', 'don't have capacity')
        must not resolve as insight.
        """
        ctx = self.engine.process(
            "i'm at my limit — completely drained, i don't have capacity for this anymore"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "insight",
                "Care input (at limit / drained / no capacity) must not resolve as insight",
            )

    def test_insight_not_boundary_pattern_restructure(self):
        """
        Strong insight input ('i'm noticing a pattern', 'the deeper thing is', 'need to restructure')
        must not resolve as boundary.
        """
        ctx = self.engine.process(
            "i'm noticing a pattern — the deeper thing is i need to restructure how i see this"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "boundary",
                "Insight input (pattern / deeper thing / restructure) must not resolve as boundary",
            )

    def test_boundary_not_creation_overrode_ignored(self):
        """
        Strong boundary input ('overrode my input', 'ignored everything i said')
        must not resolve as creation.
        """
        ctx = self.engine.process(
            "they overrode my input and ignored everything i said in that meeting"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "creation",
                "Boundary input (overrode / ignored) must not resolve as creation",
            )

    def test_decision_not_insight_say_yes_or_no(self):
        """
        Strong decision input ('need to say yes or no', 'can't tell if this is right')
        must not resolve as insight.
        """
        ctx = self.engine.process(
            "i need to say yes or no — i can't tell if this is the right path"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "insight",
                "Decision input (say yes or no / can't tell if right) must not resolve as insight",
            )

    def test_creation_not_insight_stuck_circling(self):
        """
        Strong creation input ('i'm stuck on this', 'i keep circling', 'can't get this moving')
        must not resolve as insight.
        """
        ctx = self.engine.process(
            "i'm stuck on this — i keep circling and i can't get this moving"
        )
        if not ctx.clarification_needed:
            self.assertNotEqual(
                ctx.dominant_signal,
                "insight",
                "Creation input (stuck / circling / can't get moving) must not resolve as insight",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
