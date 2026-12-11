"""WQ-UNI-3424 -- facade re-export contract for runtime.continuity.uncertainty.

Asserts the uncertainty subpackage exposes the uncertainty UX standard
surface as a submodule (NOT a flat symbol namespace) and re-exports
source symbols object-identically. Behavior tests for the uncertainty
engine + shared envelope live under their source packages and are not
duplicated here.
"""
from __future__ import annotations

import importlib
from pathlib import Path

import runtime.continuity as continuity_pkg
import runtime.continuity.uncertainty as uncertainty
from src.protocols.runtime.continuity.uncertainty import ux_standard

import runtime.evidence.shared_envelope as src_shared_envelope
import runtime.governance.intelligence.uncertainty_engine as src_engine


EXPECTED_SUBMODULES = [
    "ux_standard",
]

SHARED_ENVELOPE_SYMBOLS = [
    "UncertaintyState",
    "SharedEvidenceEnvelope",
    "is_shared_field",
    "create_envelope",
]

ENGINE_SYMBOLS = [
    "FACET_MISSING_EVIDENCE",
    "FACET_STALE_POLICY",
    "FACET_WEAK_AUTHORITY_CHAIN",
    "FACET_UNCLEAR_JURISDICTION",
    "FACET_MODEL_DERIVED_ONLY_PROOF",
    "FACETS",
    "PolicyVersion",
    "EvidenceSource",
    "UncertaintyFinding",
    "UncertaintyAssessment",
    "assess_uncertainty",
]

ALL_PUBLIC_SYMBOLS = SHARED_ENVELOPE_SYMBOLS + ENGINE_SYMBOLS

SPECULATIVE_NAMES = [
    "UncertaintyAnnotation",
    "UncertaintyHandle",
    "record_uncertainty",
]

UNCERTAINTY_FACADE_FILES = [
    Path(uncertainty.__file__),
    Path(ux_standard.__file__),
]


# ---------------------------------------------------------------------------
# Package + submodule importability
# ---------------------------------------------------------------------------


def test_uncertainty_package_importable():
    pkg = importlib.import_module("runtime.continuity.uncertainty")
    assert pkg is uncertainty


def test_each_submodule_importable():
    for name in EXPECTED_SUBMODULES:
        mod = importlib.import_module(f"runtime.continuity.uncertainty.{name}")
        assert getattr(uncertainty, name) is mod


def test_uncertainty_all_lists_submodules():
    assert list(uncertainty.__all__) == EXPECTED_SUBMODULES


def test_continuity_all_contains_uncertainty():
    assert "uncertainty" in continuity_pkg.__all__
    assert getattr(continuity_pkg, "uncertainty") is uncertainty


# ---------------------------------------------------------------------------
# ux_standard __all__ contains every expected public symbol
# ---------------------------------------------------------------------------


def test_ux_standard_all_lists_every_public_symbol():
    expected = sorted(ALL_PUBLIC_SYMBOLS)
    actual = sorted(ux_standard.__all__)
    assert actual == expected, (actual, expected)


# ---------------------------------------------------------------------------
# Object identity -- shared_envelope source
# ---------------------------------------------------------------------------


def test_shared_envelope_symbols_object_identical():
    for name in SHARED_ENVELOPE_SYMBOLS:
        assert getattr(ux_standard, name) is getattr(src_shared_envelope, name), name


# ---------------------------------------------------------------------------
# Object identity -- uncertainty_engine source
# ---------------------------------------------------------------------------


def test_engine_symbols_object_identical():
    for name in ENGINE_SYMBOLS:
        assert getattr(ux_standard, name) is getattr(src_engine, name), name


# ---------------------------------------------------------------------------
# UncertaintyState exposes the full vocabulary
# ---------------------------------------------------------------------------


def test_uncertainty_state_vocabulary():
    expected_values = {
        "unknown",
        "disputed",
        "stale",
        "degraded",
        "partial",
        "superseded",
        "corrected",
    }
    actual_values = {member.value for member in ux_standard.UncertaintyState}
    assert expected_values <= actual_values, (expected_values - actual_values)


# ---------------------------------------------------------------------------
# is_shared_field round-trips through the facade
# ---------------------------------------------------------------------------


def test_is_shared_field_uncertainty_state_through_facade():
    assert ux_standard.is_shared_field("uncertainty_state") is True


# ---------------------------------------------------------------------------
# Speculative names must not appear
# ---------------------------------------------------------------------------


def test_no_speculative_names_in_facade():
    for name in SPECULATIVE_NAMES:
        assert not hasattr(ux_standard, name), name
        assert name not in ux_standard.__all__, name


def test_no_speculative_names_in_source():
    for name in SPECULATIVE_NAMES:
        assert not hasattr(src_shared_envelope, name), name
        assert not hasattr(src_engine, name), name
