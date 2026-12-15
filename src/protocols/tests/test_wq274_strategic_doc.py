"""
tests/test_wq274_strategic_doc.py — WQ-UNI-274: IP Lineage Consistency Verification.

Verifies:
  - knowledge/wiki/ip_lineage_evf_to_obexgate.md exists (WQ-UNI-238b authoritative doc)
  - IP lineage chain is documented (EVF Paper -> WQ-UNI-176 -> WQ-UNI-177/183)
"""

from __future__ import annotations

from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
IP_LINEAGE_DOC = REPO_ROOT / "knowledge" / "wiki" / "ip_lineage_evf_to_obexgate.md"


# ---------------------------------------------------------------------------
# WQ-UNI-274: IP Lineage consistency check
# ---------------------------------------------------------------------------

class TestWq274IpLineageDoc:
    def test_ip_lineage_doc_exists(self):
        """WQ-UNI-238b IP lineage doc must exist at canonical path."""
        assert IP_LINEAGE_DOC.exists(), (
            f"IP lineage doc not found at {IP_LINEAGE_DOC}. "
            "WQ-UNI-238b is the authoritative IP lineage for OBEXGATE."
        )

    def test_ip_lineage_doc_has_wq_reference(self):
        """Doc must reference WQ-UNI-238b as its WQ reference."""
        content = IP_LINEAGE_DOC.read_text(encoding="utf-8")
        assert "WQ-UNI-238b" in content, (
            "IP lineage doc must contain WQ-UNI-238b reference"
        )

    def test_ip_lineage_doc_has_chain_of_authority(self):
        """Doc must document the IP lineage chain per architect design §3."""
        content = IP_LINEAGE_DOC.read_text(encoding="utf-8")
        required_steps = ["EVF Paper", "WQ-UNI-176", "WQ-UNI-177", "WQ-UNI-183"]
        for step in required_steps:
            assert step in content, (
                f"IP lineage chain missing step: {step}. "
                "Chain must be: EVF Paper -> Consequence Ownership -> WQ-UNI-176 -> WQ-UNI-177/183"
            )

    def test_ip_lineage_doc_has_code_anchors(self):
        """Doc must include concrete file paths per architect design §3."""
        content = IP_LINEAGE_DOC.read_text(encoding="utf-8")
        required_anchors = [
            "exception_registry.py",
            "enforcement_gate.py",
            "control_violation_writer.py",
        ]
        for anchor in required_anchors:
            assert anchor in content, (
                f"IP lineage doc missing code anchor: {anchor}"
            )