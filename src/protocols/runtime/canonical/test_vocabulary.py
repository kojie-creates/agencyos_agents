"""
WQ-164 — Tests for vocabulary consistency enforcement.

Tests:
  1. validate_term() recognises context terms
  2. validate_term() rejects unknown terms
  3. resolve_synonym() maps known synonyms to context forms
  4. resolve_synonym() returns False for unknown terms
  5. scan_text_for_violations() detects synonym drift
  6. scan_text_for_violations() detects prohibited phrases
  7. scan_text_for_violations() allows schema field name exceptions
  8. vocabulary_report() produces correct structure
  9. Registry consistency: all SYNONYM_MAP values exist in context_VOCABULARY
"""

import pytest

from .vocabulary import (
    context_VOCABULARY,
    SYNONYM_MAP,
    validate_term,
    resolve_synonym,
    scan_text_for_violations,
    vocabulary_report,
)


# ---------------------------------------------------------------------------
# 1. validate_term — context terms
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "term",
    [
        "admissible",
        "inadmissible",
        "unresolved",
        "implementation",
        "structural_design",
        "validation",
        "resolution",
        "decision",
        "boundary",
        "creation",
        "care",
        "insight",
        "clarify",
        "reflect",
        "resolve",
        "denial_artifact",
        "non_event",
        "pre_routing",
        "commit_boundary",
        "execution_boundary",
        "dispatch_cleared",
        "replayable_admissibility",
    ],
)
def test_validate_context_term(term: str) -> None:
    is_context, entry = validate_term(term)
    assert is_context is True
    assert entry is not None
    assert entry.context_term == term


# ---------------------------------------------------------------------------
# 2. validate_term — unknown terms
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "term",
    [
        "foobar",
        "banana",
        "random_word",
        "not_a_real_term",
    ],
)
def test_validate_unknown_term(term: str) -> None:
    is_context, entry = validate_term(term)
    assert is_context is False
    assert entry is None


# ---------------------------------------------------------------------------
# 3. resolve_synonym — known synonyms
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "synonym,expected_context",
    [
        ("admitted", "admissible"),
        ("rejected", "inadmissible"),
        ("pending", "unresolved"),
        ("implementation_task", "implementation"),
        ("design", "structural_design"),
        ("verification", "validation"),
        ("no_op", "non_event"),
        ("pre_route", "pre_routing"),
        ("proof", "replayable_admissibility"),
        ("steward", "product_steward"),
        ("dev", "engineering"),
        ("tester", "qa_tester"),
        ("rtk", "runtime_truth_keeper"),
    ],
)
def test_resolve_known_synonym(synonym: str, expected_context: str) -> None:
    is_synonym, context, entry = resolve_synonym(synonym)
    assert is_synonym is True
    assert context == expected_context
    assert entry is not None


# ---------------------------------------------------------------------------
# 4. resolve_synonym — unknown terms
# ---------------------------------------------------------------------------


def test_resolve_unknown_term() -> None:
    is_synonym, context, entry = resolve_synonym("zzz_not_a_term")
    assert is_synonym is False
    assert context == ""
    assert entry is None


# ---------------------------------------------------------------------------
# 5. resolve_synonym — already context
# ---------------------------------------------------------------------------


def test_resolve_already_context() -> None:
    is_synonym, context, entry = resolve_synonym("admissible")
    assert is_synonym is False  # Not a synonym — it IS context
    assert context == "admissible"
    assert entry is not None


# ---------------------------------------------------------------------------
# 6. scan_text — synonym drift detection
# ---------------------------------------------------------------------------


def test_scan_detects_synonym_drift() -> None:
    text = "The state was admitted to the system."
    violations = scan_text_for_violations(text, check_prohibited=False)
    assert len(violations) >= 1
    assert violations[0].violation_type == "synonym_drift"
    assert violations[0].context_form == "admissible"


def test_scan_detects_implementation_task_drift() -> None:
    text = "Signal: implementation_task"
    violations = scan_text_for_violations(text, check_prohibited=False)
    assert any(v.offending_term == "implementation_task" for v in violations)


# ---------------------------------------------------------------------------
# 7. scan_text — prohibited phrases
# ---------------------------------------------------------------------------


def test_scan_detects_prohibited_proof_phrase() -> None:
    text = "The system provides cryptographic proof of admissibility."
    violations = scan_text_for_violations(text, check_synonyms=False)
    assert any(v.violation_type == "prohibited_use" for v in violations)


def test_scan_detects_unscoped_complete_enforcement() -> None:
    text = "We have complete enforcement of the admissibility constraint."
    violations = scan_text_for_violations(text, check_synonyms=False)
    assert any(v.violation_type == "prohibited_use" for v in violations)


# ---------------------------------------------------------------------------
# 8. scan_text — schema field name exceptions
# ---------------------------------------------------------------------------


def test_scan_allows_proof_in_schema_field() -> None:
    text = 'field_name = "admissibility_proof"'
    violations = scan_text_for_violations(text, check_prohibited=False)
    # "proof" alone should not fire when it's inside admissibility_proof
    proof_violations = [v for v in violations if v.offending_term == "proof"]
    assert len(proof_violations) == 0


def test_scan_allows_proof_emitter_reference() -> None:
    text = "from src.protocols.runtime.admissibility.proof_emitter import emit"
    violations = scan_text_for_violations(text, check_prohibited=False)
    proof_violations = [v for v in violations if v.offending_term == "proof"]
    assert len(proof_violations) == 0


# ---------------------------------------------------------------------------
# 9. vocabulary_report structure
# ---------------------------------------------------------------------------


def test_vocabulary_report_structure() -> None:
    text = "The state was admitted and the result was rejected."
    violations = scan_text_for_violations(text, check_prohibited=False)
    report = vocabulary_report(violations)
    assert "total_violations" in report
    assert "by_type" in report
    assert "by_location" in report
    assert "violations" in report
    assert report["total_violations"] >= 2


# ---------------------------------------------------------------------------
# 10. Registry consistency: synonym targets exist in vocabulary
# ---------------------------------------------------------------------------


def test_synonym_targets_exist_in_vocabulary() -> None:
    missing = []
    for synonym, context in SYNONYM_MAP.items():
        if context not in context_VOCABULARY:
            missing.append((synonym, context))
    assert missing == [], f"Synonym targets not in context_VOCABULARY: {missing}"


# ---------------------------------------------------------------------------
# 11. No empty definitions in vocabulary
# ---------------------------------------------------------------------------


def test_no_empty_definitions() -> None:
    empty = [
        term
        for term, entry in context_VOCABULARY.items()
        if not entry.definition.strip()
    ]
    assert empty == [], f"Terms with empty definitions: {empty}"


# ---------------------------------------------------------------------------
# 12. context term matches key
# ---------------------------------------------------------------------------


def test_context_term_matches_key() -> None:
    mismatched = [
        (key, entry.context_term)
        for key, entry in context_VOCABULARY.items()
        if key != entry.context_term
    ]
    assert mismatched == [], f"Key/context_term mismatches: {mismatched}"
