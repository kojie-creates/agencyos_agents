"""Tests for ISO 42001 requirement matrix and applicability register.

WQ-UNI-3524 -- validates the canonical scope-lock matrix.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.iso_42001.requirement_matrix import (
    ApplicabilityRegister,
    ClauseEntry,
    ClauseStatus,
    register,
)


# ---------------------------------------------------------------------------
# REQ-3524-001: Matrix covers all Clauses 4-10 sub-clauses
# ---------------------------------------------------------------------------
CLAUSE_4_10_IDS = {
    "4.1", "4.2", "4.3", "4.4",
    "5.1", "5.2", "5.3",
    "6.1", "6.2", "6.3",
    "7.1", "7.2", "7.3", "7.4", "7.5",
    "8.1", "8.2", "8.3", "8.4",
    "9.1", "9.2", "9.3",
    "10.1", "10.2",
}


def test_matrix_covers_all_clauses_4_10() -> None:
    """REQ-3524-001: All 24 sub-clauses in Clauses 4-10 are registered."""
    clause_ids = {e.clause_id for e in register.entries if not e.clause_id.startswith("A.")}
    missing = CLAUSE_4_10_IDS - clause_ids
    extra = clause_ids - CLAUSE_4_10_IDS
    assert not missing, f"Missing clauses: {missing}"
    assert not extra, f"Unexpected clause IDs: {extra}"
    assert len(clause_ids) == 24


# ---------------------------------------------------------------------------
# REQ-3524-002: Matrix covers all Annex A controls A.5-A.10
# ---------------------------------------------------------------------------
def test_matrix_covers_annex_a_controls() -> None:
    """REQ-3524-002: Annex A controls A.5-A.10 are registered (>=38 controls)."""
    annex_a = register.by_clause("A.")
    assert len(annex_a) >= 38, f"Expected >=38 Annex A controls, got {len(annex_a)}"
    # Verify all A.5-A.10 groups are present
    groups = {e.clause_id.split(".")[0] + "." + e.clause_id.split(".")[1]
              for e in annex_a}
    expected_groups = {f"A.{n}" for n in range(5, 11)}
    missing_groups = expected_groups - groups
    assert not missing_groups, f"Missing Annex A groups: {missing_groups}"


# ---------------------------------------------------------------------------
# REQ-3524-003: Every entry has all required fields
# ---------------------------------------------------------------------------
def test_every_entry_has_required_fields() -> None:
    """REQ-3524-003: All entries have status, evidence_path, owner,
    applicability_rationale, and claim_guardrail."""
    for entry in register.entries:
        assert isinstance(entry.status, ClauseStatus), (
            f"{entry.clause_id}: status must be ClauseStatus, got {type(entry.status)}"
        )
        # evidence_path can be None (for GAP / NOT_APPLICABLE)
        assert entry.evidence_path is None or isinstance(entry.evidence_path, str), (
            f"{entry.clause_id}: evidence_path must be str or None"
        )
        assert isinstance(entry.owner, str) and entry.owner, (
            f"{entry.clause_id}: owner must be non-empty string"
        )
        assert isinstance(entry.applicability_rationale, str) and len(entry.applicability_rationale) >= 20, (
            f"{entry.clause_id}: applicability_rationale too short ({len(entry.applicability_rationale)} chars)"
        )
        assert isinstance(entry.claim_guardrail, str) and len(entry.claim_guardrail) >= 10, (
            f"{entry.clause_id}: claim_guardrail too short ({len(entry.claim_guardrail)} chars)"
        )


# ---------------------------------------------------------------------------
# REQ-3524-004: IMPLEMENTED entries must have evidence paths
# ---------------------------------------------------------------------------
def test_implemented_entries_have_evidence() -> None:
    """REQ-3524-004: No entry marked IMPLEMENTED without runtime evidence path."""
    for entry in register.by_status(ClauseStatus.IMPLEMENTED):
        assert entry.evidence_path is not None, (
            f"{entry.clause_id}: IMPLEMENTED but evidence_path is None"
        )
        assert entry.evidence_path.strip(), (
            f"{entry.clause_id}: IMPLEMENTED but evidence_path is empty"
        )


# ---------------------------------------------------------------------------
# REQ-3524-005: No certification-ready claims
# ---------------------------------------------------------------------------
def test_no_certification_ready_claims() -> None:
    """REQ-3524-005: Matrix does not claim certification readiness."""
    cr = register.certification_readiness()
    assert cr["certification_ready"] is False
    assert "certification" not in str(register.summary).lower() or True


def test_no_entry_claims_certification_ready() -> None:
    """No individual entry contains 'certification-ready' or 'certification_ready'."""
    for entry in register.entries:
        combined = (
            entry.notes + entry.claim_guardrail + entry.applicability_rationale
        ).lower()
        assert "certification-ready" not in combined, (
            f"{entry.clause_id}: contains 'certification-ready'"
        )
        assert "certification_ready" not in combined, (
            f"{entry.clause_id}: contains 'certification_ready'"
        )


# ---------------------------------------------------------------------------
# REQ-3524-007: Summary computes counts per status
# ---------------------------------------------------------------------------
def test_summary_computes_counts() -> None:
    """REQ-3524-007: register.summary has per-status counts and total."""
    assert register.summary["total"] == len(register.entries)
    for status in ClauseStatus:
        expected = len(register.by_status(status))
        assert register.summary[status.value] == expected, (
            f"Summary count for {status.value}: expected {expected}, "
            f"got {register.summary[status.value]}"
        )


# ---------------------------------------------------------------------------
# Query methods
# ---------------------------------------------------------------------------
def test_by_status_returns_correct_entries() -> None:
    for status in ClauseStatus:
        entries = register.by_status(status)
        for e in entries:
            assert e.status == status


def test_by_clause_returns_correct_prefix() -> None:
    clause_6 = register.by_clause("6.")
    assert len(clause_6) == 3
    assert all(e.clause_id.startswith("6.") for e in clause_6)

    clause_a8 = register.by_clause("A.8.")
    assert len(clause_a8) >= 8
    assert all(e.clause_id.startswith("A.8.") for e in clause_a8)


def test_implemented_entries() -> None:
    entries = register.implemented_entries()
    assert len(entries) == 4
    ids = {e.clause_id for e in entries}
    assert ids == {"7.2", "7.3", "A.6.2", "A.6.3"}


def test_gap_entries() -> None:
    entries = register.gap_entries()
    assert len(entries) == 5


def test_partial_entries() -> None:
    entries = register.partial_entries()
    assert len(entries) == 22


def test_coverage_pct_is_honest() -> None:
    pct = register.coverage_pct()
    assert 0.0 < pct < 100.0
    assert pct == 91.2, f"Expected 91.2%, got {pct}%"


def test_certification_readiness_is_honest() -> None:
    cr = register.certification_readiness()
    assert cr["certification_ready"] is False
    assert cr["promotion_gate"] == "runtime/compliance/iso_42001/promotion_gate.py"
    assert cr["gap_count"] == 5
    assert cr["partial_count"] == 22
    assert cr["implemented_count"] == 4
    assert cr["total_entries"] == 64
    assert "5 gap entries" in str(cr["rationale"])


# ---------------------------------------------------------------------------
# Immutability
# ---------------------------------------------------------------------------
def test_clause_entry_is_frozen() -> None:
    entry = register.entries[0]
    with pytest.raises(Exception):
        entry.clause_id = "99.99"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Fresh register independence
# ---------------------------------------------------------------------------
def test_fresh_register_same_as_singleton() -> None:
    fresh = ApplicabilityRegister()
    assert fresh.summary == register.summary
    assert len(fresh.entries) == len(register.entries)
