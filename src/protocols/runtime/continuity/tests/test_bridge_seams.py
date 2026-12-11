"""WQ-UNI-3426 — bridge seam contract tests.

Asserts the three documentation-only bridge seams declared under
WQ-UNI-3412 §5 are present, exported, behaviorless, and that their
module docstrings carry the required interface vocabulary. Executable
behavior continues to live in source modules; nothing here exercises it.
"""
from __future__ import annotations

import inspect

import runtime.continuity as continuity_pkg
from src.protocols.runtime.continuity import governance_bridge, liability_bridge, reflection_bridge


BRIDGES = (governance_bridge, reflection_bridge, liability_bridge)

SPECULATIVE_NAMES = (
    "LearningObservation",
    "IncidentRecord",
    "LifecycleHandle",
    "record_incident",
)

GOVERNANCE_DOC_REQUIRED = (
    "continuity.governance_bridge",
    "runtime/governance/infrastructure/action_memory.py",
    "observe",
    "evaluate_thresholds",
    "export_memory",
    "best-effort",
    "empty sequence",
)

REFLECTION_DOC_REQUIRED = (
    "continuity.reflection_bridge",
    "runtime/reflect/api.py",
    "runtime/governance/reflection_gate.py",
    "DRIFTED",
    "DRIFTED_UNRELIABLE",
    "LearningProposal",
    "LearningReceipt",
    "PatternSignature",
    "fire-and-forget",
)

LIABILITY_DOC_REQUIRED = (
    "continuity.liability_bridge",
    "runtime/compliance/incidents/",
    "ExecutedAgainstPolicyIncident",
    "runtime/liability/",
    "persistence-critical",
    "empty sequence",
)


def test_bridges_importable_from_package():
    from src.protocols.runtime.continuity import (
        governance_bridge as gb,
        liability_bridge as lb,
        reflection_bridge as rb,
    )

    assert gb is governance_bridge
    assert rb is reflection_bridge
    assert lb is liability_bridge


def test_continuity_all_contains_bridges():
    for name in ("governance_bridge", "reflection_bridge", "liability_bridge"):
        assert name in continuity_pkg.__all__, f"__all__ missing {name}"


def test_bridges_have_non_empty_docstrings():
    for mod in BRIDGES:
        doc = mod.__doc__
        assert doc is not None and doc.strip(), f"{mod.__name__} missing docstring"


def test_bridges_expose_no_public_symbols():
    for mod in BRIDGES:
        for attr_name, attr in vars(mod).items():
            if attr_name.startswith("_"):
                continue
            if inspect.isclass(attr) or inspect.isfunction(attr):
                assert getattr(attr, "__module__", "") != mod.__name__, (
                    f"{mod.__name__} unexpectedly defines public symbol {attr_name}"
                )


def test_governance_bridge_doc_required_tokens():
    doc = governance_bridge.__doc__ or ""
    for token in GOVERNANCE_DOC_REQUIRED:
        assert token in doc, f"governance_bridge.__doc__ missing token: {token}"


def test_reflection_bridge_doc_required_tokens():
    doc = reflection_bridge.__doc__ or ""
    for token in REFLECTION_DOC_REQUIRED:
        assert token in doc, f"reflection_bridge.__doc__ missing token: {token}"


def test_liability_bridge_doc_required_tokens():
    doc = liability_bridge.__doc__ or ""
    for token in LIABILITY_DOC_REQUIRED:
        assert token in doc, f"liability_bridge.__doc__ missing token: {token}"


def test_no_speculative_names_in_bridge_docs():
    for mod in BRIDGES:
        doc = mod.__doc__ or ""
        for name in SPECULATIVE_NAMES:
            assert name not in doc, (
                f"{mod.__name__}.__doc__ references speculative name {name}"
            )


def test_no_stale_implementation_lands_phrase():
    for mod in BRIDGES:
        doc = mod.__doc__ or ""
        assert "lands with WQ-UNI-3426" not in doc, (
            f"{mod.__name__}.__doc__ retains stale close-as-built phrasing"
        )
        assert "implementation lands with" not in doc, (
            f"{mod.__name__}.__doc__ retains stale 'implementation lands' phrasing"
        )


def test_no_stale_facade_reconciliation_pointers():
    stale = ("WQ-UNI-3415", "WQ-UNI-3416", "WQ-UNI-3417")
    for mod in BRIDGES:
        doc = mod.__doc__ or ""
        for ticket in stale:
            assert ticket not in doc, (
                f"{mod.__name__}.__doc__ points at closed facade ticket {ticket}"
            )
