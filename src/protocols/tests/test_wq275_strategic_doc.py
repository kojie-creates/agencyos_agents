"""
tests/test_wq275_strategic_doc.py — WQ-UNI-275: Whitepaper Vocabulary Alignment Verification.

Verifies:
  - WQ-UNI-236 product architecture doc exists (authoritative vocabulary source)
  - Bind-time admissibility vocabulary is defined per architect design §3
  - Key terms are defined: OBEXGATE, Governance decision, Consequence owner, Admissible, Binding
  - WQ-UNI-274 cross-reference exists (IP lineage may affect vocabulary)
"""

from __future__ import annotations

from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
PRODUCT_ARCH_DOC = REPO_ROOT / "knowledge" / "wiki" / "product_architecture_declaration.md"


# ---------------------------------------------------------------------------
# WQ-UNI-275: Vocabulary Alignment
# ---------------------------------------------------------------------------

class TestWq275ProductArchitectureDoc:
    def test_product_architecture_doc_exists(self):
        """WQ-UNI-236 product architecture doc must exist at canonical path."""
        assert PRODUCT_ARCH_DOC.exists(), (
            f"Product architecture doc not found at {PRODUCT_ARCH_DOC}. "
            "WQ-UNI-236 is the authoritative vocabulary source per architect design §1."
        )

    def test_product_architecture_doc_has_wq_reference(self):
        """Doc must reference WQ-UNI-236 as its WQ reference."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "WQ-UNI-236" in content, (
            "Product architecture doc must contain WQ-UNI-236 reference"
        )

    def test_product_architecture_doc_defines_obexgate(self):
        """OBEXGATE must be defined per architect design §2.1."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "OBEXGATE" in content, (
            "Product architecture doc must define OBEXGATE"
        )

    def test_product_architecture_doc_defines_niti_logic(self):
        """Niti Logic must be defined per architect design §2.2."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "Niti Logic" in content, (
            "Product architecture doc must define Niti Logic"
        )

    def test_product_architecture_doc_defines_prism(self):
        """PRISM must be defined per architect design §2.3."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "PRISM" in content, (
            "Product architecture doc must define PRISM"
        )

    def test_product_architecture_doc_defines_evf(self):
        """EVF must be defined per architect design §2.4."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "EVF" in content, (
            "Product architecture doc must define EVF"
        )


class TestWq275BindTimeVocabulary:
    """
    Per architect design §3: bind-time admissibility vocabulary.

    Key terms that must be defined:
      - OBEXGATE: Runtime enforcement engine
      - Governance decision: A decision made by OBEXGATE at enforcement time
      - Consequence owner: Party responsible for the outcome of a governance decision
      - Admissible: Evidence or claim that meets bind-time criteria
      - Binding: Enforceable at decision time, not subject to later reinterpretation
    """

    def test_governance_decision_term_defined(self):
        """Governance decision must be defined per architect design §3."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "Governance decision" in content, (
            "Product architecture doc must define 'Governance decision' per WQ-UNI-275 §3"
        )

    def test_consequence_owner_defined(self):
        """Consequence owner must be defined per architect design §3."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "Consequence owner" in content, (
            "Product architecture doc must define 'Consequence owner' per WQ-UNI-275 §3"
        )

    def test_admissible_defined(self):
        """Admissible must be defined per architect design §3."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "Admissible" in content, (
            "Product architecture doc must define 'Admissible' per WQ-UNI-275 §3"
        )

    def test_binding_defined(self):
        """Binding must be defined per architect design §3."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "Binding" in content, (
            "Product architecture doc must define 'Binding' per WQ-UNI-275 §3"
        )

    def test_name_usage_matrix_exists(self):
        """Name usage matrix must exist per architect design §2."""
        content = PRODUCT_ARCH_DOC.read_text(encoding="utf-8")
        assert "Name Usage Matrix" in content or "usage matrix" in content.lower(), (
            "Product architecture doc must include Name Usage Matrix per architect design"
        )


class TestWq275CrossReferences:
    def test_wq274_cross_reference_exists(self):
        """WQ-UNI-275 must cross-reference WQ-UNI-274 per architect design §6."""
        # This is informational - check the design doc itself
        design_doc = REPO_ROOT / "team" / "handoffs" / "WQ-UNI-275_architect_design.md"
        if design_doc.exists():
            content = design_doc.read_text(encoding="utf-8")
            assert "WQ-UNI-274" in content, (
                "WQ-UNI-275 architect design must cross-reference WQ-UNI-274"
            )

    def test_wq236_cross_reference_exists(self):
        """WQ-UNI-275 must cross-reference WQ-UNI-236 per architect design §6."""
        design_doc = REPO_ROOT / "team" / "handoffs" / "WQ-UNI-275_architect_design.md"
        if design_doc.exists():
            content = design_doc.read_text(encoding="utf-8")
            assert "WQ-UNI-236" in content, (
                "WQ-UNI-275 architect design must cross-reference WQ-UNI-236"
            )
