"""
tests/test_wq226_soc2_scope.py — WQ-226: SOC 2 Type II Scope Declaration.

Tests:
  - Document exists at the canonical path
  - Document has all required top-level sections (§1–§8)
  - Section 3: Both applicable TSC table (§3.1) and non-applicable TSC table (§3.2) present
  - Section 4: All five control-mapping subsections present (CC6.1, CC7.2, CC8.1,
    CC9.3/PI1.1/PI1.2, C1.1/C1.2)
  - Section 5: Evidence inventory present with all nine evidence types
  - Section 6: All three gaps enumerated (GAP-001, GAP-002, GAP-003) with owner and timeline
  - GAP-001 maps to CC7.2 (escalation contract / WQ-UNI-186)
  - GAP-002 maps to C1.2 (retention enforcement / WQ-UNI-316)
  - GAP-003 maps to CC9.3/PI1.1 (evidence export automation)
  - Section 7: Audit period language present (first commercial deployment)
  - Section 8: System invariants and related WQ items cross-referenced
  - No placeholder "TODO" or "TBD" text in any required section
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
DOC_PATH = REPO_ROOT / "docs" / "soc2" / "WQ-UNI-226_soc2_type2_scope.md"


def _read_doc() -> str:
    if not DOC_PATH.exists():
        pytest.fail(f"Document not found at canonical path: {DOC_PATH}")
    return DOC_PATH.read_text(encoding="utf-8")


def _section(doc: str, heading: str) -> str | None:
    """Return the text under a heading in the document, or None if not found.

    Handles both ## and ### heading levels. The heading text must appear at
    the start of a line followed by whitespace.
    """
    # Match ## or ### heading lines (any number of leading # symbols followed by space)
    pattern = re.compile(
        rf"^#+\s+{re.escape(heading)}(?:\s|$)", re.MULTILINE)
    m = pattern.search(doc)
    if not m:
        return None
    start = m.end()
    # Find next heading (## or ### at start of line)
    next_heading = re.compile(r"^#+\s+\S", re.MULTILINE).search(doc, start)
    end = next_heading.start() if next_heading else len(doc)
    return doc[start:end].strip()


# ---------------------------------------------------------------------------
# Document existence
# ---------------------------------------------------------------------------

def test_document_exists():
    """Document must exist at the canonical path defined in the design spec."""
    assert DOC_PATH.exists(), f"Document not found at {DOC_PATH}"


# ---------------------------------------------------------------------------
# Required sections
# ---------------------------------------------------------------------------

def test_section_1_governing_rule():
    """Section 1 (Governing Rule) must be present."""
    doc = _read_doc()
    s = _section(doc, "1. Governing Rule")
    assert s is not None, "Section 1 'Governing Rule' not found"
    assert len(s) > 0, "Section 1 is empty"
    # Must contain the scope limitation statement
    assert "OBEXGATE" in s
    assert "SOC 2" in s


def test_section_2_purpose():
    """Section 2 (Purpose) must be present and list the four spec items."""
    doc = _read_doc()
    s = _section(doc, "2. Purpose")
    assert s is not None, "Section 2 'Purpose' not found"
    # Must enumerate the four spec items from the design
    for item in [
        "Trust Services Criteria",
        "controls map",
        "evidence",
        "gaps",
    ]:
        assert item in s, f"Section 2 missing required item: {item}"


def test_section_3_applicable_tsc():
    """Section 3 must contain both §3.1 (applicable) and §3.2 (non-applicable)."""
    doc = _read_doc()
    s3 = _section(doc, "3. Applicable Trust Services Criteria")
    assert s3 is not None, "Section 3 not found"
    assert _section(doc, "3.1") is not None, "Section 3.1 (Applicable TSC) not found"
    assert _section(doc, "3.2") is not None, "Section 3.2 (Non-Applicable TSC) not found"


def test_section_3_1_applicable_tsc_table():
    """Section 3.1 must list all 12 applicable TSC with rationale."""
    doc = _read_doc()
    s = _section(doc, "3.1 Applicable TSC")
    assert s is not None
    # Check each required TSC from the design spec is present
    required_tsc = [
        "CC6.1",
        "CC6.6",
        "CC6.8",
        "CC7.1",
        "CC7.2",
        "CC8.1",
        "CC9.3",
        "A1.2",
        "PI1.1",
        "PI1.2",
        "C1.1",
        "C1.2",
    ]
    for tsc in required_tsc:
        assert tsc in s, f"Required TSC {tsc} not found in §3.1"


def test_section_3_2_non_applicable_tsc():
    """Section 3.2 must list all explicitly out-of-scope TSC."""
    doc = _read_doc()
    s = _section(doc, "3.2 Non-Applicable TSC")
    assert s is not None
    # At minimum, CC6.2 and CC6.3 must be listed as non-applicable
    for tsc in ["CC6.2", "CC6.3"]:
        assert tsc in s, f"Non-applicable TSC {tsc} not found in §3.2"


def test_section_4_control_mapping():
    """Section 4 must contain all five control-mapping subsections."""
    doc = _read_doc()
    s4 = _section(doc, "4. Control Mapping")
    assert s4 is not None, "Section 4 not found"
    for subsection in ["4.1", "4.2", "4.3", "4.4", "4.5"]:
        assert _section(doc, subsection) is not None, f"Section {subsection} not found"


def test_section_4_1_cc61():
    """Section 4.1 must enumerate CC6.1 controls with evidence and gaps."""
    doc = _read_doc()
    s = _section(doc, "4.1 CC6.1")
    assert s is not None
    # All four CC6.1 controls from the design spec
    for ctrl in ["CC6.1.1", "CC6.1.2", "CC6.1.3", "CC6.1.4"]:
        assert ctrl in s, f"Control {ctrl} not found in §4.1"


def test_section_4_2_cc72():
    """Section 4.2 must enumerate CC7.2 controls; GAP-001 must appear in CC7.2.3."""
    doc = _read_doc()
    s = _section(doc, "4.2 CC7.2")
    assert s is not None
    for ctrl in ["CC7.2.1", "CC7.2.2", "CC7.2.3", "CC7.2.4"]:
        assert ctrl in s, f"Control {ctrl} not found in §4.2"
    # GAP-001 must be associated with CC7.2.3
    assert "GAP-001" in s, "GAP-001 not found in §4.2"


def test_section_4_3_cc81():
    """Section 4.3 must enumerate CC8.1 controls with no gaps."""
    doc = _read_doc()
    s = _section(doc, "4.3 CC8.1")
    assert s is not None
    for ctrl in ["CC8.1.1", "CC8.1.2", "CC8.1.3"]:
        assert ctrl in s, f"Control {ctrl} not found in §4.3"


def test_section_4_4_integrity():
    """Section 4.4 must cover CC9.3, PI1.1, PI1.2 with no gaps."""
    doc = _read_doc()
    s = _section(doc, "4.4 CC9.3 / PI1.1 / PI1.2")
    assert s is not None
    for ctrl in ["CC9.3.1", "CC9.3.2", "PI1.1.1", "PI1.1.2", "PI1.2.1", "PI1.2.2"]:
        assert ctrl in s, f"Control {ctrl} not found in §4.4"


def test_section_4_5_confidentiality():
    """Section 4.5 must cover C1.1 and C1.2; GAP-002 must appear."""
    doc = _read_doc()
    s = _section(doc, "4.5 C1.1 / C1.2")
    assert s is not None
    for ctrl in ["C1.1.1", "C1.2.1"]:
        assert ctrl in s, f"Control {ctrl} not found in §4.5"
    assert "GAP-002" in s, "GAP-002 not found in §4.5"


def test_section_5_evidence_inventory():
    """Section 5 must enumerate all nine evidence types from the design spec."""
    doc = _read_doc()
    s = _section(doc, "5. Evidence Inventory")
    assert s is not None
    required_evidence = [
        "ImmutableEventLog",
        "EnforcementDecision",
        "ControlViolationRecord",
        "ClaimsToken",
        "GovernanceDecision",
        "AuditIntegrityReport",
        "AppealRequest",
        "WAL residue report",
        "Hash chain verification",
    ]
    for ev in required_evidence:
        assert ev in s, f"Evidence type '{ev}' not found in §5"


def test_section_6_gaps():
    """Section 6 must enumerate all three gaps with owner and timeline."""
    doc = _read_doc()
    s = _section(doc, "6. Enumerated Gaps")
    assert s is not None
    for gap in ["GAP-001", "GAP-002", "GAP-003"]:
        assert gap in s, f"Gap {gap} not found in §6"
    # Each gap must have remediation owner "Engineering"
    assert "Engineering" in s, "GAP remediation owner not found"
    # Each gap must have a timeline
    assert "timeline" in s.lower() or "before audit" in s.lower()


def test_gap_001_rels_to_cc72():
    """GAP-001 (escalation contract) must be mapped to CC7.2 and WQ-UNI-186."""
    doc = _read_doc()
    s = _section(doc, "6. Enumerated Gaps")
    assert s is not None
    # The GAP-001 row must contain CC7.2
    gap1_row_match = re.search(r"GAP-001.*?(?=GAP-002|$)", s, re.DOTALL)
    assert gap1_row_match is not None, "GAP-001 row not found in gaps table"
    gap1_text = gap1_row_match.group()
    assert "CC7.2" in gap1_text, "GAP-001 must map to CC7.2"
    assert "WQ-UNI-186" in gap1_text, "GAP-001 must reference WQ-UNI-186"


def test_gap_002_rels_to_c12():
    """GAP-002 (retention enforcement) must be mapped to C1.2."""
    doc = _read_doc()
    s = _section(doc, "6. Enumerated Gaps")
    gap2_row_match = re.search(r"GAP-002.*?(?=GAP-003|$)", s, re.DOTALL)
    assert gap2_row_match is not None, "GAP-002 row not found in gaps table"
    gap2_text = gap2_row_match.group()
    assert "C1.2" in gap2_text, "GAP-002 must map to C1.2"


def test_gap_003_rels_to_cc93_pi11():
    """GAP-003 (evidence export automation) must be mapped to CC9.3 and PI1.1."""
    doc = _read_doc()
    s = _section(doc, "6. Enumerated Gaps")
    gap3_row_match = re.search(r"GAP-003.*?$", s, re.DOTALL)
    assert gap3_row_match is not None, "GAP-003 row not found in gaps table"
    gap3_text = gap3_row_match.group()
    assert "CC9.3" in gap3_text, "GAP-003 must map to CC9.3"
    assert "PI1.1" in gap3_text, "GAP-003 must map to PI1.1"


def test_section_7_audit_period():
    """Section 7 must state the audit period begins at first commercial deployment."""
    doc = _read_doc()
    s = _section(doc, "7. Audit Period")
    assert s is not None, "Section 7 not found"
    assert "first commercial deployment" in s.lower(), "Audit period trigger not found"
    assert "six months" in s.lower(), "Minimum observation period not found"


def test_section_8_cross_references():
    """Section 8 must cross-reference system invariants and related WQ items."""
    doc = _read_doc()
    s8 = _section(doc, "8. Cross-References")
    assert s8 is not None, "Section 8 not found"
    assert _section(doc, "8.1") is not None, "Section 8.1 (Invariants) not found"
    assert _section(doc, "8.2") is not None, "Section 8.2 (Related WQ Items) not found"
    # Invariants
    s81 = _section(doc, "8.1 System Design Invariants")
    for inv in ["Invariant 1", "Invariant 2", "Invariant 3", "Invariant 4"]:
        assert inv in s81, f"{inv} not found in §8.1"
    # Related WQ items
    s82 = _section(doc, "8.2 Related WQ Items")
    for wq in ["WQ-UNI-191", "WQ-UNI-192", "WQ-UNI-184", "WQ-UNI-186", "WQ-UNI-204", "WQ-UNI-217"]:
        assert wq in s82, f"{wq} not found in §8.2"


def test_no_tbd_or_todo_placeholders():
    """No required section may contain 'TODO' or 'TBD' placeholder text."""
    doc = _read_doc()
    required_sections = [
        "1. Governing Rule",
        "2. Purpose",
        "3. Applicable Trust Services Criteria",
        "4. Control Mapping",
        "5. Evidence Inventory",
        "6. Enumerated Gaps",
        "7. Audit Period",
        "8. Cross-References",
    ]
    for heading in required_sections:
        s = _section(doc, heading)
        if s is None:
            continue  # caught by separate test
        assert "TODO" not in s, f"TODO placeholder found in section '{heading}'"
        assert "TBD" not in s.upper(), f"TBD placeholder found in section '{heading}'"