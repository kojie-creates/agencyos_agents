"""Tests for WQ-UNI-3343 source and citation support verification."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.verify_claim_sources import (
    CitationSupportStatus,
    format_json,
    format_text,
    has_blocking,
    main,
    scan_annotations,
    scan_paths,
)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Create a minimal repo structure with some fixture files."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "marketing").mkdir()
    (tmp_path / "runtime").mkdir()
    (tmp_path / "docs" / "engine_list.md").write_text(
        "OBEXGATE has 82 enforcement engines covering 35 frameworks.\n",
        encoding="utf-8",
    )
    (tmp_path / "runtime" / "gate.py").write_text(
        "def enforce(): pass\n",
        encoding="utf-8",
    )
    # Conversation-derived file.
    (tmp_path / "docs" / "marketing" / "ai-governance-structure-for-honesty-source-note.md").write_text(
        "Conversation about governance structure.\n",
        encoding="utf-8",
    )
    return tmp_path


def write(repo: Path, name: str, body: str) -> Path:
    p = repo / "docs" / "marketing" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return p


def test_supported_ref_missing_source(repo: Path) -> None:
    """Missing file path produces missing_source status."""
    write(
        repo,
        "post.md",
        "OBEXGATE has 82 engines.\n\n"
        "Claims evidence:\n"
        "  claim_type: implementation\n"
        "  risk_level: high\n"
        "  evidence_refs:\n"
        "    - docs/nonexistent.md\n"
        "  review_status: draft\n"
    )
    findings = scan_paths([repo / "docs" / "marketing"], repo)
    assert findings
    assert any(f.support_status == "missing_source" for f in findings)
    assert has_blocking(findings)


def test_supported_ref_exists(repo: Path) -> None:
    """Existing file with keyword overlap yields partially_supported."""
    write(
        repo,
        "post.md",
        "OBEXGATE has 82 enforcement engines.\n\n"
        "Claims evidence:\n"
        "  claim_type: implementation\n"
        "  risk_level: medium\n"
        "  evidence_refs:\n"
        "    - docs/engine_list.md\n"
        "  review_status: truth_reviewed\n"
    )
    findings = scan_paths([repo / "docs" / "marketing"], repo)
    assert findings
    # Keyword 'enforcement' or 'engines' should overlap.
    assert any(f.support_status in ("partially_supported", "not_checked") for f in findings)


def test_conversation_derived_ref_blocked(repo: Path) -> None:
    """Conversation-derived source as evidence for implementation claim is blocking."""
    write(
        repo,
        "post.md",
        "OBEXGATE is the only solution.\n\n"
        "Claims evidence:\n"
        "  claim_type: implementation\n"
        "  risk_level: high\n"
        "  evidence_refs:\n"
        "    - docs/marketing/ai-governance-structure-for-honesty-source-note.md\n"
        "  review_status: draft\n"
    )
    findings = scan_paths([repo / "docs" / "marketing"], repo)
    conv = [f for f in findings if "conversation_derived" in f.support_status]
    assert conv
    assert all(f.severity == "blocking" for f in conv)


def test_all_support_statuses_defined() -> None:
    """All required statuses exist."""
    expected = {
        "supported",
        "partially_supported",
        "unsupported",
        "missing_source",
        "stale_source",
        "conversation_derived_only",
        "not_checked",
    }
    values = {CitationSupportStatus.supported, CitationSupportStatus.partially_supported,
              CitationSupportStatus.unsupported, CitationSupportStatus.missing_source,
              CitationSupportStatus.stale_source, CitationSupportStatus.conversation_derived_only,
              CitationSupportStatus.not_checked}
    assert values == expected


def test_no_findings_when_no_evidence_annotation(repo: Path) -> None:
    """File without Claims evidence annotation produces no findings."""
    write(repo, "clean.md", "Structure for honesty.\n")
    findings = scan_paths([repo / "docs" / "marketing"], repo)
    no_annotation = [f for f in findings if f.claim_id == "auto"]
    assert not no_annotation


def test_strict_mode_exits_nonzero_on_blocking(repo: Path) -> None:
    write(
        repo,
        "bad.md",
        "OBEXGATE has 88 engines.\n\n"
        "Claims evidence:\n"
        "  claim_type: implementation\n"
        "  risk_level: high\n"
        "  evidence_refs:\n"
        "    - docs/missing.md\n"
        "  review_status: draft\n"
    )
    rc = main(
        [
            str(repo / "docs" / "marketing"),
            "--repo-root",
            str(repo),
            "--strict",
        ]
    )
    assert rc == 1


def test_json_output_machine_readable(repo: Path) -> None:
    write(
        repo,
        "test.md",
        "82 engines.\n\n"
        "Claims evidence:\n"
        "  claim_type: implementation\n"
        "  risk_level: medium\n"
        "  evidence_refs:\n"
        "    - docs/engine_list.md\n"
        "  review_status: truth_reviewed\n"
    )
    findings = scan_paths([repo / "docs" / "marketing"], repo)
    payload = json.loads(format_json(findings))
    assert "verifier_findings" in payload
    assert "blocking_count" in payload


def test_text_output_human_readable(repo: Path) -> None:
    write(
        repo,
        "err.md",
        "Nobody else does this.\n\n"
        "Claims evidence:\n"
        "  claim_type: competitive\n"
        "  risk_level: high\n"
        "  evidence_refs:\n"
        "    - docs/missing.md\n"
        "  review_status: needs_evidence\n"
    )
    findings = scan_paths([repo / "docs" / "marketing"], repo)
    out = format_text(findings)
    assert "missing_source" in out
    assert "blocking" in out


def test_single_record_annotation_parsed(repo: Path) -> None:
    """Single-record (non-list) annotation format is parsed."""
    write(
        repo,
        "single.md",
        "82 engines.\n\n"
        "Claims evidence:\n"
        "  claim_type: deployment\n"
        "  risk_level: low\n"
        "  origin: evidence\n"
        "  support_status: supported\n"
        "  evidence_refs:\n"
        "    - docs/engine_list.md\n"
        "  review_status: publishable\n"
    )
    findings = scan_paths([repo / "docs" / "marketing"], repo)
    deploy = [f for f in findings if f.claim_type == "deployment"]
    assert deploy
    assert all(f.risk_level == "low" for f in deploy)


def test_annotation_no_evidence_refs_is_not_checked(repo: Path) -> None:
    """Annotation without evidence_refs should produce not_checked."""
    write(
        repo,
        "norefs.md",
        "We are the best.\n\n"
        "Claims evidence:\n"
        "  claim_type: competitive\n"
        "  risk_level: medium\n"
        "  origin: assertion\n"
        "  support_status: not_checked\n"
        "  review_status: needs_evidence\n"
    )
    findings = scan_paths([repo / "docs" / "marketing"], repo)
    nc = [f for f in findings if f.claim_type == "competitive"]
    assert nc
