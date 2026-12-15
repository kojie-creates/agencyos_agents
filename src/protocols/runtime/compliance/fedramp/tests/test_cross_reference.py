"""
WQ-UNI-3083 — FedRAMP cross-reference engine tests.

Verifies:
1. lookup() by control_id returns expected references.
2. lookup() filtered by target_framework works.
3. lookup() unknown control_id returns empty tuple.
4. get_all_references() groups by target_framework.
5. No duplicate source+target pairs in the catalogue.
6. All referenced control_ids exist in the control catalogue.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.fedramp.controls import CONTROLS_BY_ID
from src.protocols.runtime.compliance.fedramp.cross_reference import (
    ALL_CROSS_REFERENCES,
    FedRAMPCrossReferenceEngine,
)
from src.protocols.runtime.compliance.fedramp.schema import FedRAMPCrossReference


class TestFedRAMPCrossReferenceEngine:
    """Test FedRAMPCrossReferenceEngine."""

    def setup_method(self) -> None:
        self.engine = FedRAMPCrossReferenceEngine()

    def test_lookup_by_control_returns_expected_refs(self) -> None:
        """lookup('AC-2') returns cross-references including SOC_2."""
        refs = self.engine.lookup("AC-2")
        assert len(refs) > 0
        assert any(r.target_framework == "SOC_2" for r in refs)
        assert any(r.target_framework == "ISO_27001" for r in refs)
        assert any(r.target_framework == "NIST_CSF" for r in refs)

    def test_lookup_filtered_by_framework(self) -> None:
        """lookup('AC-1', 'SOC_2') returns only SOC_2 refs."""
        refs = self.engine.lookup("AC-1", target_framework="SOC_2")
        assert len(refs) > 0
        assert all(r.target_framework == "SOC_2" for r in refs)

    def test_lookup_unknown_control_returns_empty(self) -> None:
        """Unknown control_id returns empty tuple."""
        refs = self.engine.lookup("NONEXISTENT-99")
        assert refs == ()

    def test_lookup_unknown_framework_returns_empty(self) -> None:
        """Unknown target_framework returns empty tuple."""
        refs = self.engine.lookup("AC-1", target_framework="HIPA")
        assert refs == ()

    def test_get_all_references_returns_dict(self) -> None:
        """get_all_references returns dict keyed by framework."""
        all_refs = self.engine.get_all_references("AC-1")
        assert isinstance(all_refs, dict)
        assert "SOC_2" in all_refs
        assert "ISO_27001" in all_refs
        assert "NIST_CSF" in all_refs
        # Each framework has at least one reference
        for framework, refs in all_refs.items():
            assert len(refs) >= 1
            for ref in refs:
                assert isinstance(ref, FedRAMPCrossReference)

    def test_get_all_references_unknown_control(self) -> None:
        """Unknown control_id in get_all_references returns empty dict."""
        all_refs = self.engine.get_all_references("NONEXISTENT-99")
        assert all_refs == {}

    def test_list_controls_with_refs(self) -> None:
        """list_controls_with_refs returns sorted control IDs with refs."""
        ids = self.engine.list_controls_with_refs()
        assert len(ids) > 0
        # Check sorted
        assert ids == tuple(sorted(ids))
        # Every ID should be a valid control in the catalogue
        for ctrl_id in ids:
            assert ctrl_id in CONTROLS_BY_ID, (
                f"Cross-reference points to unknown control: {ctrl_id}"
            )


class TestCrossReferenceCatalogue:
    """Test the cross-reference catalogue integrity."""

    def test_all_referenced_controls_exist(self) -> None:
        """Every cross-reference source_control_id exists in the control catalogue."""
        for ref in ALL_CROSS_REFERENCES:
            assert ref.source_control_id in CONTROLS_BY_ID, (
                f"Cross-reference source {ref.source_control_id} "
                f"not found in control catalogue"
            )

    def test_no_duplicate_cross_references(self) -> None:
        """No duplicate (source, target_framework, target_control_id) tuples."""
        seen: set[tuple[str, str, str]] = set()
        for ref in ALL_CROSS_REFERENCES:
            key = (ref.source_control_id, ref.target_framework, ref.target_control_id)
            assert key not in seen, (
                f"Duplicate cross-reference: {key}"
            )
            seen.add(key)

    def test_all_refs_are_instances(self) -> None:
        """ALL_CROSS_REFERENCES contains FedRAMPCrossReference instances."""
        assert len(ALL_CROSS_REFERENCES) > 0
        for ref in ALL_CROSS_REFERENCES:
            assert isinstance(ref, FedRAMPCrossReference)

    def test_known_frameworks(self) -> None:
        """All target_framework values are from the expected set."""
        known = {"SOC_2", "ISO_27001", "NIST_CSF"}
        for ref in ALL_CROSS_REFERENCES:
            assert ref.target_framework in known, (
                f"Unexpected framework: {ref.target_framework}"
            )

    def test_engine_isolated_state(self) -> None:
        """Multiple engine instances don't share mutable state."""
        engine1 = FedRAMPCrossReferenceEngine()
        engine2 = FedRAMPCrossReferenceEngine()
        refs1 = engine1.lookup("AC-1")
        refs2 = engine2.lookup("AC-1")
        assert len(refs1) == len(refs2)
        assert all(
            r1.source_control_id == r2.source_control_id
            for r1, r2 in zip(refs1, refs2)
        )
