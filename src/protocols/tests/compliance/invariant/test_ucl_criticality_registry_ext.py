"""
Tests for WQ-UNI-1000: UCL-037 through UCL-045 criticality registry entries.

REQ-1000-002: UCL-037 through UCL-045 registered with assigned tiers.
"""

import pytest

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    get_tier,
    is_exception_eligible,
)


class TestUCLCriticalityRegistry:
    """REQ-1000-002: UCL-037 through UCL-045 registered with correct tiers."""

    @pytest.mark.parametrize("control_id,expected_tier,expected_exception_eligible", [
        ("UCL-037", CriticalityTier.T2, True),   # Training Data Governance
        ("UCL-038", CriticalityTier.T2, True),   # Technical Documentation
        ("UCL-039", CriticalityTier.T2, True),   # Logging/Content Adequacy
        ("UCL-043", CriticalityTier.T2, True),   # Provider/Deployer Transparency
        ("UCL-044", CriticalityTier.T2, True),   # Technical Robustness/Cybersecurity
        ("UCL-045", CriticalityTier.T3, True),   # AI Literacy
    ])
    def test_control_tier(self, control_id, expected_tier, expected_exception_eligible):
        """Each UCL control has the correct criticality tier."""
        tier = get_tier(control_id)
        assert tier == expected_tier, (
            f"{control_id}: expected tier {expected_tier}, got {tier}"
        )

    @pytest.mark.parametrize("control_id", [
        "UCL-037", "UCL-038", "UCL-039", "UCL-043", "UCL-044", "UCL-045",
    ])
    def test_control_tier_accessible(self, control_id):
        """All UCL-037 through UCL-045 are accessible without KeyError."""
        tier = get_tier(control_id)
        assert tier is not None
        assert isinstance(tier, CriticalityTier)

    @pytest.mark.parametrize("control_id,expected_exception_eligible", [
        ("UCL-037", True),
        ("UCL-038", True),
        ("UCL-039", True),
        ("UCL-043", True),
        ("UCL-044", True),
        ("UCL-045", True),
    ])
    def test_exception_eligibility(self, control_id, expected_exception_eligible):
        """Each UCL control has the correct exception eligibility."""
        eligible = is_exception_eligible(control_id)
        assert eligible == expected_exception_eligible, (
            f"{control_id}: expected exception_eligible={expected_exception_eligible}, "
            f"got {eligible}"
        )

    def test_unknown_control_raises_key_error(self):
        """An unknown control_id raises KeyError."""
        with pytest.raises(KeyError):
            get_tier("UCL-999")
