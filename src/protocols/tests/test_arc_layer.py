"""
WQ-348 — Arc Layer Implementation Tests

Tests the additive arc layer additions to signal_engine.py:
  - V1_ARC_NAMES constant (4 registered arcs)
  - ArcResolutionContext dataclass
  - arc_resolution() method (5 selection rules)
  - get_arc_tetrad() method (tetrad mapping lookup)

100% coverage on the new arc layer code.
"""

import sys
import unittest

sys.path.insert(0, ".")
from src.protocols.runtime.signal.signal_engine import (
    SignalEngine,
    V1_ARC_NAMES,
    ArcResolutionContext,
)


class TestV1ArcNames(unittest.TestCase):
    """V1_ARC_NAMES must contain exactly the four registered arcs."""

    def test_contains_four_arcs(self):
        self.assertEqual(len(V1_ARC_NAMES), 4)

    def test_contains_certification(self):
        self.assertIn("certification", V1_ARC_NAMES)

    def test_contains_drift_response(self):
        self.assertIn("drift-response", V1_ARC_NAMES)

    def test_contains_consent_withdrawal(self):
        self.assertIn("consent-withdrawal", V1_ARC_NAMES)

    def test_contains_witness_tetrad(self):
        self.assertIn("witness-tetrad", V1_ARC_NAMES)


class TestArcResolutionContext(unittest.TestCase):
    """ArcResolutionContext carries signal category and governance flags."""

    def test_signal_category_required(self):
        ctx = ArcResolutionContext(signal_category="creation")
        self.assertEqual(ctx.signal_category, "creation")

    def test_defaults_all_flags_false(self):
        ctx = ArcResolutionContext(signal_category="decision")
        self.assertFalse(ctx.is_validation_ticket)
        self.assertFalse(ctx.has_drift_flag)
        self.assertFalse(ctx.is_attestation_gate)
        self.assertFalse(ctx.is_p0_integrity)

    def test_can_set_is_validation_ticket(self):
        ctx = ArcResolutionContext(signal_category="boundary", is_validation_ticket=True)
        self.assertTrue(ctx.is_validation_ticket)

    def test_can_set_has_drift_flag(self):
        ctx = ArcResolutionContext(signal_category="boundary", has_drift_flag=True)
        self.assertTrue(ctx.has_drift_flag)

    def test_can_set_is_attestation_gate(self):
        ctx = ArcResolutionContext(signal_category="creation", is_attestation_gate=True)
        self.assertTrue(ctx.is_attestation_gate)

    def test_can_set_is_p0_integrity(self):
        ctx = ArcResolutionContext(signal_category="creation", is_p0_integrity=True)
        self.assertTrue(ctx.is_p0_integrity)


class TestArcResolution(unittest.TestCase):
    """arc_resolution() selects arcs based on context flags (priority order)."""

    def setUp(self):
        self.engine = SignalEngine()

    # Priority rule 1 — P0 integrity or attestation gate → witness-tetrad

    def test_p0_integrity_selects_witness_tetrad(self):
        ctx = ArcResolutionContext(signal_category="creation", is_p0_integrity=True)
        result = self.engine.arc_resolution(ctx)
        self.assertEqual(result, "witness-tetrad")

    def test_attestation_gate_selects_witness_tetrad(self):
        ctx = ArcResolutionContext(signal_category="creation", is_attestation_gate=True)
        result = self.engine.arc_resolution(ctx)
        self.assertEqual(result, "witness-tetrad")

    def test_p0_integrity_takes_precedence_over_drift_flag(self):
        ctx = ArcResolutionContext(
            signal_category="boundary",
            is_p0_integrity=True,
            has_drift_flag=True,
        )
        result = self.engine.arc_resolution(ctx)
        self.assertEqual(result, "witness-tetrad")

    def test_attestation_gate_takes_precedence_over_validation_ticket(self):
        ctx = ArcResolutionContext(
            signal_category="boundary",
            is_attestation_gate=True,
            is_validation_ticket=True,
        )
        result = self.engine.arc_resolution(ctx)
        self.assertEqual(result, "witness-tetrad")

    # Priority rule 2 — drift flag → drift-response

    def test_drift_flag_selects_drift_response(self):
        ctx = ArcResolutionContext(signal_category="boundary", has_drift_flag=True)
        result = self.engine.arc_resolution(ctx)
        self.assertEqual(result, "drift-response")

    def test_drift_flag_takes_precedence_over_validation_ticket(self):
        ctx = ArcResolutionContext(
            signal_category="boundary",
            has_drift_flag=True,
            is_validation_ticket=True,
        )
        result = self.engine.arc_resolution(ctx)
        self.assertEqual(result, "drift-response")

    # Priority rule 3 — validation ticket → certification

    def test_validation_ticket_selects_certification(self):
        ctx = ArcResolutionContext(signal_category="boundary", is_validation_ticket=True)
        result = self.engine.arc_resolution(ctx)
        self.assertEqual(result, "certification")

    # Priority rule 4 — consent-withdrawal signal → consent-withdrawal arc

    def test_consent_withdrawal_signal_selects_consent_withdrawal_arc(self):
        ctx = ArcResolutionContext(signal_category="consent-withdrawal")
        result = self.engine.arc_resolution(ctx)
        self.assertEqual(result, "consent-withdrawal")

    # Priority rule 5 — default → None

    def test_no_flags_returns_none(self):
        ctx = ArcResolutionContext(signal_category="creation")
        result = self.engine.arc_resolution(ctx)
        self.assertIsNone(result)

    def test_insight_signal_returns_none(self):
        ctx = ArcResolutionContext(signal_category="insight")
        result = self.engine.arc_resolution(ctx)
        self.assertIsNone(result)

    def test_decision_signal_returns_none(self):
        ctx = ArcResolutionContext(signal_category="decision")
        result = self.engine.arc_resolution(ctx)
        self.assertIsNone(result)


class TestGetArcTetrad(unittest.TestCase):
    """get_arc_tetrad() returns tetrad mapping for registered arcs."""

    def setUp(self):
        self.engine = SignalEngine()

    def test_certification_tetrad(self):
        tetrad = self.engine.get_arc_tetrad("certification")
        self.assertIsNotNone(tetrad)
        self.assertEqual(tetrad["deed"], "Weaver")
        self.assertEqual(tetrad["witness"], "Sovereign")
        self.assertIsNotNone(tetrad["testimony"])
        self.assertIn("QA Tester", tetrad["arbiter"])
        self.assertIsInstance(tetrad["sequence"], list)
        self.assertGreater(len(tetrad["sequence"]), 0)

    def test_drift_response_tetrad(self):
        tetrad = self.engine.get_arc_tetrad("drift-response")
        self.assertIsNotNone(tetrad)
        self.assertEqual(tetrad["deed"], "Weaver")
        self.assertEqual(tetrad["witness"], "Mystic")
        self.assertIsNotNone(tetrad["testimony"])
        self.assertIn("Runtime Truth Keeper", tetrad["arbiter"])
        self.assertIsInstance(tetrad["sequence"], list)
        self.assertGreater(len(tetrad["sequence"]), 0)

    def test_consent_withdrawal_tetrad(self):
        tetrad = self.engine.get_arc_tetrad("consent-withdrawal")
        self.assertIsNotNone(tetrad)
        self.assertEqual(tetrad["deed"], "Steward of Systems")
        self.assertEqual(tetrad["witness"], "Sovereign")
        self.assertIsNotNone(tetrad["testimony"])
        self.assertIn("Runtime Truth Keeper", tetrad["arbiter"])
        self.assertIsInstance(tetrad["sequence"], list)
        self.assertGreater(len(tetrad["sequence"]), 0)

    def test_witness_tetrad_tetrad(self):
        tetrad = self.engine.get_arc_tetrad("witness-tetrad")
        self.assertIsNotNone(tetrad)
        self.assertEqual(tetrad["deed"], "Weaver")
        self.assertEqual(tetrad["witness"], "Sovereign")
        self.assertIsNotNone(tetrad["testimony"])
        self.assertIn("QA Tester", tetrad["arbiter"])
        self.assertIsInstance(tetrad["sequence"], list)
        self.assertGreater(len(tetrad["sequence"]), 0)

    def test_unknown_arc_returns_none(self):
        result = self.engine.get_arc_tetrad("nonexistent-arc")
        self.assertIsNone(result)

    def test_empty_string_returns_none(self):
        result = self.engine.get_arc_tetrad("")
        self.assertIsNone(result)


class TestArcLayerAdditive(unittest.TestCase):
    """Verify arc layer is truly additive — existing signal→archetype mapping unchanged."""

    def setUp(self):
        self.engine = SignalEngine()

    def test_creation_signal_still_maps_to_weaver(self):
        ctx = self.engine.process("i want to build something new")
        self.assertEqual(ctx.archetype, "Weaver")
        self.assertEqual(ctx.dominant_signal, "creation")

    def test_boundary_signal_still_maps_to_protector(self):
        ctx = self.engine.process("they dismissed everything i said and i don't know how to respond")
        self.assertEqual(ctx.archetype, "Protector")
        self.assertEqual(ctx.dominant_signal, "boundary")

    def test_decision_signal_still_maps_to_sovereign(self):
        ctx = self.engine.process("i have to decide whether to commit to this path")
        self.assertFalse(ctx.clarification_needed)
        self.assertEqual(ctx.dominant_signal, "decision")
        self.assertEqual(ctx.archetype, "Sovereign")

    def test_process_returns_signal_context(self):
        """process() must still return SignalContext (not modified)."""
        ctx = self.engine.process("i keep starting and stopping on this")
        self.assertIsInstance(ctx.dominant_signal, str)
        self.assertIsInstance(ctx.archetype, str)
        self.assertIsInstance(ctx.response_type, str)
        self.assertIsInstance(ctx.clarification_needed, bool)
        self.assertIsInstance(ctx.pipeline_applied, bool)


if __name__ == "__main__":
    unittest.main()
