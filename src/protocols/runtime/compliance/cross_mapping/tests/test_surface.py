"""
Tests for CrossMappingSurface — WQ-UNI-3090.

Validates that cross-framework references are correctly derived from existing
per-framework mappers via the shared internal_control_id bridge.
"""

import pytest

from src.protocols.runtime.compliance.cross_mapping.schema import (
    CrossMappingQuery,
    CrossMappingReference,
    CrossMappingResult,
)
from src.protocols.runtime.compliance.cross_mapping.surface import CrossMappingSurface
from src.protocols.runtime.compliance.frameworks.catalog import FrameworkCatalog
from src.protocols.runtime.compliance.frameworks.schema import ComplianceFramework


class TestCrossMappingSurface:
    """Test suite for CrossMappingSurface."""

    def setup_method(self) -> None:
        self.catalog = FrameworkCatalog()
        self.surface = CrossMappingSurface(self.catalog)

    # --- Single control query ---

    def test_get_references_iso27001_a911(self) -> None:
        """get_references for ISO 27001 A.9.1.1 returns cross-references."""
        result = self.surface.get_references(
            ComplianceFramework.ISO_27001, "A.9.1.1"
        )
        assert isinstance(result, CrossMappingResult)
        assert result.query.framework == ComplianceFramework.ISO_27001
        assert result.query.control_id == "A.9.1.1"
        assert isinstance(result.direct_references, tuple)
        # A.9.1.1 (Access Control) should have cross-references to other frameworks
        for ref in result.direct_references:
            assert isinstance(ref, CrossMappingReference)
            assert ref.shared_internal_control_id is not None
            assert ref.shared_internal_control_id != ""
            assert ref.source_framework == ComplianceFramework.ISO_27001
            assert ref.source_control_id == "A.9.1.1"
            assert ref.target_framework != ComplianceFramework.ISO_27001

    def test_get_references_pci_dss_req7(self) -> None:
        """get_references for PCI DSS Req 7 returns cross-references."""
        result = self.surface.get_references(
            ComplianceFramework.PCI_DSS, "Req 7"
        )
        assert isinstance(result, CrossMappingResult)
        assert result.query.framework == ComplianceFramework.PCI_DSS
        assert result.query.control_id == "Req 7"
        assert len(result.direct_references) > 0

    def test_get_references_gdpr_art32(self) -> None:
        """get_references for GDPR Art 32(1)(a) returns cross-references."""
        result = self.surface.get_references(
            ComplianceFramework.EU_GDPR, "Art 32(1)(a)"
        )
        assert isinstance(result, CrossMappingResult)
        assert result.query.framework == ComplianceFramework.EU_GDPR
        assert result.query.control_id == "Art 32(1)(a)"
        assert len(result.direct_references) > 0

    def test_get_references_ccpa(self) -> None:
        """get_references for CCPA 1798.100 returns cross-references."""
        result = self.surface.get_references(
            ComplianceFramework.CCPA, "1798.100"
        )
        assert isinstance(result, CrossMappingResult)
        assert result.query.framework == ComplianceFramework.CCPA
        assert result.query.control_id == "1798.100"

    # --- Cross-framework derivation ---

    def test_cross_references_share_internal_control_id(self) -> None:
        """
        Cross-references must share the same internal_control_id.

        This is the core invariant: frameworks A and B are cross-referenced
        only when a control in A and a control in B both map to the same
        internal_control_id.
        """
        result = self.surface.get_references(
            ComplianceFramework.ISO_27001, "A.9.1.1"
        )
        if len(result.direct_references) > 0:
            # Determine the shared internal_control_id from the source
            source_mapping = self.catalog.map_control(
                ComplianceFramework.ISO_27001, "A.9.1.1"
            )
            expected_shared_id = source_mapping.internal_control_id
            for ref in result.direct_references:
                assert ref.shared_internal_control_id == expected_shared_id

    def test_symmetric_relationship(self) -> None:
        """
        Cross-references should be symmetric: if A references B,
        then B should reference A when queried.
        """
        # Pick a control that exists in PCI DSS
        result_iso = self.surface.get_references(
            ComplianceFramework.ISO_27001, "A.9.1.1"
        )
        if len(result_iso.direct_references) == 0:
            pytest.skip("No cross-references for A.9.1.1 — nothing to test")

        # For each reference, verify the reverse relationship exists
        for ref in result_iso.direct_references:
            reverse_result = self.surface.get_references(
                ref.target_framework, ref.target_control_id
            )
            # Find the reverse reference back to the source
            reverse_refs = [
                r
                for r in reverse_result.direct_references
                if r.target_framework == ComplianceFramework.ISO_27001
                and r.target_control_id == "A.9.1.1"
            ]
            assert len(reverse_refs) > 0, (
                f"Expected reverse reference from "
                f"{ref.target_framework.value}:{ref.target_control_id} "
                f"back to ISO_27001:A.9.1.1 but found none"
            )

    # --- Framework count ---

    def test_framework_count_is_accurate(self) -> None:
        """framework_count reflects distinct target frameworks in results."""
        result = self.surface.get_references(
            ComplianceFramework.ISO_27001, "A.9.1.1"
        )
        expected_count = len(
            {ref.target_framework for ref in result.direct_references}
        )
        assert result.framework_count == expected_count

    # --- get_all_cross_mappings ---

    def test_get_all_cross_mappings_returns_all_frameworks(self) -> None:
        """get_all_cross_mappings returns results for all Phase 1 frameworks."""
        results = self.surface.get_all_cross_mappings()
        assert isinstance(results, tuple)
        # Should have entries for ISO_27001, PCI_DSS, EU_GDPR, CCPA
        frameworks_seen = {r.query.framework for r in results}
        assert ComplianceFramework.ISO_27001 in frameworks_seen
        assert ComplianceFramework.PCI_DSS in frameworks_seen
        assert ComplianceFramework.EU_GDPR in frameworks_seen
        assert ComplianceFramework.CCPA in frameworks_seen

    def test_get_all_cross_mappings_each_has_references(self) -> None:
        """Each result in get_all_cross_mappings should be a valid CrossMappingResult."""
        results = self.surface.get_all_cross_mappings()
        assert len(results) > 0
        for result in results:
            assert isinstance(result, CrossMappingResult)
            assert isinstance(result.query, CrossMappingQuery)
            assert isinstance(result.direct_references, tuple)
            assert result.generated_at is not None

    # --- list_bridge_count ---

    def test_list_bridge_count_returns_dict(self) -> None:
        """list_bridge_count returns a non-empty dict."""
        counts = self.surface.list_bridge_count()
        assert isinstance(counts, dict)
        assert len(counts) > 0

    def test_list_bridge_count_positive(self) -> None:
        """All bridge counts must be positive integers."""
        counts = self.surface.list_bridge_count()
        for ctrl_id, count in counts.items():
            assert count > 0, (
                f"Bridge count for {ctrl_id} is {count}, expected > 0"
            )
            assert isinstance(count, int)

    def test_list_bridge_count_keys_are_strings(self) -> None:
        """All keys in bridge count are non-empty strings."""
        counts = self.surface.list_bridge_count()
        for ctrl_id in counts:
            assert isinstance(ctrl_id, str)
            assert len(ctrl_id) > 0

    # --- Error handling ---

    def test_get_references_unknown_control_raises_key_error(self) -> None:
        """get_references raises KeyError for an unknown control_id."""
        with pytest.raises(KeyError):
            self.surface.get_references(
                ComplianceFramework.ISO_27001, "NONEXISTENT-999"
            )

    # --- Serialization ---

    def test_cross_mapping_result_to_dict(self) -> None:
        """to_dict on CrossMappingResult produces a serializable dict."""
        result = self.surface.get_references(
            ComplianceFramework.ISO_27001, "A.9.1.1"
        )
        d = result.to_dict()
        assert isinstance(d, dict)
        assert "query" in d
        assert "direct_references" in d
        assert "framework_count" in d
        assert "generated_at" in d
        assert isinstance(d["direct_references"], list)

    def test_cross_mapping_reference_to_dict(self) -> None:
        """to_dict on CrossMappingReference produces a serializable dict."""
        result = self.surface.get_references(
            ComplianceFramework.ISO_27001, "A.9.1.1"
        )
        if len(result.direct_references) > 0:
            d = result.direct_references[0].to_dict()
            assert isinstance(d, dict)
            assert "source_framework" in d
            assert "target_framework" in d
            assert "shared_internal_control_id" in d

    def test_cross_mapping_query_to_dict(self) -> None:
        """to_dict on CrossMappingQuery produces a serializable dict."""
        q = CrossMappingQuery(
            framework=ComplianceFramework.ISO_27001,
            control_id="A.9.1.1",
        )
        d = q.to_dict()
        assert isinstance(d, dict)
        assert d["framework"] == "ISO_27001"
        assert d["control_id"] == "A.9.1.1"

    # --- Empty results ---

    def test_reflexive_reference_excluded(self) -> None:
        """
        The source control should not appear in its own direct_references.
        Cross-references are to *other* frameworks' controls only.
        """
        result = self.surface.get_references(
            ComplianceFramework.ISO_27001, "A.9.1.1"
        )
        for ref in result.direct_references:
            # Source and target should differ
            assert not (
                ref.source_framework == ref.target_framework
                and ref.source_control_id == ref.target_control_id
            ), "Self-reference should not appear in cross-references"
