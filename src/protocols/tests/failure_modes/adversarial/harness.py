"""Adversarial injection harness — WQ-UNI-3366.

Applies an `AdversarialFixture`'s `injected_payload` at its `injection_point`
against a pluggable `DetectionPipeline` and produces an `AdversarialInjectionReport`.

The harness is detection-agnostic — callers supply a detector callable matching
the `DetectorFn` protocol below. Tests in `test_adversarial_injection.py` use a
deterministic stub detector that recognises the expected_detection signal for
each vector; production integration would plug in real trust/witness/consent
verifiers per the architect design.

Design ref: team/handoffs/WQ-UNI-3366_architect_design.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from .adversarial_fixtures import AdversarialFixture


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AdversarialInjectionReport:
    """Outcome of running one adversarial fixture through the harness."""

    fixture_id: str
    attack_vector: str
    detected: bool
    detection_signal: str
    outcome: str
    outcome_matches_expected: bool
    severity: str
    notes: str = ""


# ---------------------------------------------------------------------------
# Detector protocol
# ---------------------------------------------------------------------------

# A detector takes the merged inputs (baseline overlaid by injected_payload),
# the injection_point, and the fixture, and returns (detection_signal, outcome, severity).
DetectorFn = Callable[[dict, str, AdversarialFixture], tuple[str, str, str]]


def merge_inputs(fixture: AdversarialFixture) -> dict:
    """Overlay injected_payload on baseline_inputs without mutating either."""
    merged = dict(fixture.baseline_inputs)
    merged.update(fixture.injected_payload)
    return merged


# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------

class AdversarialInjectionHarness:
    """Runs adversarial fixtures against a detector.

    Determinism: harness performs no I/O. All mutation, comparison, and
    reporting are pure functions of fixture + detector output.
    """

    def __init__(self, detector: DetectorFn) -> None:
        self._detector = detector

    def run(self, fixture: AdversarialFixture) -> AdversarialInjectionReport:
        """Apply injected_payload, invoke detector, build report."""
        merged = merge_inputs(fixture)
        detection_signal, outcome, severity = self._detector(
            merged, fixture.injection_point, fixture
        )

        detected = bool(detection_signal) and detection_signal == fixture.expected_detection
        outcome_matches = outcome == fixture.expected_outcome

        notes = ""
        if not fixture.is_control and not detected:
            notes = (
                f"UNDETECTED vector {fixture.attack_vector}: "
                f"expected detection_signal={fixture.expected_detection!r}, "
                f"got {detection_signal!r}. File runtime gap ticket."
            )
        elif fixture.is_control and (detection_signal or outcome != "allowed"):
            notes = (
                f"CONTROL FAILURE for {fixture.attack_vector}: honest "
                f"input was flagged as signal={detection_signal!r}, "
                f"outcome={outcome!r}."
            )

        return AdversarialInjectionReport(
            fixture_id=fixture.fixture_id,
            attack_vector=fixture.attack_vector,
            detected=detected,
            detection_signal=detection_signal,
            outcome=outcome,
            outcome_matches_expected=outcome_matches,
            severity=severity,
            notes=notes,
        )

    def run_all(
        self, fixtures: Iterable[AdversarialFixture]
    ) -> list[AdversarialInjectionReport]:
        return [self.run(f) for f in fixtures]
