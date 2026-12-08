"""Tests for WQ-UNI-3337 public claim linter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.lint_public_claims import (
    RULES,
    Finding,
    format_json,
    format_text,
    has_blocking,
    main,
    run,
    scan_text,
)


CANONICAL_BODY = """# Compliance

**82 enforcement engines across 35 regulatory frameworks — all active.**

8 jurisdictions covered.

| Framework | A | B | C | D |
|---|---|---|---|---|
| **Total** | **35** | **82** | **78** | **4** |
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "obexgate_compliance.md").write_text(
        CANONICAL_BODY, encoding="utf-8"
    )
    (tmp_path / "docs" / "marketing").mkdir()
    return tmp_path


def write(repo: Path, name: str, body: str) -> Path:
    p = repo / "docs" / "marketing" / name
    p.write_text(body, encoding="utf-8")
    return p


def test_rules_cover_required_phrases() -> None:
    """Every phrase listed in the brief must hit at least one rule."""
    must_hit = [
        "no competitor",
        "nobody else",
        "only product",
        "cryptographic proof",
        "mathematically guaranteed",
        "unforgeable",
        "deployed",
        "in production",
        "prevents",
        "blocks",
        "enforces",
        "stops",
    ]
    for phrase in must_hit:
        findings = scan_text(phrase, "x.md")
        assert findings, f"No rule fires for phrase: {phrase!r}"


def test_blocking_no_competitor(repo: Path) -> None:
    write(repo, "post.md", "No competitor ships this.")
    findings, drift = run([repo / "docs" / "marketing"], repo)
    blockers = [f for f in findings if f.severity == "blocking"]
    assert any(f.rule_id == "absolute-no-competitor" for f in blockers)


def test_blocking_cryptographic_proof(repo: Path) -> None:
    write(repo, "post.md", "Cryptographic proof of every action.")
    findings, _ = run([repo / "docs" / "marketing"], repo)
    assert any(
        f.rule_id == "crypto-proof" and f.severity == "blocking" for f in findings
    )


def test_warning_enforce_verb_demoted_with_evidence_tag(repo: Path) -> None:
    write(
        repo,
        "post.md",
        "OBEXGATE enforces controls.\n\nClaims evidence: docs/obexgate_compliance.md\n",
    )
    findings, _ = run([repo / "docs" / "marketing"], repo)
    enforce_findings = [f for f in findings if f.rule_id == "enforce-verb"]
    assert enforce_findings
    assert all(f.severity == "info" for f in enforce_findings)


def test_warning_enforce_verb_blocking_without_evidence_tag(repo: Path) -> None:
    write(repo, "post.md", "OBEXGATE enforces every action.\n")
    findings, _ = run([repo / "docs" / "marketing"], repo)
    enforce_findings = [f for f in findings if f.rule_id == "enforce-verb"]
    assert enforce_findings
    assert any(f.severity == "warning" for f in enforce_findings)


def test_count_drift_87_surfaces(repo: Path) -> None:
    write(repo, "week1.md", "Shipping 87 enforcement engines today.")
    findings, drift = run([repo / "docs" / "marketing"], repo)
    assert any(d.observed == 87 and d.expected == 82 for d in drift)


def test_count_drift_88_surfaces(repo: Path) -> None:
    write(repo, "week2.md", "88 engines across 35 frameworks.")
    _, drift = run([repo / "docs" / "marketing"], repo)
    assert any(d.observed == 88 for d in drift)


def test_allowed_positioning_not_blocking(repo: Path) -> None:
    write(repo, "tagline.md", "'Deployed, not theory.' This is a tagline.\n")
    findings, _ = run([repo / "docs" / "marketing"], repo)
    deployed = [f for f in findings if f.rule_id == "deployed-token"]
    assert deployed
    # Positioning exemption demotes to info.
    assert all(f.severity == "info" for f in deployed)


def test_clean_marketing_no_blocking(repo: Path) -> None:
    write(
        repo,
        "clean.md",
        "Structure for honesty. Industry-agnostic enforcement architecture.\n"
        "Claims evidence: docs/obexgate_compliance.md\n",
    )
    findings, drift = run([repo / "docs" / "marketing"], repo)
    assert not has_blocking(findings, drift)


def test_strict_mode_nonzero_on_blocking(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, "bad.md", "No competitor ships cryptographic proof.")
    rc = main(
        [
            "docs/marketing",
            "--repo-root",
            str(repo),
            "--strict",
        ]
    )
    assert rc == 1


def test_strict_mode_zero_when_clean(repo: Path) -> None:
    write(
        repo,
        "clean.md",
        "Structure for honesty.\nClaims evidence: docs/obexgate_compliance.md\n",
    )
    rc = main(["docs/marketing", "--repo-root", str(repo), "--strict"])
    assert rc == 0


def test_json_output_machine_readable(repo: Path) -> None:
    write(repo, "bad.md", "Nobody else does this. 87 engines.")
    findings, drift = run([repo / "docs" / "marketing"], repo)
    payload = json.loads(format_json(findings, drift))
    assert "linter_findings" in payload
    assert "count_drift" in payload
    assert "rules" in payload
    assert any(
        f["rule_id"] == "absolute-nobody-else" for f in payload["linter_findings"]
    )


def test_text_output_human_readable(repo: Path) -> None:
    write(repo, "x.md", "Mathematically guaranteed.")
    findings, drift = run([repo / "docs" / "marketing"], repo)
    out = format_text(findings, drift)
    assert "math-guaranteed" in out
    assert "blocking" in out


# --- WQ-UNI-3344 annotation check tests ---


def test_missing_annotation_on_blocking_claim(repo: Path) -> None:
    """File with blocking claim but no annotation gets missing-annotation finding."""
    write(repo, "risky.md", "No competitor does this.")
    findings, _ = run([repo / "docs" / "marketing"], repo)
    missing = [f for f in findings if f.rule_id == "missing-annotation"]
    assert missing
    assert all(f.severity == "blocking" for f in missing)


def test_annotation_unsupported_on_unsupported_status(repo: Path) -> None:
    """File with annotation declaring unsupported status gets annotation-unsupported."""
    write(
        repo,
        "unsupported.md",
        "Structure for honesty.\n\n"
        "Claims evidence:\n"
        "  claim_type: positioning\n"
        "  risk_level: low\n"
        "  support_status: unsupported\n"
        "  review_status: draft\n",
    )
    findings, _ = run([repo / "docs" / "marketing"], repo)
    unsup = [f for f in findings if f.rule_id == "annotation-unsupported"]
    assert unsup


def test_annotation_discourse_high_risk_warning(repo: Path) -> None:
    """Discourse-derived annotation gets annotation-discourse-high-risk warning."""
    write(
        repo,
        "discourse.md",
        "Structure for honesty.\n\n"
        "Claims evidence:\n"
        "  claim_type: implementation\n"
        "  risk_level: high\n"
        "  origin: discourse_derived\n"
        "  support_status: unsupported\n"
        "  review_status: draft\n",
    )
    findings, _ = run([repo / "docs" / "marketing"], repo)
    discourse = [f for f in findings if f.rule_id == "annotation-discourse-high-risk"]
    assert discourse


def test_clean_annotation_no_annotation_findings(repo: Path) -> None:
    """Clean file with proper annotation generates no annotation-related findings."""
    write(
        repo,
        "clean_annotated.md",
        "Structure for honesty.\n\n"
        "Claims evidence:\n"
        "  claim_type: positioning\n"
        "  risk_level: low\n"
        "  origin: human_attested\n"
        "  support_status: supported\n"
        "  review_status: publishable\n",
    )
    findings, _ = run([repo / "docs" / "marketing"], repo)
    annotation_rules = {"missing-annotation", "annotation-unsupported", "annotation-discourse-high-risk"}
    annotation_findings = [f for f in findings if f.rule_id in annotation_rules]
    assert not annotation_findings


def test_missing_annotation_does_not_fire_on_clean_file(repo: Path) -> None:
    """Clean file without blocking claims does not get missing-annotation."""
    write(repo, "clean_no_blockers.md", "Everything is fine.\n")
    findings, _ = run([repo / "docs" / "marketing"], repo)
    missing = [f for f in findings if f.rule_id == "missing-annotation"]
    assert not missing


# --- WQ-UNI-3357 evidence pack tests ---


@pytest.fixture
def pack_repo(tmp_path: Path) -> Path:
    repo = tmp_path
    (repo / "docs").mkdir()
    (repo / "docs" / "obexgate_compliance.md").write_text(CANONICAL_BODY, encoding="utf-8")
    (repo / "docs" / "marketing").mkdir()
    (repo / "docs" / "marketing" / "evidence-packs").mkdir(parents=True, exist_ok=True)
    # Write a valid evidence pack
    pack = {
        "schema_version": "1.0",
        "pack_id": "test-pack-2026-05-11",
        "title": "Test Pack",
        "created": "2026-05-11",
        "last_reviewed": "2026-05-11",
        "expires": "2026-08-11",
        "reviewed_by": "Test Reviewer",
        "reviewer_role": "product-steward",
        "claim_scope": {
            "name": "Test scope",
            "description": "Test",
            "applies_to_claim_patterns": ["no competitor has *", "nobody else does *"],
            "applicable_locations": ["docs/marketing/*"],
        },
        "competitors": [{"name": "TestCorp", "website": "https://testcorp.example", "category": "test"}],
        "sources": [{"title": "Test Source", "url": "https://example.com", "type": "primary", "accessed": "2026-05-10", "supports_claims": ["test"], "verifier": "Tester"}],
        "supported_claims": [
            {
                "claim_text": "No competitor documented in this pack implements runtime enforcement as a non-bypassable structural gate",
                "risk_level": "high",
                "sources_refs": ["Test Source"],
                "limitation": "Based on public docs",
                "expires": "2026-08-11",
            }
        ],
        "excluded_claims": [
            {
                "claim_text": "OBEXGATE is the only product with any kind of AI governance",
                "reason": "Obviously false",
            }
        ],
    }
    import yaml
    (repo / "docs" / "marketing" / "evidence-packs" / "test-pack-2026-05-11.yaml").write_text(
        yaml.dump(pack, default_flow_style=False), encoding="utf-8"
    )
    return repo


def write_with_pack_ref(repo: Path, name: str, body: str, pack_name: str = "test-pack-2026-05-11.yaml") -> Path:
    full = body + "\n\nClaims evidence:\n  claim_type: competitive\n  risk_level: high\n  evidence_refs:\n    - docs/marketing/evidence-packs/" + pack_name + "\n"
    return write(repo, name, full)


def test_absolute_claim_without_pack_ref(repo: Path) -> None:
    """Absolute competitive claim without evidence pack ref gets missing-evidence-pack."""
    write(repo, "bad.md", "No competitor has this feature.")
    findings, _ = run([repo / "docs" / "marketing"], repo)
    assert any(f.rule_id == "missing-evidence-pack" for f in findings)


def test_absolute_claim_with_valid_pack(pack_repo: Path) -> None:
    """Absolute competitive claim with valid evidence pack does not get pack violations."""
    write_with_pack_ref(
        pack_repo,
        "good.md",
        "No competitor documented in this pack implements runtime enforcement as a non-bypassable structural gate.",
    )
    findings, _ = run([pack_repo / "docs" / "marketing"], pack_repo)
    pack_violations = {f.rule_id for f in findings} & {
        "missing-evidence-pack", "invalid-evidence-pack", "excluded-by-evidence-pack", "unsupported-competitive-claim",
    }
    assert not pack_violations, f"Unexpected pack violations: {pack_violations}"


def test_expired_pack_is_invalid(pack_repo: Path) -> None:
    """Expired evidence pack triggers invalid-evidence-pack."""
    # Overwrite pack with expired date
    import yaml
    pack_path = pack_repo / "docs" / "marketing" / "evidence-packs" / "test-pack-2026-05-11.yaml"
    pack = yaml.safe_load(pack_path.read_text(encoding="utf-8"))
    pack["expires"] = "2020-01-01"  # expired
    pack_path.write_text(yaml.dump(pack, default_flow_style=False), encoding="utf-8")
    write_with_pack_ref(
        pack_repo,
        "stale.md",
        "No competitor documented in this pack implements runtime enforcement as a non-bypassable structural gate.",
    )
    findings, _ = run([pack_repo / "docs" / "marketing"], pack_repo)
    assert any(f.rule_id == "invalid-evidence-pack" for f in findings)


def test_excluded_claim_blocked_by_pack(pack_repo: Path) -> None:
    """Claim matching evidence pack excluded_claims triggers excluded-by-evidence-pack."""
    write_with_pack_ref(
        pack_repo,
        "excluded.md",
        "OBEXGATE is the only product with any kind of AI governance.",
    )
    findings, _ = run([pack_repo / "docs" / "marketing"], pack_repo)
    assert any(f.rule_id == "excluded-by-evidence-pack" for f in findings)


def test_missing_pack_file_triggers_invalid(pack_repo: Path) -> None:
    """Referencing a non-existent pack file triggers invalid-evidence-pack."""
    write_with_pack_ref(
        pack_repo,
        "missing.md",
        "No competitor documented in this pack implements runtime enforcement.",
        pack_name="nonexistent.yaml",
    )
    findings, _ = run([pack_repo / "docs" / "marketing"], pack_repo)
    assert any(f.rule_id == "invalid-evidence-pack" for f in findings)
