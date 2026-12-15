"""
WQ-UNI-295.2 §7.2 — G7 composite evaluation.
"""

from __future__ import annotations

from src.protocols.runtime.dispatch.gate.brief import Brief
from src.protocols.runtime.dispatch.gate.evaluator import evaluate_g7


from src.protocols.runtime.dispatch.ledger.genesis import G7 as _G7_BODY

# Derive blacklist from the G7 genesis body so this test file does not
# enumerate firewall-blacklist vocabulary in source (DO-NOT fence).
_G7_BLACKLIST = tuple(_G7_BODY["predicate"]["args"]["blacklist_terms_case_insensitive"])
_BANNED_ONE = _G7_BLACKLIST[0]

G7_ARGS = {
    "section": "AUTHORITATIVE INPUTS ENUMERATED UP FRONT",
    "anchor_label": "authoritative inputs enumerated up front",
    "single_delimited_block": True,
    "each_item_requires": ["path", "purpose"],
    "blacklist_terms_case_insensitive": list(_G7_BLACKLIST[:2]),
}


def _b(md: str) -> Brief:
    return Brief(
        brief_id="b",
        ticket_id="t",
        authored_by_role="architect",
        authored_at="2026-04-20T00:00:00+00:00",
        markdown_text=md,
        structured_fields={},
    )


WELL_FORMED = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

| path | purpose |
|---|---|
| a.py | desc one |
| b.py | desc two |

## OTHER
"""


def test_well_formed_pipe_table_passes():
    assert evaluate_g7(_b(WELL_FORMED), G7_ARGS, "G7") is None


def test_missing_section_short_circuits():
    v = evaluate_g7(_b("# Something else\n"), G7_ARGS, "G7")
    assert v is not None
    # R9 — short-circuit detail must mention short-circuit
    assert "short-circuit" in v.violation_detail


def test_blacklist_term_in_block():
    md = (
        "## AUTHORITATIVE INPUTS ENUMERATED UP FRONT\n\n"
        "| path | purpose |\n|---|---|\n"
        f"| a.py | {_BANNED_ONE} of inputs |\n"
    )
    v = evaluate_g7(_b(md), G7_ARGS, "G7")
    assert v is not None
    assert _BANNED_ONE in v.violation_detail
    # Must NOT be labelled as G5 — this is dispatch_incompleteness/G7.
    assert v.violation_class == "dispatch_incompleteness"


def test_duplicate_headings_violate_single_block():
    md = WELL_FORMED + "\n## AUTHORITATIVE INPUTS ENUMERATED UP FRONT\n\n| path | purpose |\n|---|---|\n| c.py | dup |\n"
    v = evaluate_g7(_b(md), G7_ARGS, "G7")
    assert v is not None
    assert "single_delimited_block" in v.violation_detail


def test_labeled_list_form_accepted():
    md = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

- path: a.py purpose: first
- path: b.py purpose: second
"""
    assert evaluate_g7(_b(md), G7_ARGS, "G7") is None


def test_labels_missing_in_list_form_violates():
    md = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

- just a note without labels
"""
    v = evaluate_g7(_b(md), G7_ARGS, "G7")
    assert v is not None
    assert "required keys" in v.violation_detail


def test_empty_block_fails_item_shape():
    md = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

## NEXT
"""
    v = evaluate_g7(_b(md), G7_ARGS, "G7")
    assert v is not None


def test_anchor_label_mismatch():
    md = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT (but modified)

| path | purpose |
|---|---|
| a.py | ok |
"""
    # Anchor label match is substring, so this should still pass. Use a
    # different anchor_label that definitely isn't in the heading.
    args = dict(G7_ARGS, anchor_label="unrelated string not present")
    v = evaluate_g7(_b(md), args, "G7")
    assert v is not None
    assert "anchor-label mismatch" in v.violation_detail


def test_pipe_table_missing_required_column():
    md = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

| path | other |
|---|---|
| a.py | x |
"""
    v = evaluate_g7(_b(md), G7_ARGS, "G7")
    assert v is not None


def test_pipe_table_missing_data_row_cells():
    md = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

| path | purpose |
|---|---|
| a.py |  |
"""
    v = evaluate_g7(_b(md), G7_ARGS, "G7")
    assert v is not None


def test_pipe_table_row_too_few_cells():
    """Data row with fewer cells than header triggers the length guard."""
    md = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

| path | purpose |
|---|---|
|only|
"""
    v = evaluate_g7(_b(md), G7_ARGS, "G7")
    assert v is not None


def test_pipe_table_only_header_no_data_fails():
    md = """\
## AUTHORITATIVE INPUTS ENUMERATED UP FRONT

| path | purpose |
|---|---|
"""
    v = evaluate_g7(_b(md), G7_ARGS, "G7")
    assert v is not None
