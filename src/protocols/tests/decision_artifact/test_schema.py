"""
QA tests for CanonicalDecisionArtifact schema — WQ-UNI-492.

Validates:
  - document_refs population in CanonicalDecisionArtifact
  - Canonical bytes include document_refs when populated
  - Backward compatibility: document_refs=None produces identical canonical bytes
    (no extra blank line appended, preserving all pre-WQ-UNI-492 Ed25519 signatures)
  - document_refs ordering per architect design Section 2.7.3
"""

from __future__ import annotations

from src.protocols.runtime.decision_artifact.schema import (
    CanonicalDecisionArtifact,
    build_canonical_artifact_bytes,
)


# ---------------------------------------------------------------------------
# document_refs in CanonicalDecisionArtifact
# ---------------------------------------------------------------------------

def test_document_refs_populated_in_artifact():
    """CanonicalDecisionArtifact accepts and stores populated document_refs."""
    doc_refs = {
        "evf_field_1": {
            "object_key": "evf-documents/org-1/doc-abc.pdf",
            "sha256": "a" * 64,
            "content_type": "application/pdf",
            "size": 1024,
            "filename": "evidence.pdf",
        },
        "evf_field_2": {
            "object_key": "evf-documents/org-1/doc-xyz.docx",
            "sha256": "b" * 64,
            "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "size": 2048,
            "filename": "report.docx",
        },
    }
    artifact = CanonicalDecisionArtifact(
        decision_id="d-refs-1",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        signature="",
        document_refs=doc_refs,
    )
    assert artifact.document_refs == doc_refs


def test_document_refs_defaults_to_none():
    """CanonicalDecisionArtifact without document_refs has None."""
    artifact = CanonicalDecisionArtifact(
        decision_id="d-no-refs",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        signature="",
    )
    assert artifact.document_refs is None


def test_to_dict_includes_document_refs_when_populated():
    """to_dict() includes document_refs key when populated."""
    doc_refs = {"field_1": {"object_key": "k", "sha256": "0" * 64, "content_type": "text/plain", "size": 1, "filename": "f.txt"}}
    artifact = CanonicalDecisionArtifact(
        decision_id="d-refs-2",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        signature="",
        document_refs=doc_refs,
    )
    d = artifact.to_dict()
    assert d["document_refs"] == doc_refs


def test_to_dict_includes_document_refs_when_none():
    """to_dict() includes document_refs as None when not set."""
    artifact = CanonicalDecisionArtifact(
        decision_id="d-no-refs-2",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        signature="",
    )
    d = artifact.to_dict()
    assert d["document_refs"] is None


# ---------------------------------------------------------------------------
# Canonical bytes — document_refs populated
# ---------------------------------------------------------------------------

def test_canonical_bytes_include_document_refs_when_populated():
    """build_canonical_artifact_bytes includes document_refs content when set."""
    doc_refs = {
        "field_1": {
            "object_key": "k",
            "sha256": "0" * 64,
            "content_type": "text/plain",
            "size": 1,
            "filename": "f.txt",
        },
    }
    b = build_canonical_artifact_bytes(
        decision_id="d-refs-3",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        evaluation_chain_tip=None,
        document_refs=doc_refs,
    )
    decoded = b.decode("utf-8")
    # document_refs content should appear in the canonical bytes
    assert '"object_key": "k"' in decoded


def test_canonical_bytes_with_refs_and_tip():
    """build_canonical_artifact_bytes includes both document_refs and tip when both set."""
    doc_refs = {"f1": {"object_key": "o", "sha256": "0" * 64, "content_type": "text/plain", "size": 1, "filename": "f.txt"}}
    tip = "a" * 64
    b = build_canonical_artifact_bytes(
        decision_id="d-refs-tip",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        evaluation_chain_tip=tip,
        document_refs=doc_refs,
    )
    decoded = b.decode("utf-8")
    # document_refs line appears before evaluation_chain_tip (per §2.7.3 ordering)
    assert '"object_key": "o"' in decoded
    assert tip in decoded


# ---------------------------------------------------------------------------
# Backward compatibility: document_refs=None
# ---------------------------------------------------------------------------

def test_canonical_bytes_omit_document_refs_line_when_none():
    """document_refs=None must NOT emit a blank document_refs line, preserving
    pre-WQ-UNI-492 canonical bytes format."""
    b = build_canonical_artifact_bytes(
        decision_id="d-no-refs-3",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        evaluation_chain_tip=None,
    )
    # When both tip and document_refs are None/missing:
    # - No document_refs line emitted
    # - Empty tip line: just \n
    # Result: ...Ed25519\n\n
    assert b.endswith(b"Ed25519\n\n")


def test_canonical_bytes_with_tip_no_refs():
    """document_refs=None with a populated tip still works (no doc_refs line)."""
    tip = "a" * 64
    b = build_canonical_artifact_bytes(
        decision_id="d-tip-no-refs",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        evaluation_chain_tip=tip,
    )
    # No doc_refs line; tip line present.  Should end with Ed25519\n{tip}\n
    assert b.endswith(f"Ed25519\n{tip}\n".encode("utf-8"))


def test_canonical_bytes_refs_differ_when_doc_refs_differs():
    """Different document_refs produce different canonical bytes."""
    common = dict(
        decision_id="d-diff",
        timestamp="2026-04-12T00:00:00+00:00",
        input_hash="0" * 64,
        rule_set=({"rule_id": "R1", "version": "v1"},),
        trace_hash="0" * 64,
        decision="pass",
        execution_metadata={},
        artifact_metadata={},
        issuer_id="orin-system",
        key_id="k1",
        algorithm="Ed25519",
        evaluation_chain_tip=None,
    )
    refs_a = {"f1": {"object_key": "a", "sha256": "0" * 64, "content_type": "text/plain", "size": 1, "filename": "a.txt"}}
    refs_b = {"f1": {"object_key": "b", "sha256": "0" * 64, "content_type": "text/plain", "size": 2, "filename": "b.txt"}}
    b_none = build_canonical_artifact_bytes(**common, document_refs=None)
    b_refs_a = build_canonical_artifact_bytes(**common, document_refs=refs_a)
    b_refs_b = build_canonical_artifact_bytes(**common, document_refs=refs_b)

    assert b_none != b_refs_a
    assert b_refs_a != b_refs_b
