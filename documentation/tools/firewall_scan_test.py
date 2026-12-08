"""
Tests for Vocabulary Firewall Scanner — WQ-UNI-350.

Run with: pytest tools/firewall_scan_test.py -v
Coverage: pytest tools/firewall_scan_test.py --cov=tools.firewall_scan --cov-report=term-missing
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tools.firewall_scan import (
    DEFAULT_BANNED_TERMS,
    build_patterns,
    iter_files,
    load_terms_from_file,
    main,
    scan,
    scan_file,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def write_file(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# build_patterns
# ---------------------------------------------------------------------------


class TestBuildPatterns:
    def test_returns_list_of_tuples(self):
        result = build_patterns(["foo", "bar"])
        assert len(result) == 2
        assert result[0][0] == "foo"
        assert isinstance(result[0][1], re.Pattern)

    def test_case_insensitive(self):
        _, pattern = build_patterns(["Admission Gate"])[0]
        assert pattern.search("ADMISSION GATE found here")

    def test_empty_terms(self):
        assert build_patterns([]) == []


# ---------------------------------------------------------------------------
# scan_file
# ---------------------------------------------------------------------------


class TestScanFile:
    def test_no_violations(self, tmp_path):
        f = write_file(tmp_path, "clean.txt", "nothing banned here\n")
        patterns = build_patterns(DEFAULT_BANNED_TERMS)
        assert scan_file(f, patterns) == []

    def test_single_violation(self, tmp_path):
        f = write_file(tmp_path, "dirty.txt", "we use an admission gate here\n")
        patterns = build_patterns(["admission gate"])
        result = scan_file(f, patterns)
        assert len(result) == 1
        lineno, term = result[0]
        assert lineno == 1
        assert term == "admission gate"

    def test_multiple_violations_same_line(self, tmp_path):
        f = write_file(tmp_path, "multi.txt", "admission gate and admission layer\n")
        patterns = build_patterns(["admission gate", "admission layer"])
        result = scan_file(f, patterns)
        assert len(result) == 2

    def test_multiline_file(self, tmp_path):
        content = "line one\nadmission layer\nline three\n"
        f = write_file(tmp_path, "lines.txt", content)
        patterns = build_patterns(["admission layer"])
        result = scan_file(f, patterns)
        assert result == [(2, "admission layer")]

    def test_unreadable_file_returns_empty(self, tmp_path):
        # Pass a non-existent path — OSError branch
        f = tmp_path / "ghost.txt"
        patterns = build_patterns(["something"])
        assert scan_file(f, patterns) == []


# ---------------------------------------------------------------------------
# iter_files — scope filtering
# ---------------------------------------------------------------------------


class TestIterFiles:
    def test_excludes_git_dir(self, tmp_path):
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        (git_dir / "config").write_text("x", encoding="utf-8")
        write_file(tmp_path, "real.txt", "content")
        files = list(iter_files(tmp_path))
        paths = [f.name for f in files]
        assert "real.txt" in paths
        assert "config" not in paths

    def test_excludes_pycache(self, tmp_path):
        cache = tmp_path / "__pycache__"
        cache.mkdir()
        (cache / "mod.cpython-311.pyc").write_bytes(b"\x00\x01")
        write_file(tmp_path, "source.py", "pass")
        files = list(iter_files(tmp_path))
        names = [f.name for f in files]
        assert "source.py" in names
        assert "mod.cpython-311.pyc" not in names

    def test_excludes_pyc_suffix(self, tmp_path):
        write_file(tmp_path, "mod.pyc", "bytecode")
        write_file(tmp_path, "mod.py", "source")
        files = list(iter_files(tmp_path))
        names = [f.name for f in files]
        assert "mod.py" in names
        assert "mod.pyc" not in names

    def test_excludes_binary_suffixes(self, tmp_path):
        write_file(tmp_path, "image.png", "fake")
        write_file(tmp_path, "doc.txt", "text")
        files = list(iter_files(tmp_path))
        names = [f.name for f in files]
        assert "doc.txt" in names
        assert "image.png" not in names


# ---------------------------------------------------------------------------
# scan — clean PASS
# ---------------------------------------------------------------------------


class TestScanClean:
    def test_clean_directory_returns_empty(self, tmp_path):
        write_file(tmp_path, "readme.txt", "This file has no banned vocabulary.\n")
        write_file(tmp_path, "notes.md", "All clear here too.\n")
        result = scan(tmp_path, DEFAULT_BANNED_TERMS)
        assert result == []


# ---------------------------------------------------------------------------
# scan — single violation detection
# ---------------------------------------------------------------------------


class TestScanSingleViolation:
    def test_detects_one_violation(self, tmp_path):
        write_file(tmp_path, "ticket.md", "We should use an admission gate here.\n")
        result = scan(tmp_path, ["admission gate"])
        assert len(result) == 1
        assert "ticket.md" in result[0]
        assert ":1:" in result[0]
        assert "admission gate" in result[0]


# ---------------------------------------------------------------------------
# scan — multi-violation output
# ---------------------------------------------------------------------------


class TestScanMultiViolation:
    def test_multiple_files_multiple_violations(self, tmp_path):
        write_file(tmp_path, "a.md", "admission gate here\n")
        write_file(tmp_path, "b.py", "# Persistent Constraint Store\n")
        result = scan(tmp_path, ["admission gate", "Persistent Constraint Store"])
        assert len(result) == 2
        terms_found = [v.split(":")[-1] for v in result]
        assert "admission gate" in terms_found
        assert "Persistent Constraint Store" in terms_found

    def test_output_format_path_line_term(self, tmp_path):
        write_file(tmp_path, "src/code.py", "pass\nadmission layer is here\npass\n")
        result = scan(tmp_path, ["admission layer"])
        assert len(result) == 1
        parts = result[0].split(":")
        # At minimum 3 parts: relative_path : line_number : term
        assert len(parts) >= 3
        assert parts[-1] == "admission layer"
        assert parts[-2] == "2"


# ---------------------------------------------------------------------------
# load_terms_from_file
# ---------------------------------------------------------------------------


class TestLoadTermsFromFile:
    def test_json_list(self, tmp_path):
        f = tmp_path / "terms.json"
        f.write_text(json.dumps(["foo", "bar"]), encoding="utf-8")
        assert load_terms_from_file(f) == ["foo", "bar"]

    def test_plain_text(self, tmp_path):
        f = tmp_path / "terms.txt"
        f.write_text("foo\nbar\n\nbaz\n", encoding="utf-8")
        assert load_terms_from_file(f) == ["foo", "bar", "baz"]

    def test_json_non_list_raises(self, tmp_path):
        f = tmp_path / "bad.json"
        f.write_text(json.dumps({"key": "value"}), encoding="utf-8")
        with pytest.raises(ValueError, match="must be a list"):
            load_terms_from_file(f)


# ---------------------------------------------------------------------------
# main — CLI integration
# ---------------------------------------------------------------------------


class TestMain:
    def test_pass_exit_0(self, tmp_path, capsys):
        write_file(tmp_path, "clean.txt", "nothing here")
        rc = main(["--path", str(tmp_path)])
        assert rc == 0
        captured = capsys.readouterr()
        assert "PASS" in captured.out

    def test_violation_exit_1(self, tmp_path, capsys):
        write_file(tmp_path, "bad.md", "admission gate used here")
        rc = main(["--path", str(tmp_path)])
        assert rc == 1
        captured = capsys.readouterr()
        assert "admission gate" in captured.out

    def test_invalid_path_exit_2(self, tmp_path, capsys):
        rc = main(["--path", str(tmp_path / "nonexistent")])
        assert rc == 2

    def test_terms_override_json(self, tmp_path, capsys):
        terms_file = tmp_path / "terms.json"
        terms_file.write_text(json.dumps(["custom_banned"]), encoding="utf-8")
        write_file(tmp_path, "code.py", "# custom_banned term\n")
        rc = main(["--path", str(tmp_path), "--terms", str(terms_file)])
        assert rc == 1
        captured = capsys.readouterr()
        assert "custom_banned" in captured.out

    def test_terms_override_txt(self, tmp_path, capsys):
        terms_file = tmp_path / "terms.txt"
        terms_file.write_text("override_term\n", encoding="utf-8")
        write_file(tmp_path, "notes.md", "override_term appears here")
        rc = main(["--path", str(tmp_path), "--terms", str(terms_file)])
        assert rc == 1

    def test_default_terms_used_when_no_override(self, tmp_path, capsys):
        write_file(tmp_path, "f.md", "Persistent Constraint Store\n")
        rc = main(["--path", str(tmp_path)])
        assert rc == 1
        captured = capsys.readouterr()
        assert "Persistent Constraint Store" in captured.out
