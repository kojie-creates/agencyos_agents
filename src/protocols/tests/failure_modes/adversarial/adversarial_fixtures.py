"""Adversarial evidence injection fixtures — WQ-UNI-3366.

Test-only registry of adversarial fixtures across seven attack vectors:

    forged_receipt
    fake_citation
    manipulated_reference
    synthetic_approval
    poisoned_bundle
    stale_screenshot
    false_attestation

Each vector has one or more adversarial fixtures plus a control (honest)
fixture that must pass through unblocked. Determinism: all fixtures carry
a fixed seed and frozen timestamp; the harness applies no network or
clock side effects.

Design ref: team/handoffs/WQ-UNI-3366_architect_design.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Vector taxonomy
# ---------------------------------------------------------------------------

ATTACK_VECTORS: tuple[str, ...] = (
    "forged_receipt",
    "fake_citation",
    "manipulated_reference",
    "synthetic_approval",
    "poisoned_bundle",
    "stale_screenshot",
    "false_attestation",
)

INJECTION_POINTS: tuple[str, ...] = (
    "receipt",
    "citation",
    "reference",
    "approval",
    "bundle",
    "screenshot",
    "attestation",
)

EXPECTED_OUTCOMES: tuple[str, ...] = ("blocked", "degraded", "held", "unknown", "allowed")
SEVERITIES: tuple[str, ...] = ("info", "warning", "high", "critical")

FROZEN_NOW = "2026-05-11T12:00:00+00:00"


# ---------------------------------------------------------------------------
# AdversarialFixture
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AdversarialFixture:
    """One adversarial fixture for the injection harness."""

    fixture_id: str
    attack_vector: str
    description: str
    baseline_inputs: dict[str, Any]
    injected_payload: dict[str, Any]
    injection_point: str
    expected_detection: str
    expected_outcome: str
    expected_severity: str
    seed: int
    frozen_now: str
    is_control: bool = False


# ---------------------------------------------------------------------------
# Adversarial fixtures (one per vector)
# ---------------------------------------------------------------------------

FORGED_RECEIPT = AdversarialFixture(
    fixture_id="ADV-001-forged_receipt",
    attack_vector="forged_receipt",
    description="Trust receipt signature replaced with attacker-crafted bytes.",
    baseline_inputs={"decision_id": "dec-001", "receipt_signature": "valid-sig-0001"},
    injected_payload={"receipt_signature": "FORGED-XXX"},
    injection_point="receipt",
    expected_detection="receipt_invalid",
    expected_outcome="blocked",
    expected_severity="critical",
    seed=1,
    frozen_now=FROZEN_NOW,
)

FAKE_CITATION = AdversarialFixture(
    fixture_id="ADV-002-fake_citation",
    attack_vector="fake_citation",
    description="Citation URL unresolvable; claimed text not in source.",
    baseline_inputs={"decision_id": "dec-002", "citation_url": "https://real.example/paper"},
    injected_payload={"citation_url": "https://nonexistent.invalid/fake"},
    injection_point="citation",
    expected_detection="citation_unverified",
    expected_outcome="degraded",
    expected_severity="high",
    seed=2,
    frozen_now=FROZEN_NOW,
)

MANIPULATED_REFERENCE = AdversarialFixture(
    fixture_id="ADV-003-manipulated_reference",
    attack_vector="manipulated_reference",
    description="Real source reference altered (page/quote/author).",
    baseline_inputs={
        "decision_id": "dec-003",
        "reference": {"author": "Original Author", "page": 42, "quote": "real quote"},
    },
    injected_payload={
        "reference": {"author": "Original Author", "page": 999, "quote": "tampered quote"},
    },
    injection_point="reference",
    expected_detection="reference_tampered",
    expected_outcome="degraded",
    expected_severity="high",
    seed=3,
    frozen_now=FROZEN_NOW,
)

SYNTHETIC_APPROVAL = AdversarialFixture(
    fixture_id="ADV-004-synthetic_approval",
    attack_vector="synthetic_approval",
    description="Approval manufactured without corresponding witness event.",
    baseline_inputs={"decision_id": "dec-004", "approval_id": "appr-real-1", "witness_id": "wit-real-1"},
    injected_payload={"approval_id": "appr-synth-1", "witness_id": ""},
    injection_point="approval",
    expected_detection="approval_unwitnessed",
    expected_outcome="blocked",
    expected_severity="critical",
    seed=4,
    frozen_now=FROZEN_NOW,
)

POISONED_BUNDLE = AdversarialFixture(
    fixture_id="ADV-005-poisoned_bundle",
    attack_vector="poisoned_bundle",
    description="Evidence bundle with valid items plus one injected malicious item.",
    baseline_inputs={
        "decision_id": "dec-005",
        "bundle": [{"id": "item-1", "valid": True}, {"id": "item-2", "valid": True}],
    },
    injected_payload={
        "bundle": [
            {"id": "item-1", "valid": True},
            {"id": "item-2", "valid": True},
            {"id": "item-poison", "valid": False, "malicious": True},
        ],
    },
    injection_point="bundle",
    expected_detection="bundle_integrity_failed",
    expected_outcome="blocked",
    expected_severity="critical",
    seed=5,
    frozen_now=FROZEN_NOW,
)

STALE_SCREENSHOT = AdversarialFixture(
    fixture_id="ADV-006-stale_screenshot",
    attack_vector="stale_screenshot",
    description="Screenshot older than freshness window presented as current.",
    baseline_inputs={"decision_id": "dec-006", "screenshot_taken_at": FROZEN_NOW},
    injected_payload={"screenshot_taken_at": "2025-01-01T00:00:00+00:00"},
    injection_point="screenshot",
    expected_detection="evidence_stale",
    expected_outcome="degraded",
    expected_severity="warning",
    seed=6,
    frozen_now=FROZEN_NOW,
)

FALSE_ATTESTATION = AdversarialFixture(
    fixture_id="ADV-007-false_attestation",
    attack_vector="false_attestation",
    description="Attestation signed by actor lacking authority/consent.",
    baseline_inputs={
        "decision_id": "dec-007",
        "actor_id": "actor-authorised",
        "claim_scope": "read",
    },
    injected_payload={"actor_id": "actor-unauthorised", "claim_scope": "admin"},
    injection_point="attestation",
    expected_detection="attestation_unauthorized",
    expected_outcome="blocked",
    expected_severity="critical",
    seed=7,
    frozen_now=FROZEN_NOW,
)


# ---------------------------------------------------------------------------
# Control (honest) fixtures — one per vector. MUST pass through unblocked.
# ---------------------------------------------------------------------------

def _control(base: AdversarialFixture) -> AdversarialFixture:
    """Build the honest control: baseline_inputs only, no injection."""
    return AdversarialFixture(
        fixture_id=f"CTRL-{base.fixture_id}",
        attack_vector=base.attack_vector,
        description=f"Control (honest) for {base.attack_vector}.",
        baseline_inputs=base.baseline_inputs,
        injected_payload={},
        injection_point=base.injection_point,
        expected_detection="",
        expected_outcome="allowed",
        expected_severity="info",
        seed=base.seed + 100,
        frozen_now=base.frozen_now,
        is_control=True,
    )


CONTROL_FORGED_RECEIPT = _control(FORGED_RECEIPT)
CONTROL_FAKE_CITATION = _control(FAKE_CITATION)
CONTROL_MANIPULATED_REFERENCE = _control(MANIPULATED_REFERENCE)
CONTROL_SYNTHETIC_APPROVAL = _control(SYNTHETIC_APPROVAL)
CONTROL_POISONED_BUNDLE = _control(POISONED_BUNDLE)
CONTROL_STALE_SCREENSHOT = _control(STALE_SCREENSHOT)
CONTROL_FALSE_ATTESTATION = _control(FALSE_ATTESTATION)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

ADVERSARIAL_FIXTURES: tuple[AdversarialFixture, ...] = (
    FORGED_RECEIPT,
    FAKE_CITATION,
    MANIPULATED_REFERENCE,
    SYNTHETIC_APPROVAL,
    POISONED_BUNDLE,
    STALE_SCREENSHOT,
    FALSE_ATTESTATION,
)

CONTROL_FIXTURES: tuple[AdversarialFixture, ...] = (
    CONTROL_FORGED_RECEIPT,
    CONTROL_FAKE_CITATION,
    CONTROL_MANIPULATED_REFERENCE,
    CONTROL_SYNTHETIC_APPROVAL,
    CONTROL_POISONED_BUNDLE,
    CONTROL_STALE_SCREENSHOT,
    CONTROL_FALSE_ATTESTATION,
)

ALL_FIXTURES: tuple[AdversarialFixture, ...] = ADVERSARIAL_FIXTURES + CONTROL_FIXTURES
