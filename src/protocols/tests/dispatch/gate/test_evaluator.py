"""
WQ-UNI-295.2 §7.1 — per-predicate evaluator coverage.

Direct calls into the predicate functions, no ledger, no audit.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.dispatch.gate.brief import Brief
from src.protocols.runtime.dispatch.gate.evaluator import (
    EVALUATORS,
    evaluate_must_contain_field,
    evaluate_must_contain_section,
    evaluate_must_enumerate,
    evaluate_must_equal_numeric,
    evaluate_must_not_contain_term,
)
from src.protocols.runtime.dispatch.ledger.schema import ALLOWED_PREDICATE_KINDS


def _brief(markdown: str = "", **fields) -> Brief:
    return Brief(
        brief_id="b",
        ticket_id="t",
        authored_by_role=fields.pop("role", "architect"),
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=markdown,
        structured_fields=dict(fields),
    )


def test_dispatch_table_matches_closed_enum():
    assert set(EVALUATORS.keys()) == set(ALLOWED_PREDICATE_KINDS)


# -- must_contain_section --------------------------------------------------


def test_section_scalar_pass():
    b = _brief("## DO NOT\nbody")
    assert evaluate_must_contain_section(
        b, {"section": "DO NOT", "non_empty": True}, "G3"
    ) is None


def test_section_scalar_missing():
    b = _brief("# Other\nbody")
    v = evaluate_must_contain_section(b, {"section": "DO NOT"}, "G3")
    assert v is not None
    assert "missing" in v.violation_detail


def test_section_non_empty_failure():
    b = _brief("## DO NOT\n\n## NEXT\n")
    v = evaluate_must_contain_section(
        b, {"section": "DO NOT", "non_empty": True}, "G3"
    )
    assert v is not None
    assert "empty" in v.violation_detail


def test_section_non_empty_at_eof_is_empty():
    b = _brief("## DO NOT\n   \n")
    v = evaluate_must_contain_section(
        b, {"section": "DO NOT", "non_empty": True}, "G3"
    )
    assert v is not None


def test_section_list_all_present():
    md = "## A\nx\n## B\ny\n"
    b = _brief(md)
    assert evaluate_must_contain_section(
        b, {"sections": ["A", "B"]}, "G6"
    ) is None


def test_section_list_one_missing():
    b = _brief("## A\nx\n")
    v = evaluate_must_contain_section(b, {"sections": ["A", "B"]}, "G6")
    assert v is not None


# -- must_contain_field ----------------------------------------------------


def test_field_all_present():
    b = _brief("", a=1, b="x")
    assert evaluate_must_contain_field(b, {"fields": ["a", "b"]}, "G1") is None


def test_field_missing():
    b = _brief("", a=1)
    v = evaluate_must_contain_field(b, {"fields": ["a", "b"]}, "G1")
    assert v is not None
    assert "missing" in v.violation_detail


@pytest.mark.parametrize("val", [None, "", [], {}])
def test_field_empty_values_rejected(val):
    b = _brief("", a=val)
    v = evaluate_must_contain_field(b, {"fields": ["a"]}, "G1")
    assert v is not None
    assert "empty" in v.violation_detail


# -- must_not_contain_term -------------------------------------------------


def test_term_clean():
    b = _brief("benign content")
    assert evaluate_must_not_contain_term(
        b, {"terms_case_insensitive": ["banned"]}, "G5"
    ) is None


def test_term_hit_case_insensitive():
    b = _brief("here is BaNnEd stuff")
    v = evaluate_must_not_contain_term(
        b, {"terms_case_insensitive": ["banned"]}, "G5"
    )
    assert v is not None
    assert v.evidence_excerpt
    assert "char_offset" in v.violation_location


def test_term_firewall_flag_ps_allowed():
    b = _brief("contains BANNED", role="product_steward",
              firewall_definition_artifact=True)
    assert evaluate_must_not_contain_term(
        b, {"terms_case_insensitive": ["banned"]}, "G5"
    ) is None


def test_term_firewall_flag_non_ps_rejected():
    b = _brief("contains BANNED", role="architect",
              firewall_definition_artifact=True)
    v = evaluate_must_not_contain_term(
        b, {"terms_case_insensitive": ["banned"]}, "G5"
    )
    assert v is not None


def test_term_multiple_hits_all_reported():
    b = _brief("AAA then BBB")
    v = evaluate_must_not_contain_term(
        b, {"terms_case_insensitive": ["AAA", "BBB"]}, "G5"
    )
    assert v is not None
    assert "AAA" in v.violation_detail and "BBB" in v.violation_detail


# -- must_equal_numeric ----------------------------------------------------


def test_numeric_equal_pass():
    b = _brief("", coverage_pct=100)
    assert evaluate_must_equal_numeric(
        b, {"field": "coverage_pct", "value": 100}, "G4"
    ) is None


def test_numeric_not_equal_no_bridge_fails():
    b = _brief("", coverage_pct=99)
    v = evaluate_must_equal_numeric(
        b, {"field": "coverage_pct", "value": 100}, "G4"
    )
    assert v is not None
    assert "no pragma_bridge" in v.violation_detail


def test_numeric_pragma_bridge_with_evidence_pass():
    b = _brief(
        "",
        coverage_pct=97,
        pragma_bridge=True,
        pragma_evidence=[{"path": "x.py", "line": 3, "justification": "unreachable"}],
    )
    assert evaluate_must_equal_numeric(
        b, {"field": "coverage_pct", "value": 100}, "G4"
    ) is None


def test_numeric_pragma_bridge_empty_evidence_fails():
    b = _brief("", coverage_pct=97, pragma_bridge=True, pragma_evidence=[])
    v = evaluate_must_equal_numeric(
        b, {"field": "coverage_pct", "value": 100}, "G4"
    )
    assert v is not None
    assert "pragma_evidence is empty" in v.violation_detail


def test_numeric_pragma_bridge_missing_evidence_fails():
    b = _brief("", coverage_pct=97, pragma_bridge=True)
    v = evaluate_must_equal_numeric(
        b, {"field": "coverage_pct", "value": 100}, "G4"
    )
    assert v is not None


def test_numeric_pragma_evidence_non_dict_fails():
    b = _brief(
        "",
        coverage_pct=97,
        pragma_bridge=True,
        pragma_evidence=["not a dict"],
    )
    v = evaluate_must_equal_numeric(
        b, {"field": "coverage_pct", "value": 100}, "G4"
    )
    assert v is not None
    assert "must be dicts" in v.violation_detail


def test_numeric_pragma_evidence_missing_key_fails():
    b = _brief(
        "",
        coverage_pct=97,
        pragma_bridge=True,
        pragma_evidence=[{"path": "x.py", "line": 3}],  # missing justification
    )
    v = evaluate_must_equal_numeric(
        b, {"field": "coverage_pct", "value": 100}, "G4"
    )
    assert v is not None
    assert "justification" in v.violation_detail


# -- must_enumerate --------------------------------------------------------


def test_enumerate_pass():
    b = _brief("", items=[{"path": "a", "purpose": "b"}])
    assert evaluate_must_enumerate(
        b,
        {"field": "items", "min_count": 1, "each_item_requires": ["path", "purpose"]},
        "Gx",
    ) is None


def test_enumerate_not_a_list():
    b = _brief("", items="nope")
    v = evaluate_must_enumerate(b, {"field": "items"}, "Gx")
    assert v is not None
    assert "must be a list" in v.violation_detail


def test_enumerate_too_few():
    b = _brief("", items=[])
    v = evaluate_must_enumerate(b, {"field": "items", "min_count": 1}, "Gx")
    assert v is not None
    assert "at least 1" in v.violation_detail


def test_enumerate_non_dict_entry():
    b = _brief("", items=["oops"])
    v = evaluate_must_enumerate(b, {"field": "items", "min_count": 1}, "Gx")
    assert v is not None
    assert "must be a dict" in v.violation_detail


def test_enumerate_missing_key():
    b = _brief("", items=[{"path": "a"}])
    v = evaluate_must_enumerate(
        b,
        {"field": "items", "min_count": 1, "each_item_requires": ["path", "purpose"]},
        "Gx",
    )
    assert v is not None
    assert "purpose" in v.violation_detail
