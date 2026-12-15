"""
WQ-153 — Tests for context hygiene module.

Validates:
  - Content-hash deduplication detection
  - Supersession chain validation
  - Tombstone detection and integrity checks
  - Ambiguous authority detection
  - Retention policy constraints
  - Full scan integration
"""

from __future__ import annotations

import os
import tempfile
import textwrap

import pytest

from .hygiene import (
    ArtifactStatus,
    contextArtifact,
    HygieneViolation,
    RetentionPolicy,
    ViolationKind,
    content_hash,
    detect_ambiguous_authority,
    detect_tombstone,
    extract_supersedes,
    extract_wq_number,
    find_duplicates,
    generate_tombstone_marker,
    run_hygiene_scan,
    scan_artifact,
    scan_context_directory,
    validate_supersession_chains,
    validate_tombstone_integrity,
)


# ---------------------------------------------------------------------------
# content_hash
# ---------------------------------------------------------------------------


class TestContentHash:
    def test_deterministic(self):
        assert content_hash("hello") == content_hash("hello")

    def test_different_content(self):
        assert content_hash("a") != content_hash("b")

    def test_empty(self):
        h = content_hash("")
        assert len(h) == 64  # SHA-256 hex


# ---------------------------------------------------------------------------
# detect_tombstone
# ---------------------------------------------------------------------------


class TestDetectTombstone:
    def test_not_tombstoned(self):
        is_t, reason, ts = detect_tombstone("# Normal heading\nSome content.")
        assert is_t is False
        assert reason is None

    def test_tombstoned_with_reason(self):
        content = textwrap.dedent(
            """\
            # TOMBSTONED
            # tombstoned_at: 2026-01-01T00:00:00Z
            # tombstoned_by: engineering
            # reason: superseded
            # superseded_by: some/other/file.md
            #
            # This file is retained for provenance.
        """
        )
        is_t, reason, ts = detect_tombstone(content)
        assert is_t is True
        assert reason == "superseded"
        assert ts == "2026-01-01T00:00:00Z"

    def test_tombstoned_no_reason(self):
        content = "# TOMBSTONED\n# tombstoned_at: 2026-03-01T12:00:00Z\n"
        is_t, reason, ts = detect_tombstone(content)
        assert is_t is True
        assert reason is None
        assert ts == "2026-03-01T12:00:00Z"


# ---------------------------------------------------------------------------
# extract_supersedes
# ---------------------------------------------------------------------------


class TestExtractSupersedes:
    def test_no_supersedes(self):
        assert extract_supersedes("# Normal doc\nContent.") is None

    def test_supersedes_field(self):
        content = "supersedes: context/governance/old_file.md\n"
        assert extract_supersedes(content) == "context/governance/old_file.md"

    def test_commented_supersedes(self):
        content = "# superseded_by: context/governance/new_file.md\n"
        result = extract_supersedes(content)
        assert result == "context/governance/new_file.md"


# ---------------------------------------------------------------------------
# extract_wq_number
# ---------------------------------------------------------------------------


class TestExtractWqNumber:
    def test_found(self):
        assert extract_wq_number("# WQ-152 — Some title") == 152

    def test_not_found(self):
        assert extract_wq_number("# No WQ reference here") is None


# ---------------------------------------------------------------------------
# find_duplicates
# ---------------------------------------------------------------------------


class TestFindDuplicates:
    def _art(self, path: str, h: str, status=ArtifactStatus.ACTIVE):
        return contextArtifact(path=path, content_hash=h, status=status)

    def test_no_duplicates(self):
        arts = [self._art("a.md", "aaa"), self._art("b.md", "bbb")]
        assert find_duplicates(arts) == []

    def test_duplicate_active(self):
        arts = [self._art("a.md", "same"), self._art("b.md", "same")]
        violations = find_duplicates(arts)
        assert len(violations) == 1
        assert violations[0].kind == ViolationKind.DUPLICATE_CONTENT

    def test_duplicate_tombstoned_ignored(self):
        arts = [
            self._art("a.md", "same"),
            self._art("b.md", "same", status=ArtifactStatus.TOMBSTONED),
        ]
        assert find_duplicates(arts) == []


# ---------------------------------------------------------------------------
# validate_supersession_chains
# ---------------------------------------------------------------------------


class TestSupersessionChains:
    def test_valid_chain(self):
        old = contextArtifact(
            path="old.md",
            content_hash="o",
            status=ArtifactStatus.TOMBSTONED,
        )
        new = contextArtifact(
            path="new.md",
            content_hash="n",
            status=ArtifactStatus.ACTIVE,
            supersedes="old.md",
        )
        assert validate_supersession_chains([old, new]) == []

    def test_untombstoned_target(self):
        old = contextArtifact(
            path="old.md",
            content_hash="o",
            status=ArtifactStatus.ACTIVE,
        )
        new = contextArtifact(
            path="new.md",
            content_hash="n",
            status=ArtifactStatus.ACTIVE,
            supersedes="old.md",
        )
        violations = validate_supersession_chains([old, new])
        assert len(violations) == 1
        assert violations[0].kind == ViolationKind.UNTOMBSTONED_SUPERSEDED

    def test_missing_target(self):
        new = contextArtifact(
            path="new.md",
            content_hash="n",
            status=ArtifactStatus.ACTIVE,
            supersedes="nonexistent.md",
        )
        violations = validate_supersession_chains([new])
        assert len(violations) == 1
        assert violations[0].kind == ViolationKind.BROKEN_SUPERSESSION_CHAIN


# ---------------------------------------------------------------------------
# detect_ambiguous_authority
# ---------------------------------------------------------------------------


class TestAmbiguousAuthority:
    def test_no_ambiguity(self):
        arts = [
            contextArtifact(
                path="a.md",
                content_hash="a",
                status=ArtifactStatus.ACTIVE,
                wq_number=100,
            ),
            contextArtifact(
                path="b.md",
                content_hash="b",
                status=ArtifactStatus.ACTIVE,
                wq_number=101,
            ),
        ]
        assert detect_ambiguous_authority(arts) == []

    def test_ambiguous(self):
        arts = [
            contextArtifact(
                path="a.md",
                content_hash="a",
                status=ArtifactStatus.ACTIVE,
                wq_number=100,
            ),
            contextArtifact(
                path="b.md",
                content_hash="b",
                status=ArtifactStatus.ACTIVE,
                wq_number=100,
            ),
        ]
        violations = detect_ambiguous_authority(arts)
        assert len(violations) == 1
        assert violations[0].kind == ViolationKind.AMBIGUOUS_AUTHORITY

    def test_tombstoned_not_ambiguous(self):
        arts = [
            contextArtifact(
                path="a.md",
                content_hash="a",
                status=ArtifactStatus.ACTIVE,
                wq_number=100,
            ),
            contextArtifact(
                path="b.md",
                content_hash="b",
                status=ArtifactStatus.TOMBSTONED,
                wq_number=100,
            ),
        ]
        assert detect_ambiguous_authority(arts) == []


# ---------------------------------------------------------------------------
# RetentionPolicy
# ---------------------------------------------------------------------------


class TestRetentionPolicy:
    def test_default_valid(self):
        p = RetentionPolicy()
        assert p.validate() == []

    def test_delete_violation(self):
        p = RetentionPolicy(allow_delete=True)
        errors = p.validate()
        assert len(errors) == 1
        assert "allow_delete" in errors[0]

    def test_all_violations(self):
        p = RetentionPolicy(
            retain_tombstoned=False,
            retain_snapshots=False,
            allow_delete=True,
            compaction_strategy="delete",
        )
        assert len(p.validate()) == 4

    def test_may_compact_active(self):
        p = RetentionPolicy()
        art = contextArtifact(
            path="x.md", content_hash="x", status=ArtifactStatus.ACTIVE
        )
        assert p.may_compact(art) is True

    def test_may_not_compact_tombstoned(self):
        p = RetentionPolicy()
        art = contextArtifact(
            path="x.md", content_hash="x", status=ArtifactStatus.TOMBSTONED
        )
        assert p.may_compact(art) is False


# ---------------------------------------------------------------------------
# generate_tombstone_marker
# ---------------------------------------------------------------------------


class TestGenerateTombstoneMarker:
    def test_basic_marker(self):
        marker = generate_tombstone_marker(reason="duplicate", actor_role="engineering")
        assert "# TOMBSTONED" in marker
        assert "# reason: duplicate" in marker
        assert "# tombstoned_by: engineering" in marker
        assert "provenance" in marker

    def test_with_superseded_by(self):
        marker = generate_tombstone_marker(
            reason="superseded",
            actor_role="architect",
            superseded_by="context/governance/new.md",
        )
        assert "# superseded_by: context/governance/new.md" in marker


# ---------------------------------------------------------------------------
# Integration: scan_artifact + scan_context_directory + run_hygiene_scan
# ---------------------------------------------------------------------------


class TestIntegration:
    def _make_tree(self, tmp: str, files: dict):
        for name, content in files.items():
            path = os.path.join(tmp, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)

    def test_scan_clean_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._make_tree(
                tmp,
                {
                    "governance/a.md": "# WQ-100 — File A\nContent A.",
                    "governance/b.md": "# WQ-101 — File B\nContent B.",
                },
            )
            report = run_hygiene_scan(tmp)
            assert report.total_files == 2
            assert report.active_files == 2
            assert report.clean is True

    def test_scan_detects_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._make_tree(
                tmp,
                {
                    "governance/a.md": "identical content",
                    "governance/b.md": "identical content",
                },
            )
            report = run_hygiene_scan(tmp)
            assert not report.clean
            dup_violations = [
                v
                for v in report.violations
                if v.kind == ViolationKind.DUPLICATE_CONTENT
            ]
            assert len(dup_violations) == 1

    def test_scan_tombstoned_file(self):
        tombstoned = textwrap.dedent(
            """\
            # TOMBSTONED
            # tombstoned_at: 2026-01-01T00:00:00Z
            # tombstoned_by: engineering
            # reason: duplicate
            #
            # This file is retained for provenance.
            # Original content below.
            # WQ-050 — Old doc
        """
        )
        with tempfile.TemporaryDirectory() as tmp:
            self._make_tree(tmp, {"old.md": tombstoned})
            report = run_hygiene_scan(tmp)
            assert report.tombstoned_files == 1
            assert report.active_files == 0

    def test_scan_artifact_reads_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "doc.md")
            with open(path, "w") as f:
                f.write("# WQ-200 -- Test\nBody.")
            art = scan_artifact(path)
            assert art.status == ArtifactStatus.ACTIVE
            assert art.wq_number == 200
            assert len(art.content_hash) == 64
