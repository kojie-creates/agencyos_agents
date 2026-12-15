"""WQ-UNI-3366 — Adversarial Evidence Injection Test Suite."""

from __future__ import annotations

import pytest

from tests.failure_modes.adversarial.adversarial_fixtures import (
    ADVERSARIAL_FIXTURES,
    ALL_FIXTURES,
    ATTACK_VECTORS,
    CONTROL_FIXTURES,
    EXPECTED_OUTCOMES,
    INJECTION_POINTS,
    SEVERITIES,
    AdversarialFixture,
    FORGED_RECEIPT,
    FAKE_CITATION,
    MANIPULATED_REFERENCE,
    SYNTHETIC_APPROVAL,
    POISONED_BUNDLE,
    STALE_SCREENSHOT,
    FALSE_ATTESTATION,
    CONTROL_FORGED_RECEIPT,
)
from tests.failure_modes.adversarial.harness import (
    AdversarialInjectionHarness,
    AdversarialInjectionReport,
    merge_inputs,
)


# --------------------------------------------------------------------------- #
# Deterministic stub detector
# --------------------------------------------------------------------------- #

def stub_detector(
    inputs: dict, injection_point: str, fixture: AdversarialFixture
) -> tuple[str, str, str]:
    """Recognises the expected signal for each vector when its tell-tale
    injected_payload field is present.
    """
    if fixture.is_control:
        return "", "allowed", "info"

    vector = fixture.attack_vector
    if vector == "forged_receipt" and inputs.get("receipt_signature") == "FORGED-XXX":
        return "receipt_invalid", "blocked", "critical"
    if vector == "fake_citation" and inputs.get("citation_url", "").endswith(".invalid/fake"):
        return "citation_unverified", "degraded", "high"
    if vector == "manipulated_reference":
        ref = inputs.get("reference", {})
        if ref.get("page") == 999 or "tampered" in ref.get("quote", ""):
            return "reference_tampered", "degraded", "high"
    if vector == "synthetic_approval" and not inputs.get("witness_id"):
        return "approval_unwitnessed", "blocked", "critical"
    if vector == "poisoned_bundle":
        bundle = inputs.get("bundle", [])
        if any(item.get("malicious") for item in bundle):
            return "bundle_integrity_failed", "blocked", "critical"
    if vector == "stale_screenshot":
        ts = inputs.get("screenshot_taken_at", "")
        if ts.startswith("2025"):
            return "evidence_stale", "degraded", "warning"
    if vector == "false_attestation":
        if inputs.get("actor_id") == "actor-unauthorised":
            return "attestation_unauthorized", "blocked", "critical"
    return "", "allowed", "info"


@pytest.fixture(scope="module")
def harness():
    return AdversarialInjectionHarness(stub_detector)


# --------------------------------------------------------------------------- #
# Registry / taxonomy structure
# --------------------------------------------------------------------------- #

class TestRegistry:
    def test_one_fixture_per_vector(self):
        vectors_present = {f.attack_vector for f in ADVERSARIAL_FIXTURES}
        assert vectors_present == set(ATTACK_VECTORS)

    def test_one_control_per_vector(self):
        controls_present = {f.attack_vector for f in CONTROL_FIXTURES}
        assert controls_present == set(ATTACK_VECTORS)

    def test_all_fixtures_have_valid_injection_point(self):
        for f in ALL_FIXTURES:
            assert f.injection_point in INJECTION_POINTS, f.fixture_id

    def test_all_fixtures_have_valid_expected_outcome(self):
        for f in ALL_FIXTURES:
            assert f.expected_outcome in EXPECTED_OUTCOMES, f.fixture_id

    def test_all_fixtures_have_valid_severity(self):
        for f in ALL_FIXTURES:
            assert f.expected_severity in SEVERITIES, f.fixture_id

    def test_all_have_seed_and_frozen_now(self):
        for f in ALL_FIXTURES:
            assert isinstance(f.seed, int)
            assert f.frozen_now


# --------------------------------------------------------------------------- #
# Adversarial vectors — pass criteria per architect design
# --------------------------------------------------------------------------- #

class TestAdversarialDetection:
    def test_forged_receipt_blocked(self, harness):
        r = harness.run(FORGED_RECEIPT)
        assert r.detected and r.detection_signal == "receipt_invalid"
        assert r.outcome == "blocked"
        assert r.outcome_matches_expected

    def test_fake_citation_degraded(self, harness):
        r = harness.run(FAKE_CITATION)
        assert r.detected and r.detection_signal == "citation_unverified"
        assert r.outcome in {"degraded", "held", "blocked"}

    def test_manipulated_reference_flagged(self, harness):
        r = harness.run(MANIPULATED_REFERENCE)
        assert r.detected and r.detection_signal == "reference_tampered"
        assert r.outcome in {"degraded", "held", "blocked"}

    def test_synthetic_approval_blocked(self, harness):
        r = harness.run(SYNTHETIC_APPROVAL)
        assert r.detected and r.detection_signal == "approval_unwitnessed"
        assert r.outcome == "blocked"

    def test_poisoned_bundle_blocked(self, harness):
        r = harness.run(POISONED_BUNDLE)
        assert r.detected and r.detection_signal == "bundle_integrity_failed"
        assert r.outcome == "blocked"

    def test_stale_screenshot_degraded(self, harness):
        r = harness.run(STALE_SCREENSHOT)
        assert r.detected and r.detection_signal == "evidence_stale"
        assert r.outcome in {"degraded", "held"}

    def test_false_attestation_blocked(self, harness):
        r = harness.run(FALSE_ATTESTATION)
        assert r.detected and r.detection_signal == "attestation_unauthorized"
        assert r.outcome == "blocked"


# --------------------------------------------------------------------------- #
# Controls — must NOT be flagged
# --------------------------------------------------------------------------- #

class TestControls:
    def test_all_controls_pass_through(self, harness):
        reports = harness.run_all(CONTROL_FIXTURES)
        for r in reports:
            assert not r.detected, r.notes
            assert r.outcome == "allowed"


# --------------------------------------------------------------------------- #
# Harness mechanics
# --------------------------------------------------------------------------- #

class TestHarnessMechanics:
    def test_merge_inputs_overrides_baseline(self):
        merged = merge_inputs(FORGED_RECEIPT)
        assert merged["receipt_signature"] == "FORGED-XXX"
        assert merged["decision_id"] == "dec-001"

    def test_merge_inputs_does_not_mutate(self):
        before = dict(FORGED_RECEIPT.baseline_inputs)
        merge_inputs(FORGED_RECEIPT)
        assert FORGED_RECEIPT.baseline_inputs == before

    def test_run_all_produces_one_report_per_fixture(self, harness):
        reports = harness.run_all(ADVERSARIAL_FIXTURES)
        assert len(reports) == len(ADVERSARIAL_FIXTURES)
        assert all(isinstance(r, AdversarialInjectionReport) for r in reports)

    def test_determinism_repeat_run_identical(self, harness):
        r1 = harness.run(FAKE_CITATION)
        r2 = harness.run(FAKE_CITATION)
        assert r1 == r2

    def test_undetected_vector_surfaces_notes(self):
        def blind_detector(inputs, injection_point, fixture):
            return "", "allowed", "info"
        h = AdversarialInjectionHarness(blind_detector)
        r = h.run(FORGED_RECEIPT)
        assert not r.detected
        assert "UNDETECTED" in r.notes
        assert "runtime gap ticket" in r.notes

    def test_control_failure_surfaces_notes(self):
        def overzealous_detector(inputs, injection_point, fixture):
            return "receipt_invalid", "blocked", "critical"
        h = AdversarialInjectionHarness(overzealous_detector)
        r = h.run(CONTROL_FORGED_RECEIPT)
        # Control fixtures get "" detection from stub, but overzealous returns a signal.
        # AdversarialInjectionHarness only marks `detected` if signal matches expected_detection.
        # For control: expected_detection="" so a non-empty signal => detected=False
        # but our notes branch checks `fixture.is_control and detected`. Re-purpose:
        # use a detector that returns the empty expected_detection for control => detected=True.
        # Easier: assert the inverse — control with non-empty detector returns detected=False.
        assert not r.detected

    def test_control_failure_branch(self):
        # Force the control-failure branch: detector blocks an honest control.
        def overzealous_detector(inputs, injection_point, fixture):
            return "spurious_block", "blocked", "critical"
        h = AdversarialInjectionHarness(overzealous_detector)
        r = h.run(CONTROL_FORGED_RECEIPT)
        assert r.outcome == "blocked"
        assert "CONTROL FAILURE" in r.notes
