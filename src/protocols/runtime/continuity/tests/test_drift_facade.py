"""WQ-UNI-3419 — facade re-export contract for runtime.continuity.drift.

Asserts the drift subpackage exposes 5 already-shipped drift surfaces
as submodules (NOT a flat symbol namespace) and re-exports source
symbols object-identically. Behavior tests for each detector live under
the source packages and are not duplicated here.
"""
from __future__ import annotations

import importlib
from pathlib import Path

import runtime.continuity as continuity_pkg
import runtime.continuity.drift as drift
from src.protocols.runtime.continuity.drift import (
    context_compression,
    metrics_guardrail,
    public_claim,
    sentinel,
    vocabulary,
)

import runtime.claims.drift_monitor as src_drift_monitor
import runtime.claims.store as src_claim_store
import runtime.claims.vocab_drift as src_vocab_drift
import runtime.governance.context_fidelity as src_context_fidelity
import runtime.governance.drift_sentinel as src_drift_sentinel
import runtime.governance.incentive_guardrail as src_incentive_guardrail


EXPECTED_SUBMODULES = [
    "vocabulary",
    "public_claim",
    "sentinel",
    "metrics_guardrail",
    "context_compression",
]

DRIFT_FACADE_FILES = [
    Path(drift.__file__),
    Path(vocabulary.__file__),
    Path(public_claim.__file__),
    Path(sentinel.__file__),
    Path(metrics_guardrail.__file__),
    Path(context_compression.__file__),
]


# ---------------------------------------------------------------------------
# Package + submodule importability
# ---------------------------------------------------------------------------


def test_drift_package_importable():
    pkg = importlib.import_module("runtime.continuity.drift")
    assert pkg is drift


def test_each_submodule_importable():
    for name in EXPECTED_SUBMODULES:
        mod = importlib.import_module(f"runtime.continuity.drift.{name}")
        assert getattr(drift, name) is mod


def test_drift_all_lists_submodules():
    assert list(drift.__all__) == EXPECTED_SUBMODULES


def test_continuity_all_contains_drift():
    assert "drift" in continuity_pkg.__all__
    assert getattr(continuity_pkg, "drift") is drift


# ---------------------------------------------------------------------------
# Object identity (representative symbols per source)
# ---------------------------------------------------------------------------


def test_vocabulary_identity():
    assert vocabulary.VocabDriftEvent is src_vocab_drift.VocabDriftEvent
    assert vocabulary.derive_drift_events is src_vocab_drift.derive_drift_events
    assert vocabulary.VocabAcceptanceStore is src_vocab_drift.VocabAcceptanceStore


def test_public_claim_identity():
    assert public_claim.ClaimEvaluator is src_drift_monitor.ClaimEvaluator
    assert public_claim.PublicClaimDriftEvent is src_drift_monitor.PublicClaimDriftEvent
    assert public_claim.Claim is src_claim_store.Claim
    assert public_claim.ClaimStore is src_claim_store.ClaimStore


def test_sentinel_identity():
    assert sentinel.DriftSignal is src_drift_sentinel.DriftSignal
    assert sentinel.DriftSentinelStore is src_drift_sentinel.DriftSentinelStore
    assert sentinel.ModelUpgradeDetector is src_drift_sentinel.ModelUpgradeDetector


def test_metrics_guardrail_identity():
    assert metrics_guardrail.GuardrailMetric is src_incentive_guardrail.GuardrailMetric
    assert metrics_guardrail.detect_drift is src_incentive_guardrail.detect_drift
    assert metrics_guardrail.Severity is src_incentive_guardrail.Severity


def test_context_compression_identity():
    assert context_compression.ContextManifest is src_context_fidelity.ContextManifest
    assert context_compression.detect_context_drift is src_context_fidelity.detect_context_drift
    assert context_compression.Severity is src_context_fidelity.Severity


# ---------------------------------------------------------------------------
# Anti-collision: source Severity classes are distinct objects
# ---------------------------------------------------------------------------


def test_severity_classes_distinct_across_sources():
    # Demonstrates why the drift package exposes submodules, not flat symbols.
    assert metrics_guardrail.Severity is not context_compression.Severity


# ---------------------------------------------------------------------------
# Boundary assertions
# ---------------------------------------------------------------------------


def test_no_runtime_memory_imports():
    for path in DRIFT_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "runtime.memory" not in text, f"{path} imports runtime.memory"
        assert "runtime/memory/" not in text.replace("\\", "/"), f"{path} references runtime/memory/"


def test_facade_files_define_no_detector_behavior():
    """Each facade file body must be import + __all__ + module docstring only.

    Heuristic: no `def`, no `class` statements outside the docstring.
    """
    for path in DRIFT_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.lstrip()
            if stripped.startswith("def ") or stripped.startswith("class "):
                raise AssertionError(
                    f"{path}: facade file unexpectedly defines `{stripped[:40]}...`"
                )


def test_no_speculative_symbol_collisions():
    # `Severity` is intentionally NOT flattened onto runtime.continuity.drift.
    assert not hasattr(drift, "Severity")
    assert not hasattr(drift, "DriftDetector")
    assert not hasattr(drift, "detect_drift")
    assert not hasattr(drift, "detect_context_drift")
