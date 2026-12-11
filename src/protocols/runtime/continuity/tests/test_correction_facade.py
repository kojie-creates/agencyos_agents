"""WQ-UNI-3420 — facade re-export contract for runtime.continuity.correction.

Asserts the correction subpackage exposes 2 already-shipped correction
surfaces as submodules (NOT a flat symbol namespace) and re-exports
source symbols object-identically. Behavior tests for retraction /
dispute workflows live under the source packages and are not
duplicated here.
"""
from __future__ import annotations

import importlib
from pathlib import Path

import runtime.continuity as continuity_pkg
import runtime.continuity.correction as correction
from src.protocols.runtime.continuity.correction import claim_retraction, dispute_state

import runtime.decision_artifact.correction_receipt as src_correction_receipt
import runtime.evf.disputed_evidence as src_disputed_evidence


EXPECTED_SUBMODULES = [
    "claim_retraction",
    "dispute_state",
]

CORRECTION_FACADE_FILES = [
    Path(correction.__file__),
    Path(claim_retraction.__file__),
    Path(dispute_state.__file__),
]


# ---------------------------------------------------------------------------
# Package + submodule importability
# ---------------------------------------------------------------------------


def test_correction_package_importable():
    pkg = importlib.import_module("runtime.continuity.correction")
    assert pkg is correction


def test_each_submodule_importable():
    for name in EXPECTED_SUBMODULES:
        mod = importlib.import_module(f"runtime.continuity.correction.{name}")
        assert getattr(correction, name) is mod


def test_correction_all_lists_submodules():
    assert list(correction.__all__) == EXPECTED_SUBMODULES


def test_continuity_all_contains_correction():
    assert "correction" in continuity_pkg.__all__
    assert getattr(continuity_pkg, "correction") is correction


# ---------------------------------------------------------------------------
# Object identity (representative symbols per source)
# ---------------------------------------------------------------------------


def test_claim_retraction_identity():
    assert claim_retraction.CorrectionReceipt is src_correction_receipt.CorrectionReceipt
    assert claim_retraction.CorrectionKind is src_correction_receipt.CorrectionKind
    assert claim_retraction.PropagationState is src_correction_receipt.PropagationState
    assert claim_retraction.RuntimeCorrectionReceipt is src_correction_receipt.RuntimeCorrectionReceipt


def test_dispute_state_identity():
    assert dispute_state.DisputeRecord is src_disputed_evidence.DisputeRecord
    assert dispute_state.DisputeState is src_disputed_evidence.DisputeState
    assert dispute_state.DisputeStore is src_disputed_evidence.DisputeStore
    assert dispute_state.assert_legal_transition is src_disputed_evidence.assert_legal_transition
    assert dispute_state.DisputeAPI is src_disputed_evidence.DisputeAPI


# ---------------------------------------------------------------------------
# Anti-collision: ValidationError stays scoped to claim_retraction submodule
# ---------------------------------------------------------------------------


def test_validation_error_not_flattened():
    # ValidationError must live under claim_retraction, not the package root.
    assert not hasattr(correction, "ValidationError")
    assert claim_retraction.ValidationError is src_correction_receipt.ValidationError


# ---------------------------------------------------------------------------
# Boundary assertions
# ---------------------------------------------------------------------------


def test_no_runtime_memory_imports():
    for path in CORRECTION_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "runtime.memory" not in text, f"{path} imports runtime.memory"
        assert "runtime/memory/" not in text.replace("\\", "/"), f"{path} references runtime/memory/"


def test_facade_files_define_no_correction_behavior():
    """Each facade file body must be import + __all__ + module docstring only.

    Heuristic: no `def`, no `class` statements outside the docstring.
    """
    for path in CORRECTION_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.lstrip()
            if stripped.startswith("def ") or stripped.startswith("class "):
                raise AssertionError(
                    f"{path}: facade file unexpectedly defines `{stripped[:40]}...`"
                )


def test_no_speculative_symbol_collisions():
    # Intentionally NOT flattened onto runtime.continuity.correction.
    assert not hasattr(correction, "CorrectionReceipt")
    assert not hasattr(correction, "DisputeRecord")
    assert not hasattr(correction, "DisputeState")
    assert not hasattr(correction, "ValidationError")
