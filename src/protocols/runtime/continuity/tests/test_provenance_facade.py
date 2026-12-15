"""WQ-UNI-3422 -- facade re-export contract for runtime.continuity.provenance.

Asserts the provenance subpackage exposes 2 already-shipped provenance
surfaces as submodules (NOT a flat symbol namespace) and re-exports
source symbols object-identically. Behavior tests for generation
provenance + claim provenance + ingestion gate live under the source
packages and are not duplicated here.
"""
from __future__ import annotations

import importlib
from pathlib import Path

import runtime.continuity as continuity_pkg
import runtime.continuity.provenance as provenance
from src.protocols.runtime.continuity.provenance import ai_generation, ingestion_gate

import runtime.decision_artifact.claim_provenance as src_claim_provenance
import runtime.evidence.ingestion_gate as src_ingestion_gate
import runtime.evidence.shared_envelope as src_shared_envelope


EXPECTED_SUBMODULES = [
    "ai_generation",
    "ingestion_gate",
]

PROVENANCE_FACADE_FILES = [
    Path(provenance.__file__),
    Path(ai_generation.__file__),
    Path(ingestion_gate.__file__),
]


# ---------------------------------------------------------------------------
# Package + submodule importability
# ---------------------------------------------------------------------------


def test_provenance_package_importable():
    pkg = importlib.import_module("runtime.continuity.provenance")
    assert pkg is provenance


def test_each_submodule_importable():
    for name in EXPECTED_SUBMODULES:
        mod = importlib.import_module(f"runtime.continuity.provenance.{name}")
        assert getattr(provenance, name) is mod


def test_provenance_all_lists_submodules():
    assert list(provenance.__all__) == EXPECTED_SUBMODULES


def test_continuity_all_contains_provenance():
    assert "provenance" in continuity_pkg.__all__
    assert getattr(continuity_pkg, "provenance") is provenance


# ---------------------------------------------------------------------------
# Object identity -- ai_generation source
# ---------------------------------------------------------------------------


def test_ai_generation_identity():
    assert ai_generation.GenerationProvenanceCategory is src_claim_provenance.GenerationProvenanceCategory
    assert ai_generation.PromptProvenanceRecord is src_claim_provenance.PromptProvenanceRecord
    assert ai_generation.ClaimProvenanceRecord is src_claim_provenance.ClaimProvenanceRecord
    assert ai_generation.make_claim_record is src_claim_provenance.make_claim_record
    assert ai_generation.resolve_ingestion_gate is src_claim_provenance.resolve_ingestion_gate
    assert ai_generation.ClaimOrigin is src_claim_provenance.ClaimOrigin
    assert ai_generation.ClaimSupportStatus is src_claim_provenance.ClaimSupportStatus
    assert ai_generation.DiscourseSourceType is src_claim_provenance.DiscourseSourceType
    assert ai_generation.DiscourseVerificationState is src_claim_provenance.DiscourseVerificationState
    assert ai_generation.DiscourseSourceMetadata is src_claim_provenance.DiscourseSourceMetadata
    assert ai_generation.hash_claim_text is src_claim_provenance.hash_claim_text
    assert ai_generation.is_long_form_source_backed is src_claim_provenance.is_long_form_source_backed
    assert ai_generation.HIGH_RISK_INSUFFICIENT_ORIGINS is src_claim_provenance.HIGH_RISK_INSUFFICIENT_ORIGINS
    assert ai_generation.EVIDENCE_ORIGIN_BRIDGE is src_claim_provenance.EVIDENCE_ORIGIN_BRIDGE
    assert ai_generation.INGESTION_GATE_PASSING is src_claim_provenance.INGESTION_GATE_PASSING
    assert ai_generation.INGESTION_GATE_BLOCKING is src_claim_provenance.INGESTION_GATE_BLOCKING


# ---------------------------------------------------------------------------
# Object identity -- ingestion_gate source
# ---------------------------------------------------------------------------


def test_ingestion_gate_identity():
    assert ingestion_gate.IngestionResult is src_ingestion_gate.IngestionResult
    assert ingestion_gate.IngestionRecord is src_ingestion_gate.IngestionRecord
    assert ingestion_gate.IngestionGate is src_ingestion_gate.IngestionGate
    assert ingestion_gate.VALID_TARGETS is src_ingestion_gate.VALID_TARGETS
    assert ingestion_gate.IngestionVerificationState is src_shared_envelope.IngestionVerificationState


# ---------------------------------------------------------------------------
# Boundary assertions
# ---------------------------------------------------------------------------


def test_no_runtime_memory_imports():
    for path in PROVENANCE_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "runtime.memory" not in text, f"{path} imports runtime.memory"
        assert "runtime/memory/" not in text.replace("\\", "/"), f"{path} references runtime/memory/"


def test_facade_files_define_no_provenance_behavior():
    """Each facade file body must be import + __all__ + module docstring only.

    Heuristic: no `def`, no `class` statements outside the docstring.
    """
    for path in PROVENANCE_FACADE_FILES:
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


SPECULATIVE_NAMES = ("ProvenanceRecord", "AIGenerationRecord", "DocumentIngestionProof")


def test_no_speculative_names_on_provenance_package():
    for spec in SPECULATIVE_NAMES:
        assert not hasattr(provenance, spec), (
            f"speculative name {spec!r} unexpectedly present on provenance package"
        )


def test_no_speculative_names_on_ai_generation():
    for spec in SPECULATIVE_NAMES:
        if hasattr(src_claim_provenance, spec):
            continue  # exempt if source already defines it
        assert not hasattr(ai_generation, spec), (
            f"speculative name {spec!r} unexpectedly present on ai_generation"
        )


def test_no_speculative_names_on_ingestion_gate():
    for spec in SPECULATIVE_NAMES:
        if hasattr(src_ingestion_gate, spec) or hasattr(src_shared_envelope, spec):
            continue  # exempt if source already defines it
        assert not hasattr(ingestion_gate, spec), (
            f"speculative name {spec!r} unexpectedly present on ingestion_gate"
        )
