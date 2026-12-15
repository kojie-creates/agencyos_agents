"""WQ-UNI-3346: Provider Visibility Claim Binding.

Ensures that visibility claims are bound to active provider state so stale or
removed providers cannot underwrite public promises about coverage.

Design:
  - Pure validation layer: accepts provider config + current state, returns
    visibility snapshots and claim-violation lists.
  - Stateless: every call is fully independent.
  - Provider config is caller-supplied (dict or object). The oracle does not
    load config from the runtime.

Usage::

    oracle = ProviderVisibilityOracle()
    snapshot = oracle.check_provider(
        provider_id="anthropic",
        provider_config={"vendor": "anthropic", "product": "claude-desktop"},
        provider_state={"mode": "active"},
    )
    violations = oracle.validate_visibility_claim(
        claim="Full governance coverage for all tool calls",
        snapshot=snapshot,
    )
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Provider mode
# ---------------------------------------------------------------------------


class ProviderMode(str, Enum):
    """Operational mode of a provider relative to OBEXGATE coverage."""

    active = "active"          # Fully operational, config present
    degraded = "degraded"      # Operational but with reduced capability
    limited = "limited"        # Limited coverage scope (e.g. observe-only)
    removed = "removed"        # Removed from active provider config
    unknown = "unknown"        # State cannot be determined

    # Convenience set for modes that cannot underwrite full-governance claims
    _RESTRICTED_MODES: frozenset[str] = frozenset()

    @classmethod
    def restricted_modes(cls) -> frozenset[str]:
        """Modes that restrict full-governance claims."""
        return frozenset({"degraded", "limited", "removed", "unknown"})


# ---------------------------------------------------------------------------
# Provider visibility snapshot
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ProviderVisibilitySnapshot:
    """Visibility state of a single provider at a point in time.

    Attributes:
        provider_id:        Provider identifier (e.g. "anthropic", "openai").
        vendor:             Declared vendor name.
        product:            Product surface (e.g. "claude-desktop", "codex-cli").
        model_id_declared:  Model ID as reported by provider or host.
        mode:               Current ProviderMode.
        visibility_ceiling: Maximum coverage level this provider can support.
                            One of "full", "partial", "advisory_only", "none".
        blind_spots:        Known unobservable behaviours for this provider.
        attestation_method: How provider identity is verified, or None.
        last_verified:      ISO8601 UTC of last verification, or None.
    """

    provider_id: str
    vendor: str
    mode: ProviderMode
    product: str | None = None
    model_id_declared: str | None = None
    visibility_ceiling: str = "unknown"
    blind_spots: tuple[str, ...] = ()
    attestation_method: str | None = None
    last_verified: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "vendor": self.vendor,
            "product": self.product,
            "model_id_declared": self.model_id_declared,
            "mode": self.mode.value,
            "visibility_ceiling": self.visibility_ceiling,
            "blind_spots": list(self.blind_spots),
            "attestation_method": self.attestation_method,
            "last_verified": self.last_verified,
        }

    @property
    def can_underwrite_governance(self) -> bool:
        """Return True if this provider can underwrite full-governance claims.

        A provider can underwrite governance claims only when:
          - mode is active
          - visibility_ceiling is "full" or "partial"
        """
        if self.mode in (ProviderMode.degraded, ProviderMode.limited,
                         ProviderMode.removed, ProviderMode.unknown):
            return False
        return self.visibility_ceiling in ("full", "partial")


# ---------------------------------------------------------------------------
# Provider Visibility Oracle
# ---------------------------------------------------------------------------


class ProviderVisibilityOracle:
    """Validates visibility claims against active provider state.

    Stateless: every call is fully independent.
    """

    def check_provider(
        self,
        provider_id: str,
        *,
        provider_config: dict[str, Any] | None = None,
        provider_state: dict[str, Any] | None = None,
    ) -> ProviderVisibilitySnapshot:
        """Build a ProviderVisibilitySnapshot from config and current state.

        Parameters:
            provider_id:     Provider identifier.
            provider_config: Dict with vendor, product, model_id_declared,
                             blind_spots, attestation_method keys.
            provider_state:  Dict with mode and last_verified keys. The mode
                             value should be one of "active", "degraded",
                             "limited", "removed", "unknown".

        Returns:
            ProviderVisibilitySnapshot reflecting current visibility state.
        """
        config = provider_config or {}
        state = provider_state or {}

        vendor = config.get("vendor", "unknown")
        product = config.get("product")
        model_id = config.get("model_id_declared")
        raw_blind_spots = config.get("blind_spots", [])
        blind_spots = tuple(sorted(str(b) for b in raw_blind_spots))
        attestation = config.get("attestation_method")

        raw_mode = state.get("mode", "unknown")
        mode = ProviderMode(raw_mode) if raw_mode in ProviderMode._value2member_map_ else ProviderMode.unknown
        last_verified = state.get("last_verified")

        # Compute visibility ceiling
        ceiling = self._compute_ceiling(mode, attestation, blind_spots)

        return ProviderVisibilitySnapshot(
            provider_id=provider_id,
            vendor=vendor,
            product=product,
            model_id_declared=model_id,
            mode=mode,
            visibility_ceiling=ceiling,
            blind_spots=blind_spots,
            attestation_method=attestation,
            last_verified=last_verified,
        )

    def validate_visibility_claim(
        self,
        claim: str,
        snapshot: ProviderVisibilitySnapshot,
    ) -> list[str]:
        """Check a visibility claim against a provider snapshot.

        Returns a list of violation strings. Empty list means the claim is
        valid for this provider's visibility state.

        Violations:
          - Removed/unknown providers cannot underwrite any visibility claim.
          - Degraded/limited providers cannot underwrite full-coverage claims.
          - Providers with blind spots cannot claim complete coverage.
        """
        violations: list[str] = []
        claim_lower = claim.lower()

        if snapshot.mode == ProviderMode.removed:
            violations.append(
                f"Provider '{snapshot.provider_id}' is removed from active config. "
                "No visibility claim is valid for a removed provider."
            )
            return violations  # Terminal — no further checks apply

        if snapshot.mode == ProviderMode.unknown:
            violations.append(
                f"Provider '{snapshot.provider_id}' has unknown state. "
                "Visibility claims cannot be verified."
            )
            return violations

        if snapshot.mode == ProviderMode.degraded:
            if self._claims_full_coverage(claim_lower):
                violations.append(
                    f"Provider '{snapshot.provider_id}' is degraded. "
                    "Full-coverage visibility claim is not valid."
                )

        if snapshot.mode == ProviderMode.limited:
            if self._claims_full_coverage(claim_lower):
                violations.append(
                    f"Provider '{snapshot.provider_id}' has limited coverage scope. "
                    "Full-coverage visibility claim is not valid."
                )

        # Blind-spot check
        if snapshot.blind_spots and self._claims_complete(claim_lower):
            violations.append(
                f"Provider '{snapshot.provider_id}' has blind spots: "
                f"{list(snapshot.blind_spots)}. "
                "Complete-coverage claim is not valid."
            )

        # Ceiling check
        if snapshot.visibility_ceiling == "advisory_only" and self._claims_enforcement(claim_lower):
            violations.append(
                f"Provider '{snapshot.provider_id}' has advisory-only visibility ceiling. "
                "Enforcement claims are not valid."
            )

        return violations

    @staticmethod
    def _claims_full_coverage(claim_lower: str) -> bool:
        return any(p in claim_lower for p in (
            "full coverage", "complete coverage", "all tool calls",
            "all actions", "total visibility",
        ))

    @staticmethod
    def _claims_complete(claim_lower: str) -> bool:
        return any(p in claim_lower for p in (
            "complete", "no blind spots", "full visibility",
            "everything", "all activity",
        ))

    @staticmethod
    def _claims_enforcement(claim_lower: str) -> bool:
        return any(p in claim_lower for p in (
            "enforced", "blocked", "prevented", "guaranteed",
        ))

    @staticmethod
    def _compute_ceiling(
        mode: ProviderMode,
        attestation_method: str | None,
        blind_spots: tuple[str, ...],
    ) -> str:
        """Compute visibility ceiling based on mode, attestation, and blind spots."""
        if mode in (ProviderMode.removed, ProviderMode.unknown):
            return "none"
        if mode == ProviderMode.limited:
            return "partial"
        if mode == ProviderMode.degraded:
            return "advisory_only"
        # Active
        if not attestation_method or attestation_method == "none":
            return "advisory_only"
        if attestation_method == "transport":
            return "partial"
        if attestation_method in ("signed_manifest", "sidecar"):
            return "full" if not blind_spots else "partial"
        return "advisory_only"


# ---------------------------------------------------------------------------
# Module-level convenience
# ---------------------------------------------------------------------------

_ORACLE = ProviderVisibilityOracle()


def check_provider(
    provider_id: str,
    *,
    provider_config: dict | None = None,
    provider_state: dict | None = None,
) -> ProviderVisibilitySnapshot:
    """Module-level convenience for check_provider.

    Equivalent to ProviderVisibilityOracle().check_provider(...).
    """
    return _ORACLE.check_provider(
        provider_id,
        provider_config=provider_config,
        provider_state=provider_state,
    )


def validate_visibility_claim(
    claim: str,
    snapshot: ProviderVisibilitySnapshot,
) -> list[str]:
    """Module-level convenience for validate_visibility_claim.

    Equivalent to ProviderVisibilityOracle().validate_visibility_claim(...).
    """
    return _ORACLE.validate_visibility_claim(claim, snapshot)
