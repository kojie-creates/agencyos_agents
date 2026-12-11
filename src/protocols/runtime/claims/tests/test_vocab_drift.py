"""WQ-UNI-3351 test surface.

Covers:
  * REQ-1 loader validation
  * REQ-2 markdown / python / marketing scanners (clean + dirty + missing)
  * REQ-3 drift derivation (banned + uncatalogued + first-observation)
  * REQ-4 acceptance gate (open list + close + MissingAcceptanceError)
  * REQ-5 CLI exit codes 0 / 2
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.claims.store import (
    MissingAcceptanceError as StoreMissingAcceptanceError,
    VocabAcceptance as StoreVocabAcceptance,
)
from src.protocols.runtime.claims.vocab_drift import (
    MissingAcceptanceError,
    ScanHit,
    ValidationError,
    VocabAcceptance,
    VocabAcceptanceStore,
    VocabDriftEvent,
    VocabTerm,
    derive_drift_events,
    load_vocabulary,
    scan_markdown,
    scan_marketing,
    scan_python,
    _stem,
)
from tools.claims.run_vocab_drift import main as cli_main


FIXTURES = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "vocab_drift"
VOCAB_FILE = (
    Path(__file__).resolve().parents[3]
    / "context"
    / "governance"
    / "controlled_vocabulary.yaml"
)


# ---------------------------------------------------------------------------
# REQ-1: loader
# ---------------------------------------------------------------------------


def test_load_vocabulary_ok():
    terms = load_vocabulary(VOCAB_FILE)
    assert any(t.canonical_form == "OBEXGATE" for t in terms)
    assert all(t.owner for t in terms)


def test_load_vocabulary_rejects_duplicate_canonical(tmp_path):
    p = tmp_path / "v.yaml"
    p.write_text(
        "terms:\n"
        "  - {term: a, canonical_form: A, owner: ps, banned_aliases: [], allowed_aliases: []}\n"
        "  - {term: b, canonical_form: A, owner: ps, banned_aliases: [], allowed_aliases: []}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="duplicate"):
        load_vocabulary(p)


def test_load_vocabulary_requires_owner(tmp_path):
    p = tmp_path / "v.yaml"
    p.write_text(
        "terms:\n  - {term: a, canonical_form: A, owner: ''}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="owner"):
        load_vocabulary(p)


def test_load_vocabulary_rejects_malformed(tmp_path):
    p = tmp_path / "v.yaml"
    p.write_text("[]", encoding="utf-8")
    with pytest.raises(ValidationError, match="terms"):
        load_vocabulary(p)


# ---------------------------------------------------------------------------
# REQ-2: scanners
# ---------------------------------------------------------------------------


@pytest.fixture
def terms():
    return load_vocabulary(VOCAB_FILE)


def test_scan_markdown_clean(terms):
    hits = scan_markdown([FIXTURES / "md_clean"], terms)
    # Clean file only contains canonical forms — those still surface as hits;
    # drift derivation filters them out, scanners are dumb (REQ-2).
    assert all(h.surface == "markdown" for h in hits)
    assert all(h.term_found in {"OBEXGATE", "InnerLight", "EVF", "PRISM", "Witness"} for h in hits)


def test_scan_markdown_dirty(terms):
    hits = scan_markdown([FIXTURES / "md_dirty"], terms)
    found = {h.term_found for h in hits}
    assert "Invariant" in found
    assert "Inner Light" in found
    assert "Prism" in found


def test_scan_markdown_empty_input(terms):
    assert scan_markdown([], terms) == []


def test_scan_markdown_missing_root(terms, tmp_path):
    assert scan_markdown([tmp_path / "no_such"], terms) == []


def test_scan_markdown_skips_unreadable(terms, tmp_path, monkeypatch):
    bad = tmp_path / "x.md"
    bad.write_bytes(b"\xff\xfe not utf8 \xff")
    # Should not raise; just skip.
    assert scan_markdown([tmp_path], terms) == []


def test_scan_python_dirty(terms):
    hits = scan_python([FIXTURES / "py_dirty"], terms)
    names = {h.term_found for h in hits}
    assert "INVARIANT" in names


def test_scan_python_empty(terms):
    assert scan_python([], terms) == []


def test_scan_python_missing_root(terms, tmp_path):
    assert scan_python([tmp_path / "no_such"], terms) == []


def test_scan_python_skips_syntax_error(terms, tmp_path):
    (tmp_path / "broken.py").write_text("def (((", encoding="utf-8")
    assert scan_python([tmp_path], terms) == []


def test_scan_python_skips_undecodable(terms, tmp_path):
    (tmp_path / "bad.py").write_bytes(b"\xff\xfe\xff")
    assert scan_python([tmp_path], terms) == []


def test_scan_marketing_dirty(terms):
    hits = scan_marketing([FIXTURES / "marketing_dirty"], terms)
    found = {h.term_found for h in hits}
    assert "Prism" in found
    assert "Invariant" in found


def test_scan_marketing_empty(terms):
    assert scan_marketing([], terms) == []


def test_scan_marketing_missing(terms, tmp_path):
    assert scan_marketing([tmp_path / "absent"], terms) == []


def test_scan_marketing_skips_undecodable(terms, tmp_path):
    (tmp_path / "x.txt").write_bytes(b"\xff\xfe")
    assert scan_marketing([tmp_path], terms) == []


# ---------------------------------------------------------------------------
# REQ-3: drift derivation
# ---------------------------------------------------------------------------


def test_derive_drift_emits_banned(terms):
    hit = ScanHit(surface="markdown", term_found="Invariant", location="x.md", line=1)
    events = derive_drift_events([hit], terms)
    assert len(events) == 1
    assert events[0].severity == "banned"
    assert events[0].suggested_canonical == "OBEXGATE"


def test_derive_drift_emits_uncatalogued_via_stem(terms):
    # "prismed" is not catalogued but stems to "prism" -> PRISM canonical.
    hit = ScanHit(surface="markdown", term_found="prismed", location="x.md", line=1)
    events = derive_drift_events([hit], terms)
    assert events and events[0].severity == "uncatalogued"
    assert events[0].suggested_canonical == "PRISM"


def test_derive_drift_first_observation_only(terms):
    hits = [
        ScanHit(surface="markdown", term_found="Invariant", location="x.md", line=1),
        ScanHit(surface="markdown", term_found="Invariant", location="x.md", line=99),
    ]
    events = derive_drift_events(hits, terms)
    assert len(events) == 1


def test_derive_drift_ignores_canonical(terms):
    hits = [ScanHit(surface="markdown", term_found="OBEXGATE", location="x.md", line=1)]
    assert derive_drift_events(hits, terms) == []


def test_derive_drift_ignores_unrelated_token(terms):
    hits = [ScanHit(surface="markdown", term_found="hippopotamus", location="x.md", line=1)]
    assert derive_drift_events(hits, terms) == []


def test_stem_strips_known_suffixes():
    assert _stem("prisming") == "prism"
    assert _stem("prismed") == "prism"
    assert _stem("prisms") == "prism"
    assert _stem("ok") == "ok"


# ---------------------------------------------------------------------------
# REQ-4: acceptance gate
# ---------------------------------------------------------------------------


def test_acceptance_store_lists_open():
    store = VocabAcceptanceStore()
    ev = VocabDriftEvent(
        term="obexgate", surface="markdown", location="x.md",
        suggested_canonical="OBEXGATE", severity="banned",
    )
    store.record_events([ev])
    store.record_events([ev])  # idempotent
    assert store.list_open_drift() == [ev]


def test_acceptance_close_requires_acceptance_row():
    store = VocabAcceptanceStore()
    ev = VocabDriftEvent(
        term="obexgate", surface="markdown", location="x.md",
        suggested_canonical="OBEXGATE", severity="banned",
    )
    store.record_events([ev])
    with pytest.raises(MissingAcceptanceError):
        store.close("obexgate", "markdown", "x.md")


def test_acceptance_close_after_accept_clears():
    store = VocabAcceptanceStore()
    ev = VocabDriftEvent(
        term="obexgate", surface="markdown", location="x.md",
        suggested_canonical="OBEXGATE", severity="banned",
    )
    store.record_events([ev])
    row = store.accept("obexgate", "OBEXGATE", "ps", datetime(2026, 5, 17, tzinfo=timezone.utc))
    assert row.accepted_by == "ps"
    store.close("obexgate", "markdown", "x.md")
    assert store.list_open_drift() == []


def test_acceptance_default_timestamp_when_omitted():
    store = VocabAcceptanceStore()
    row = store.accept("obexgate", "OBEXGATE", "ps")
    assert isinstance(row.accepted_at, datetime)


def test_store_reexports_acceptance_symbols():
    assert StoreMissingAcceptanceError is MissingAcceptanceError
    assert StoreVocabAcceptance is VocabAcceptance


# ---------------------------------------------------------------------------
# REQ-2/3 integration: scan fixture tree
# ---------------------------------------------------------------------------


def test_integration_scan_and_derive(terms):
    hits = (
        scan_markdown([FIXTURES / "md_clean", FIXTURES / "md_dirty"], terms)
        + scan_python([FIXTURES / "py_dirty"], terms)
        + scan_marketing([FIXTURES / "marketing_dirty"], terms)
    )
    events = derive_drift_events(hits, terms)
    by_term = {(e.term, e.surface) for e in events}
    assert ("obexgate", "markdown") in by_term
    assert ("innerlight", "markdown") in by_term
    assert ("prism", "marketing") in by_term
    assert ("obexgate", "python") in by_term


# ---------------------------------------------------------------------------
# REQ-5: CLI
# ---------------------------------------------------------------------------


def test_cli_exit_zero_when_clean(capsys, tmp_path):
    rc = cli_main([
        "--vocab", str(VOCAB_FILE),
        "--md-root", str(FIXTURES / "md_clean"),
    ])
    assert rc == 0
    assert "no open events" in capsys.readouterr().out


def test_cli_exit_two_when_drift(capsys):
    rc = cli_main([
        "--vocab", str(VOCAB_FILE),
        "--md-root", str(FIXTURES / "md_dirty"),
        "--py-root", str(FIXTURES / "py_dirty"),
        "--marketing-root", str(FIXTURES / "marketing_dirty"),
    ])
    assert rc == 2
    out = capsys.readouterr().out
    assert "DRIFT" in out
