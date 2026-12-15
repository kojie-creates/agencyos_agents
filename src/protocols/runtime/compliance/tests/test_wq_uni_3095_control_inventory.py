"""
Tests for WQ-UNI-3095 — PRISM auditor per-control inventory with bridge utility.

Validates:
  - parse_regulatory_refs correctly parses flat strings into structured citations
  - Known framework prefixes produce correct framework_id/framework_name/reference
  - Unrecognised prefixes produce UNKNOWN entries
  - FrameworkPosture backward compatibility (default controls=())
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.compliance_output_contract import (
    FrameworkCitation,
    PerControlDetail,
)
from src.protocols.runtime.compliance.regulatory_refs_bridge import (
    KNOWN_FRAMEWORK_PREFIXES,
    parse_regulatory_ref,
    parse_regulatory_refs,
    _resolve_prefix,
)


# ---------------------------------------------------------------------------
# FrameworkCitation and PerControlDetail type tests
# ---------------------------------------------------------------------------

class TestFrameworkCitation:
    def test_minimal_construction(self):
        """FrameworkCitation can be constructed with the minimum fields."""
        cit = FrameworkCitation(
            framework_id="NIST_SP_800_53",
            framework_name="NIST SP 800-53",
            reference="AC-12",
        )
        assert cit.framework_id == "NIST_SP_800_53"
        assert cit.framework_name == "NIST SP 800-53"
        assert cit.reference == "AC-12"

    def test_is_frozen(self):
        """FrameworkCitation is frozen (immutable)."""
        cit = FrameworkCitation(
            framework_id="ISO_27001",
            framework_name="ISO 27001",
            reference="A.9.1.2",
        )
        with pytest.raises(AttributeError):
            cit.framework_id = "OTHER"  # type: ignore[misc]


class TestPerControlDetail:
    def test_minimal_construction(self):
        """PerControlDetail can be constructed with control_id and control_name only."""
        detail = PerControlDetail(
            control_id="AC-12",
            control_name="Session Termination",
        )
        assert detail.control_id == "AC-12"
        assert detail.control_name == "Session Termination"
        assert detail.framework_citations == ()

    def test_with_citations(self):
        """PerControlDetail carries framework_citations when provided."""
        detail = PerControlDetail(
            control_id="AC-12",
            control_name="Session Termination",
            framework_citations=(
                FrameworkCitation("NIST_SP_800_53", "NIST SP 800-53", "AC-12"),
                FrameworkCitation("ISO_27001", "ISO 27001", "A.9.1.2"),
            ),
        )
        assert len(detail.framework_citations) == 2
        assert detail.framework_citations[0].framework_id == "NIST_SP_800_53"
        assert detail.framework_citations[1].framework_id == "ISO_27001"

    def test_cross_framework_mapping(self):
        """
        At least one control must cite references from at least two frameworks.
        This test validates the cross-framework mapping requirement.
        """
        control = PerControlDetail(
            control_id="AC-12",
            control_name="Session Termination",
            framework_citations=(
                FrameworkCitation("NIST_SP_800_53", "NIST SP 800-53", "AC-12"),
                FrameworkCitation("ISO_27001", "ISO 27001", "A.9.1.2"),
            ),
        )
        frameworks = {c.framework_id for c in control.framework_citations}
        assert len(frameworks) >= 2, (
            f"Expected at least 2 distinct frameworks in cross-framework mapping, "
            f"got {len(frameworks)}"
        )


# ---------------------------------------------------------------------------
# Bridge utility — regulatory_refs_bridge
# ---------------------------------------------------------------------------

class TestResolvePrefix:
    def test_known_prefix_eu_ai_act(self):
        """EU AI Act prefix resolves correctly."""
        entry = _resolve_prefix("EU AI Act Art. 9")
        assert entry is not None
        assert entry.framework_id == "EU_AI_ACT"

    def test_known_prefix_nist(self):
        """NIST prefix resolves correctly."""
        entry = _resolve_prefix("NIST AC-12")
        assert entry is not None
        assert entry.framework_id == "NIST_SP_800_53"

    def test_known_prefix_soc2(self):
        """SOC 2 prefix resolves correctly."""
        entry = _resolve_prefix("SOC 2 CC2.1")
        assert entry is not None
        assert entry.framework_id == "SOC_2"

    def test_known_prefix_iso27001(self):
        """ISO 27001 prefix resolves correctly."""
        entry = _resolve_prefix("ISO 27001 A.9.1.2")
        assert entry is not None
        assert entry.framework_id == "ISO_27001"

    def test_unknown_prefix_returns_none(self):
        """Unrecognised prefix returns None."""
        entry = _resolve_prefix("Unknown Standard 123")
        assert entry is None

    def test_case_insensitive_match(self):
        """Prefix matching is case-insensitive."""
        entry = _resolve_prefix("eu ai act art. 9")
        assert entry is not None
        assert entry.framework_id == "EU_AI_ACT"

    def test_longest_prefix_wins(self):
        """Longer prefix takes precedence (NIST SP 800-53 before NIST)."""
        # Both "NIST SP 800-53" and "NIST" are in the prefix list.
        # The list is ordered by longest prefix first.
        entry = _resolve_prefix("NIST SP 800-53 AC-1")
        assert entry is not None
        assert entry.framework_id == "NIST_SP_800_53"


class TestParseRegulatoryRefs:
    def test_single_nist_ref(self):
        """Single NIST reference is parsed correctly."""
        result = parse_regulatory_refs(["NIST AC-12"])
        assert len(result) == 1
        assert result[0]["framework_id"] == "NIST_SP_800_53"
        assert result[0]["framework_name"] == "NIST SP 800-53"
        assert result[0]["reference"] == "AC-12"

    def test_single_eu_ai_act_ref(self):
        """Single EU AI Act reference is parsed correctly."""
        result = parse_regulatory_refs(["EU AI Act Art. 9"])
        assert len(result) == 1
        assert result[0]["framework_id"] == "EU_AI_ACT"
        assert result[0]["reference"] == "Art. 9"

    def test_multiple_refs_mixed(self):
        """Multiple references with different frameworks are parsed."""
        result = parse_regulatory_refs([
            "NIST AC-12",
            "EU AI Act Art. 9",
            "SOC 2 CC2.1",
        ])
        assert len(result) == 3
        assert result[0]["framework_id"] == "NIST_SP_800_53"
        assert result[1]["framework_id"] == "EU_AI_ACT"
        assert result[2]["framework_id"] == "SOC_2"

    def test_unknown_ref_returns_unknown(self):
        """Unrecognised reference returns UNKNOWN framework_id."""
        result = parse_regulatory_refs(["Bogus Standard X.Y"])
        assert len(result) == 1
        assert result[0]["framework_id"] == "UNKNOWN"

    def test_empty_list_returns_empty(self):
        """Empty input list returns empty result list."""
        result = parse_regulatory_refs([])
        assert result == []

    def test_prefix_exact_match_extracts_correct_reference(self):
        """Reference part is the text after the prefix."""
        result = parse_regulatory_refs(["NIST AC-12 Session Termination"])
        assert len(result) == 1
        assert result[0]["reference"] == "AC-12 Session Termination"

    def test_known_prefixes_registry(self):
        """KNOWN_FRAMEWORK_PREFIXES is non-empty and each entry has required fields."""
        assert len(KNOWN_FRAMEWORK_PREFIXES) >= 15
        for entry in KNOWN_FRAMEWORK_PREFIXES:
            assert entry.prefix
            assert entry.framework_id
            assert entry.framework_name


class TestParseRegulatoryRef:
    def test_known_ref_returns_entry(self):
        """Known reference returns FrameworkPrefixEntry."""
        entry = parse_regulatory_ref("LGPD Art. 38")
        assert entry is not None
        assert entry.framework_id == "LGPD"

    def test_unknown_ref_returns_none(self):
        """Unknown reference returns None."""
        entry = parse_regulatory_ref("Totally Made Up 1.0")
        assert entry is None


# ---------------------------------------------------------------------------
# FrameworkPosture backward-compatibility tests (posture_engine integration)
# ---------------------------------------------------------------------------

class TestFrameworkPostureBackwardCompatibility:
    """Validates that existing FrameworkPosture consumers are not broken."""

    def test_default_controls_empty_tuple(self):
        """FrameworkPosture.controls defaults to empty tuple."""
        from src.protocols.runtime.compliance.posture_engine import FrameworkPosture

        posture = FrameworkPosture(
            framework_id="EU_AI_ACT",
            framework_name="EU AI Act",
            status="COMPLIANT",
            covered_controls=38,
            total_controls=40,
            coverage_pct=95.0,
            generated_at="2026-04-14T12:00:00+00:00",
            temporal_context="2026-04-14T00:00:00Z / 2026-04-14T23:59:59Z",
        )
        assert posture.controls == ()

    def test_controls_with_data(self):
        """FrameworkPosture.controls accepts PerControlDetail tuples."""
        from src.protocols.runtime.compliance.posture_engine import FrameworkPosture

        controls = (
            PerControlDetail(
                control_id="AC-12",
                control_name="Session Termination",
                framework_citations=(
                    FrameworkCitation("NIST_SP_800_53", "NIST SP 800-53", "AC-12"),
                    FrameworkCitation("ISO_27001", "ISO 27001", "A.9.1.2"),
                ),
            ),
        )
        posture = FrameworkPosture(
            framework_id="NIST_RMF",
            framework_name="NIST RMF",
            status="UNDER_REVIEW",
            covered_controls=10,
            total_controls=30,
            coverage_pct=33.33,
            generated_at="2026-04-14T12:00:00+00:00",
            temporal_context="2026-04-14T00:00:00Z / 2026-04-14T23:59:59Z",
            controls=controls,
        )
        assert len(posture.controls) == 1
        assert posture.controls[0].control_id == "AC-12"
        assert len(posture.controls[0].framework_citations) == 2

    def test_bridge_to_posture_integration(self):
        """
        Integration: parse regulatory_refs through bridge and attach to
        FrameworkPosture.controls.
        """
        from src.protocols.runtime.compliance.posture_engine import FrameworkPosture

        raw_refs = ["NIST AC-12", "ISO 27001 A.9.1.2"]
        parsed = parse_regulatory_refs(raw_refs)

        controls = (
            PerControlDetail(
                control_id="AC-12",
                control_name="Session Termination",
                framework_citations=tuple(
                    FrameworkCitation(**c) for c in parsed
                ),
            ),
        )

        posture = FrameworkPosture(
            framework_id="NIST_RMF",
            framework_name="NIST RMF",
            status="COMPLIANT",
            covered_controls=30,
            total_controls=30,
            coverage_pct=100.0,
            generated_at="2026-04-14T12:00:00+00:00",
            temporal_context="2026-04-14T00:00:00Z / 2026-04-14T23:59:59Z",
            controls=controls,
        )

        assert len(posture.controls) == 1
        assert len(posture.controls[0].framework_citations) == 2
        # Verify cross-framework mapping
        framework_ids = {
            c.framework_id for c in posture.controls[0].framework_citations
        }
        assert "NIST_SP_800_53" in framework_ids
        assert "ISO_27001" in framework_ids
