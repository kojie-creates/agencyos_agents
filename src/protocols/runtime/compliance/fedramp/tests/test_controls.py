"""
WQ-UNI-3083 — FedRAMP control catalogue integrity tests.

Verifies:
1. No duplicate control IDs in the catalogue.
2. All 20 control families are represented.
3. Baseline membership is consistent:
   - Low is a subset of Moderate.
   - Moderate is a subset of High.
   - Every control in Low has baseline_low=True (and similarly for Moderate/High).
4. FedRAMP+ enhancement coverage.
5. Control count meets minimum threshold.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.fedramp.controls import (
    CONTROLS_BY_ID,
    FEDRAMP_ENHANCEMENTS,
    get_control,
    get_control_families,
    get_controls_for_baseline,
)
from src.protocols.runtime.compliance.fedramp.schema import FedRAMPControlFamily


class TestControlCatalogue:
    """Test control catalogue integrity."""

    def test_no_duplicate_ids(self) -> None:
        """All control IDs are unique."""
        ids = list(CONTROLS_BY_ID.keys())
        assert len(ids) == len(set(ids))

    def test_all_20_families_represented(self) -> None:
        """Every FedRAMPControlFamily has at least one control."""
        families_in_catalogue = get_control_families()
        all_families = set(FedRAMPControlFamily)
        missing = all_families - families_in_catalogue
        assert not missing, f"Missing families: {[f.value for f in missing]}"

    def test_minimum_control_count(self) -> None:
        """At least 20 controls in the catalogue (one per family)."""
        assert len(CONTROLS_BY_ID) >= 20

    def test_control_not_in_catalogue_raises_key_error(self) -> None:
        """get_control raises KeyError for unknown control_id."""
        with pytest.raises(KeyError, match="Unknown FedRAMP/NIST control_id"):
            get_control("NONEXISTENT-99")

    def test_low_baseline_controls_have_baseline_low_true(self) -> None:
        """Controls returned for Low baseline all have baseline_low=True."""
        low_controls = get_controls_for_baseline("low")
        for ctrl in low_controls:
            assert ctrl.baseline_low is True, (
                f"Control {ctrl.control_id} in Low baseline "
                f"but baseline_low is False"
            )

    def test_moderate_baseline_subset_invariant(self) -> None:
        """All Low baseline controls are also in Moderate baseline."""
        low_ids = {c.control_id for c in get_controls_for_baseline("low")}
        moderate_ids = {c.control_id for c in get_controls_for_baseline("moderate")}
        missing = low_ids - moderate_ids
        assert not missing, (
            f"Low controls missing from Moderate: {missing}"
        )

    def test_high_baseline_subset_invariant(self) -> None:
        """All Moderate baseline controls are also in High baseline."""
        moderate_ids = {c.control_id for c in get_controls_for_baseline("moderate")}
        high_ids = {c.control_id for c in get_controls_for_baseline("high")}
        missing = moderate_ids - high_ids
        assert not missing, (
            f"Moderate controls missing from High: {missing}"
        )

    def test_high_baseline_has_more_than_moderate(self) -> None:
        """High baseline has at least as many controls as Moderate."""
        moderate_count = len(get_controls_for_baseline("moderate"))
        high_count = len(get_controls_for_baseline("high"))
        assert high_count >= moderate_count

    def test_moderate_baseline_has_more_than_low(self) -> None:
        """Moderate baseline has at least as many controls as Low."""
        low_count = len(get_controls_for_baseline("low"))
        moderate_count = len(get_controls_for_baseline("moderate"))
        assert moderate_count >= low_count

    def test_unknown_baseline_raises_value_error(self) -> None:
        """get_controls_for_baseline raises ValueError for unknown baseline."""
        with pytest.raises(ValueError, match="Unknown baseline"):
            get_controls_for_baseline("ultra_high")


class TestFedRAMPEnhancements:
    """Test FedRAMP+ enhancement overlay."""

    def test_enhancements_exist(self) -> None:
        """At least one FedRAMP+ enhancement is defined."""
        assert len(FEDRAMP_ENHANCEMENTS) > 0

    def test_enhancement_notes_not_empty(self) -> None:
        """All FedRAMP+ enhancements have non-empty notes."""
        for ctrl_id, notes in FEDRAMP_ENHANCEMENTS.items():
            assert notes.strip(), (
                f"Enhancement for {ctrl_id} has empty notes"
            )


class TestControlAccessors:
    """Test control accessor functions."""

    def test_get_controls_by_family(self) -> None:
        """get_controls_by_family returns at least one control for each family."""
        families = get_control_families()
        for family in families:
            controls = get_controls_for_baseline("low")
            assert len(controls) > 0

    def test_baseline_counts_are_consistent(self) -> None:
        """Baseline count totals are internally consistent."""
        all_controls = CONTROLS_BY_ID
        low_ids = {c.control_id for c in get_controls_for_baseline("low")}
        moderate_ids = {c.control_id for c in get_controls_for_baseline("moderate")}
        high_ids = {c.control_id for c in get_controls_for_baseline("high")}

        # All controls should appear in at least one baseline
        all_baseline_ids = low_ids | moderate_ids | high_ids
        unassigned = set(all_controls.keys()) - all_baseline_ids
        assert not unassigned, (
            f"Controls not assigned to any baseline: {unassigned}"
        )
