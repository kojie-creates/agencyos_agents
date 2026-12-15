"""WQ-UNI-3421 -- facade re-export contract for runtime.continuity.expiry.

Asserts the expiry subpackage exposes the already-shipped claim
expiry-window surface as a submodule (NOT a flat symbol namespace) and
re-exports source symbols object-identically. Behavior tests for
expiry policy + sweeper live under the source package and are not
duplicated here.
"""
from __future__ import annotations

import importlib
from pathlib import Path

import runtime.continuity as continuity_pkg
import runtime.continuity.expiry as expiry
from src.protocols.runtime.continuity.expiry import claim_window

import runtime.claims.expiry_policy as src_expiry_policy
import runtime.claims.expiry_sweeper as src_expiry_sweeper


EXPECTED_SUBMODULES = [
    "claim_window",
]

EXPIRY_FACADE_FILES = [
    Path(expiry.__file__),
    Path(claim_window.__file__),
]


# ---------------------------------------------------------------------------
# Package + submodule importability
# ---------------------------------------------------------------------------


def test_expiry_package_importable():
    pkg = importlib.import_module("runtime.continuity.expiry")
    assert pkg is expiry


def test_each_submodule_importable():
    for name in EXPECTED_SUBMODULES:
        mod = importlib.import_module(f"runtime.continuity.expiry.{name}")
        assert getattr(expiry, name) is mod


def test_expiry_all_lists_submodules():
    assert list(expiry.__all__) == EXPECTED_SUBMODULES


def test_continuity_all_contains_expiry():
    assert "expiry" in continuity_pkg.__all__
    assert getattr(continuity_pkg, "expiry") is expiry


# ---------------------------------------------------------------------------
# Object identity -- expiry_policy source
# ---------------------------------------------------------------------------


def test_claim_window_policy_identity():
    assert claim_window.ExpiryRule is src_expiry_policy.ExpiryRule
    assert claim_window.ExpiryPolicy is src_expiry_policy.ExpiryPolicy
    assert claim_window.ExpiryPolicyStore is src_expiry_policy.ExpiryPolicyStore
    assert claim_window.load_policy is src_expiry_policy.load_policy
    assert claim_window.UnknownClaimKindError is src_expiry_policy.UnknownClaimKindError
    assert claim_window.ValidationError is src_expiry_policy.ValidationError
    assert claim_window.SEVERITY_ORDER is src_expiry_policy.SEVERITY_ORDER


# ---------------------------------------------------------------------------
# Object identity -- expiry_sweeper source
# ---------------------------------------------------------------------------


def test_claim_window_sweeper_identity():
    assert claim_window.Claim is src_expiry_sweeper.Claim
    assert claim_window.ClaimStore is src_expiry_sweeper.ClaimStore
    assert claim_window.ClaimExpiredEvent is src_expiry_sweeper.ClaimExpiredEvent
    assert claim_window.ClaimEscalatedEvent is src_expiry_sweeper.ClaimEscalatedEvent
    assert claim_window.ExpirySweeper is src_expiry_sweeper.ExpirySweeper


# ---------------------------------------------------------------------------
# Boundary assertions
# ---------------------------------------------------------------------------


def test_no_runtime_memory_imports():
    for path in EXPIRY_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "runtime.memory" not in text, f"{path} imports runtime.memory"
        assert "runtime/memory/" not in text.replace("\\", "/"), f"{path} references runtime/memory/"


def test_facade_files_define_no_expiry_behavior():
    """Each facade file body must be import + __all__ + module docstring only.

    Heuristic: no `def`, no `class` statements outside the docstring.
    """
    for path in EXPIRY_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.lstrip()
            if stripped.startswith("def ") or stripped.startswith("class "):
                raise AssertionError(
                    f"{path}: facade file unexpectedly defines `{stripped[:40]}...`"
                )


# ---------------------------------------------------------------------------
# Anti-speculative-name assertions
# ---------------------------------------------------------------------------


def test_no_speculative_names_on_claim_window():
    # Names called out in the WQ-UNI-3421 brief as speculative — must NOT exist.
    for spec in ("ExpiryWindow", "ClaimWindow", "ClaimExpiryWindow"):
        assert not hasattr(claim_window, spec), (
            f"speculative name {spec!r} unexpectedly present on claim_window"
        )


def test_no_speculative_names_on_expiry_package():
    for spec in ("ExpiryWindow", "ClaimWindow", "ClaimExpiryWindow"):
        assert not hasattr(expiry, spec), (
            f"speculative name {spec!r} unexpectedly present on expiry package"
        )
