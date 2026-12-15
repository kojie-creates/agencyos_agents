from __future__ import annotations

"""
InnerLight provider capability gate.

Enforces provider capability boundaries at routing time.
Prevents providers from receiving work they cannot support.

Design intent:
  - Stateless: every call is fully independent
  - Explicit: rejection carries structured reason, never silent
  - Evidence-based: gates against declared capability surface in registry.py
  - Additive: does not replace selection policy; called by the routing layer
    when a capability requirement must be satisfied before dispatch

Gate logic (in order):
  1. registry_only tier → block (no runtime shim present)
  2. required capability absent from provider capability surface → block
  3. all requirements met → allow

Usage:
  from src.protocols.runtime.providers.capability_gate import CapabilityGate

  gate = CapabilityGate()
  result = gate.check(provider="grok", required_capability="artifact_handoff")
  if not result.allowed:
      # result.reason carries the explicit rejection string
      raise RuntimeError(result.reason)

Batch check (all capabilities must be present):
  result = gate.check_all(provider="claude", required_capabilities={"artifact_handoff", "kernel_state"})
"""

from dataclasses import dataclass, field

from . import registry


# ---------------------------------------------------------------------------
# Output type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GatingResult:
    """
    Result of a capability gate check.

    allowed:    True when the provider supports the required capability.
    provider:   The provider that was evaluated.
    capability: The capability that was checked (empty string for batch checks).
    reason:     Empty string when allowed; explicit rejection string when blocked.
    tier:       The provider's tier at evaluation time.
    """
    allowed: bool
    provider: str
    capability: str
    reason: str = ""
    tier: str = ""


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------

class CapabilityGate:
    """
    Enforces provider capability boundaries.

    Stateless. Uses registry.py as the single source of truth for tier
    and capability surface. Does not modify routing state.
    """

    def check(self, provider: str, required_capability: str) -> GatingResult:
        """
        Check whether a provider supports a single required capability.

        Returns a GatingResult. allowed=False carries an explicit reason;
        never returns None, never raises on unknown providers.

        Args:
            provider:             Provider name (registry key).
            required_capability:  Capability string to check.
        """
        tier = registry.tier_for(provider)
        capabilities = registry.capabilities_for(provider)

        # Gate 1: registry_only providers have no runtime shim — block unconditionally.
        if tier == "registry_only":
            return GatingResult(
                allowed=False,
                provider=provider,
                capability=required_capability,
                reason=(
                    f"provider_not_runtime_ready — "
                    f"provider '{provider}' has tier 'registry_only'; "
                    f"no runtime shim is present"
                ),
                tier=tier,
            )

        # Gate 2: capability not in declared surface — block explicitly.
        if required_capability and required_capability not in capabilities:
            return GatingResult(
                allowed=False,
                provider=provider,
                capability=required_capability,
                reason=(
                    f"capability_not_supported — "
                    f"provider '{provider}' (tier: {tier}) does not declare "
                    f"capability '{required_capability}'; "
                    f"declared: {sorted(capabilities)}"
                ),
                tier=tier,
            )

        # All gates passed.
        return GatingResult(
            allowed=True,
            provider=provider,
            capability=required_capability,
            reason="",
            tier=tier,
        )

    def check_all(
        self,
        provider: str,
        required_capabilities: frozenset[str] | set[str],
    ) -> GatingResult:
        """
        Check whether a provider supports ALL required capabilities.

        Returns the first blocking GatingResult encountered, or an allowed
        result if all capabilities are present. Empty required_capabilities
        set is treated as no requirement — returns allowed.

        Args:
            provider:              Provider name (registry key).
            required_capabilities: Set of capability strings, all must be present.
        """
        # Tier check first — applies regardless of capability set.
        tier = registry.tier_for(provider)
        if tier == "registry_only":
            return GatingResult(
                allowed=False,
                provider=provider,
                capability="",
                reason=(
                    f"provider_not_runtime_ready — "
                    f"provider '{provider}' has tier 'registry_only'; "
                    f"no runtime shim is present"
                ),
                tier=tier,
            )

        # Check each required capability; return first failure.
        for cap in sorted(required_capabilities):
            result = self.check(provider, cap)
            if not result.allowed:
                return result

        return GatingResult(
            allowed=True,
            provider=provider,
            capability="",
            reason="",
            tier=tier,
        )


# ---------------------------------------------------------------------------
# Module-level convenience functions
# ---------------------------------------------------------------------------

_GATE = CapabilityGate()


def check_capability(provider: str, required_capability: str) -> GatingResult:
    """
    Module-level convenience: check a single capability against a provider.

    Equivalent to CapabilityGate().check(provider, required_capability).
    """
    return _GATE.check(provider, required_capability)


def check_all_capabilities(
    provider: str,
    required_capabilities: frozenset[str] | set[str],
) -> GatingResult:
    """
    Module-level convenience: check all capabilities against a provider.

    Equivalent to CapabilityGate().check_all(provider, required_capabilities).
    """
    return _GATE.check_all(provider, required_capabilities)


def is_runtime_ready(provider: str) -> bool:
    """
    Return True if the provider has a runtime shim (tier is not registry_only).

    Convenience predicate for routing layers that need a simple boolean gate.
    """
    return registry.tier_for(provider) != "registry_only"
