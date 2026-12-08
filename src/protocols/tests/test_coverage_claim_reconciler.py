"""Tests for WQ-UNI-3338 coverage claim reconciler."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.reconcile_coverage_claims import (
    CANONICAL_DOC,
    CANONICAL_FALLBACK,
    CanonicalCounts,
    format_json,
    format_text,
    load_canonical,
    main,
    reconcile,
    scan_text,
)


CANONICAL_BODY = """# OBEXGATE Compliance

**82 enforcement engines across 35 regulatory frameworks — all active and enforcing.**

8 jurisdictions covered.

| Framework | A | B | C | D |
|---|---|---|---|---|
| **Total** | **35** | **82** | **78** | **4** |
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir(parents=True)
    (tmp_path / "docs" / "obexgate_compliance.md").write_text(
        CANONICAL_BODY, encoding="utf-8"
    )
    return tmp_path


def test_load_canonical_parses_total_row(repo: Path) -> None:
    canon = load_canonical(repo)
    assert canon.engines == 82
    assert canon.frameworks == 35
    assert canon.enforce == 78
    assert canon.observer == 4
    assert canon.jurisdictions == 8
    assert not canon.derived_from_fallback
    assert canon.source_lines  # at least total row line


def test_load_canonical_fallback_when_missing(tmp_path: Path) -> None:
    canon = load_canonical(tmp_path)
    assert canon.engines == CANONICAL_FALLBACK["engines"]
    assert canon.derived_from_fallback is True


def test_scan_text_matching_count_passes(repo: Path) -> None:
    canon = load_canonical(repo)
    findings = scan_text(
        "OBEXGATE provides 82 engines across 35 frameworks.",
        "docs/marketing/post.md",
        canon,
    )
    assert findings == []


def test_scan_text_flags_87_drift(repo: Path) -> None:
    canon = load_canonical(repo)
    findings = scan_text(
        "We now ship 87 enforcement engines across 35 frameworks.",
        "docs/marketing/week1.md",
        canon,
    )
    assert len(findings) == 1
    f = findings[0]
    assert f.observed == 87
    assert f.expected == 82
    assert f.claim_type == "engines"
    assert f.severity == "blocking"


def test_scan_text_flags_88_drift(repo: Path) -> None:
    canon = load_canonical(repo)
    findings = scan_text(
        "88 enforcement engines deployed today.",
        "docs/marketing/week2.md",
        canon,
    )
    assert len(findings) == 1
    assert findings[0].observed == 88
    assert findings[0].expected == 82


def test_scan_text_flags_jurisdiction_drift(repo: Path) -> None:
    canon = load_canonical(repo)
    findings = scan_text(
        "Active in 12 jurisdictions worldwide.",
        "docs/marketing/post.md",
        canon,
    )
    assert len(findings) == 1
    assert findings[0].claim_type == "jurisdictions"
    assert findings[0].observed == 12
    assert findings[0].expected == 8


def test_reconcile_skips_canonical_doc(repo: Path) -> None:
    canon, findings = reconcile([repo / "docs"], repo)
    # Canonical doc itself must not produce drift findings against itself.
    canonical_files = [
        f for f in findings if f.file.endswith("obexgate_compliance.md")
    ]
    assert canonical_files == []


def test_reconcile_finds_drift_in_marketing(repo: Path) -> None:
    marketing = repo / "docs" / "marketing"
    marketing.mkdir()
    (marketing / "post.md").write_text(
        "Our 87 engines lead the market.\n", encoding="utf-8"
    )
    canon, findings = reconcile([repo / "docs"], repo)
    assert canon.engines == 82
    assert any(f.observed == 87 for f in findings)


def test_format_text_no_drift(repo: Path) -> None:
    canon = load_canonical(repo)
    out = format_text(canon, [])
    assert "No count drift" in out
    assert "engines:       82" in out


def test_format_json_serializable(repo: Path) -> None:
    canon = load_canonical(repo)
    _, findings = reconcile([repo / "docs"], repo)
    payload = json.loads(format_json(canon, findings))
    assert payload["canonical"]["engines"] == 82
    assert payload["drift_count"] == len(findings)


def test_main_strict_returns_nonzero_on_drift(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    marketing = repo / "docs" / "marketing"
    marketing.mkdir()
    (marketing / "drift.md").write_text("87 engines.\n", encoding="utf-8")
    rc = main(
        [
            str(marketing),
            "--repo-root",
            str(repo),
            "--strict",
            "--format",
            "text",
        ]
    )
    assert rc == 1
    out = capsys.readouterr().out
    assert "observed=87" in out


def test_main_non_strict_clean_returns_zero(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    marketing = repo / "docs" / "marketing"
    marketing.mkdir()
    (marketing / "clean.md").write_text("82 engines across 35 frameworks.\n", encoding="utf-8")
    rc = main([str(marketing), "--repo-root", str(repo), "--strict"])
    assert rc == 0
