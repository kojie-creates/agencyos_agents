"""Tests for structural_sanity UTF-8 read fix (WQ-TOOL-002).

The gate used to open handoff docs with the platform default encoding (cp1252 on
Windows) and crash with UnicodeDecodeError on any non-cp1252 byte. These tests prove the
repro is real and that the fixed gate survives it, with no behavior change for ASCII.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "validate" / "structural_sanity.py"


def _run(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path)],
        capture_output=True, text=True, timeout=20,
    )


def test_gate_survives_non_cp1252_doc(tmp_path):
    doc = tmp_path / "WQ-TOOL-002_architect_design.md"
    # U+2010 HYPHEN -> UTF-8 bytes E2 80 90; 0x90 is undefined in cp1252.
    # Include all 4 required markers so a healthy gate returns exit 0.
    doc.write_text(
        "WQ-TOOL-002 ‐ design\n## Task\nexcluded_scope: none\ninputs: x\n",
        encoding="utf-8",
    )
    # The repro is real: reading this as cp1252 raises.
    with pytest.raises(UnicodeDecodeError):
        doc.read_text(encoding="cp1252")
    # The fixed gate must not crash and should evaluate to PASS.
    r = _run(doc)
    assert "UnicodeDecodeError" not in r.stderr, r.stderr
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)


def test_ascii_behavior_unchanged(tmp_path):
    doc = tmp_path / "plain.md"
    doc.write_text("nothing useful here\n", encoding="utf-8")  # missing all markers
    r = _run(doc)
    assert "UnicodeDecodeError" not in r.stderr
    assert r.returncode == 2  # gate still FAILs on an empty doc — behavior unchanged
