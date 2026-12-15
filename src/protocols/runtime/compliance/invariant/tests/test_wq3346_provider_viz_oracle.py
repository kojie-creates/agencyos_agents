"""Tests for Provider Visibility Claim Binding — WQ-UNI-3346."""
from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.invariant.provider_viz_oracle import (
    ProviderMode,
    ProviderVisibilityOracle,
    ProviderVisibilitySnapshot,
    check_provider,
    validate_visibility_claim,
)


class TestProviderMode:
    """ProviderMode enum tests."""

    def test_restricted_modes_contains_degraded(self):
        assert "degraded" in ProviderMode.restricted_modes()

    def test_restricted_modes_contains_removed(self):
        assert "removed" in ProviderMode.restricted_modes()

    def test_restricted_modes_contains_limited(self):
        assert "limited" in ProviderMode.restricted_modes()

    def test_restricted_modes_contains_unknown(self):
        assert "unknown" in ProviderMode.restricted_modes()

    def test_restricted_modes_not_contain_active(self):
        assert "active" not in ProviderMode.restricted_modes()


class TestProviderVisibilitySnapshot:
    """ProviderVisibilitySnapshot unit tests."""

    def test_to_dict_includes_all_fields(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="anthropic",
            vendor="anthropic",
            product="claude-desktop",
            mode=ProviderMode.active,
            visibility_ceiling="partial",
            blind_spots=("model_internal_state",),
            attestation_method="transport",
            last_verified="2026-05-12T00:00:00Z",
        )
        d = snapshot.to_dict()
        assert d["provider_id"] == "anthropic"
        assert d["mode"] == "active"
        assert d["blind_spots"] == ["model_internal_state"]
        assert d["visibility_ceiling"] == "partial"

    def test_active_underwrites_governance(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.active,
            visibility_ceiling="full",
        )
        assert snapshot.can_underwrite_governance is True

    def test_removed_cannot_underwrite(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.removed,
        )
        assert snapshot.can_underwrite_governance is False

    def test_degraded_cannot_underwrite(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.degraded,
        )
        assert snapshot.can_underwrite_governance is False

    def test_limited_cannot_underwrite(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.limited,
        )
        assert snapshot.can_underwrite_governance is False


class TestProviderVisibilityOracle:
    """ProviderVisibilityOracle unit tests."""

    def setup_method(self):
        self.oracle = ProviderVisibilityOracle()

    def test_active_provider_passes_check(self):
        snapshot = self.oracle.check_provider(
            "anthropic",
            provider_config={"vendor": "anthropic", "product": "claude-desktop"},
            provider_state={"mode": "active"},
        )
        assert snapshot.mode == ProviderMode.active
        assert snapshot.vendor == "anthropic"

    def test_removed_provider_flagged(self):
        snapshot = self.oracle.check_provider(
            "openai",
            provider_config={"vendor": "openai"},
            provider_state={"mode": "removed"},
        )
        assert snapshot.mode == ProviderMode.removed
        assert snapshot.visibility_ceiling == "none"

    def test_degraded_provider_noted(self):
        snapshot = self.oracle.check_provider(
            "grok",
            provider_config={"vendor": "xai"},
            provider_state={"mode": "degraded"},
        )
        assert snapshot.mode == ProviderMode.degraded

    def test_limited_scope_provider_noted(self):
        snapshot = self.oracle.check_provider(
            "local-model",
            provider_config={"vendor": "ollama", "attestation_method": "none"},
            provider_state={"mode": "limited"},
        )
        assert snapshot.mode == ProviderMode.limited
        assert snapshot.visibility_ceiling == "partial"

    def test_unknown_mode_falls_back(self):
        snapshot = self.oracle.check_provider(
            "unknown-provider",
            provider_config={},
            provider_state={},
        )
        assert snapshot.mode == ProviderMode.unknown

    def test_blind_spots_from_config(self):
        snapshot = self.oracle.check_provider(
            "test",
            provider_config={
                "vendor": "test",
                "blind_spots": ["model_internal_state", "tool_call_coverage"],
            },
            provider_state={"mode": "active"},
        )
        assert "model_internal_state" in snapshot.blind_spots

    def test_opaque_provider_advisory_only(self):
        snapshot = self.oracle.check_provider(
            "opaque",
            provider_config={"vendor": "opaque", "attestation_method": "none"},
            provider_state={"mode": "active"},
        )
        assert snapshot.visibility_ceiling == "advisory_only"

    def test_signed_manifest_without_blind_spots_full(self):
        snapshot = self.oracle.check_provider(
            "attested",
            provider_config={"vendor": "a", "attestation_method": "signed_manifest"},
            provider_state={"mode": "active"},
        )
        assert snapshot.visibility_ceiling == "full"

    def test_signed_manifest_with_blind_spots_partial(self):
        snapshot = self.oracle.check_provider(
            "attested-limited",
            provider_config={
                "vendor": "a",
                "attestation_method": "signed_manifest",
                "blind_spots": ["tool_call_coverage"],
            },
            provider_state={"mode": "active"},
        )
        assert snapshot.visibility_ceiling == "partial"


class TestValidateVisibilityClaim:
    """Visibility claim validation tests."""

    def setup_method(self):
        self.oracle = ProviderVisibilityOracle()

    def test_active_provider_full_coverage_valid(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.active,
            visibility_ceiling="full",
        )
        violations = self.oracle.validate_visibility_claim(
            "Observed all tool calls", snapshot,
        )
        assert len(violations) == 0

    def test_removed_provider_invalidates_any_claim(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.removed,
        )
        violations = self.oracle.validate_visibility_claim(
            "Observed some activity", snapshot,
        )
        assert len(violations) >= 1
        assert "removed" in violations[0]

    def test_degraded_provider_blocks_full_coverage(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.degraded,
            visibility_ceiling="advisory_only",
        )
        violations = self.oracle.validate_visibility_claim(
            "Full coverage for all tool calls", snapshot,
        )
        assert len(violations) >= 1
        assert any("degraded" in v for v in violations)

    def test_limited_provider_blocks_full_coverage(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.limited,
            visibility_ceiling="partial",
        )
        violations = self.oracle.validate_visibility_claim(
            "Complete coverage of all actions", snapshot,
        )
        assert len(violations) >= 1
        assert any("limited" in v for v in violations)

    def test_blind_spots_block_complete_claim(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.active,
            visibility_ceiling="partial",
            blind_spots=("tool_call_coverage",),
        )
        violations = self.oracle.validate_visibility_claim(
            "Complete visibility of all activity", snapshot,
        )
        assert len(violations) >= 1
        assert any("blind spot" in v for v in violations)

    def test_unknown_state_blocks_claims(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.unknown,
        )
        violations = self.oracle.validate_visibility_claim(
            "Observed some activity", snapshot,
        )
        assert len(violations) >= 1
        assert "unknown" in violations[0]

    def test_advisory_only_blocks_enforcement_claim(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.active,
            visibility_ceiling="advisory_only",
        )
        violations = self.oracle.validate_visibility_claim(
            "All tool calls enforced", snapshot,
        )
        assert len(violations) >= 1
        assert any("advisory" in v for v in violations)

    def test_degraded_does_not_block_observed_claim(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.degraded,
            visibility_ceiling="advisory_only",
        )
        violations = self.oracle.validate_visibility_claim(
            "Observed tool call boundary", snapshot,
        )
        assert len(violations) == 0

    def test_active_no_blind_spots_valid(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.active,
            visibility_ceiling="full",
            blind_spots=(),
        )
        violations = self.oracle.validate_visibility_claim(
            "Full governance coverage for all actions", snapshot,
        )
        assert len(violations) == 0


class TestModuleConvenience:
    """Module-level convenience function tests."""

    def test_check_provider_convenience(self):
        snapshot = check_provider(
            "test",
            provider_config={"vendor": "test"},
            provider_state={"mode": "active"},
        )
        assert isinstance(snapshot, ProviderVisibilitySnapshot)
        assert snapshot.mode == ProviderMode.active

    def test_validate_visibility_claim_convenience(self):
        snapshot = ProviderVisibilitySnapshot(
            provider_id="a", vendor="a", mode=ProviderMode.removed,
            visibility_ceiling="none",
        )
        violations = validate_visibility_claim("Full coverage", snapshot)
        assert len(violations) >= 1


class TestComputeCeiling:
    """Visibility ceiling computation tests."""

    def test_active_no_attestation_advisory(self):
        ceiling = ProviderVisibilityOracle._compute_ceiling(
            ProviderMode.active, None, (),
        )
        assert ceiling == "advisory_only"

    def test_active_transport_partial(self):
        ceiling = ProviderVisibilityOracle._compute_ceiling(
            ProviderMode.active, "transport", (),
        )
        assert ceiling == "partial"

    def test_active_signed_manifest_full(self):
        ceiling = ProviderVisibilityOracle._compute_ceiling(
            ProviderMode.active, "signed_manifest", (),
        )
        assert ceiling == "full"

    def test_active_signed_manifest_with_blind_spots_partial(self):
        ceiling = ProviderVisibilityOracle._compute_ceiling(
            ProviderMode.active, "signed_manifest", ("tool_call_coverage",),
        )
        assert ceiling == "partial"

    def test_removed_none(self):
        ceiling = ProviderVisibilityOracle._compute_ceiling(
            ProviderMode.removed, None, (),
        )
        assert ceiling == "none"
