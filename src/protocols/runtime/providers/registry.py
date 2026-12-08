from __future__ import annotations

"""
InnerLight provider registry.

Single source of truth for:
  - known providers
  - adapter string per provider
  - capability tier classification
  - capability surface per provider
  - fallback/default behavior

Tier values (context — do not vary):
  "implemented"    — full host shim present; provider is runtime-ready
  "partial"        — host shim exists but capability surface is incomplete
  "registry_only"  — registered for future use; no runtime shim

Classification is evidence-based: matches actual host_shims/ directory structure.
Do not reclassify a provider without updating the corresponding shim.

Design intent:
  - Adding a new provider = one change here, nothing else breaks
  - Returns a structured ProviderRecord so downstream phases extend without registry redesign
  - tier and capabilities fields enable WQ-011 capability gating in selection policy
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProviderRecord:
    """
    Structured record for a single provider entry.

    Frozen so records are safe to cache and pass around.

    Fields:
      provider:     context provider name, lowercase (e.g. "gpt", "claude")
      adapter:      adapter string used in runtime state (e.g. "generic+gpt")
      tier:         readiness tier — "implemented", "partial", or "registry_only"
      capabilities: frozenset of named capability strings present for this provider
    """

    provider: str
    adapter: str
    tier: str = "registry_only"
    capabilities: frozenset[str] = field(default_factory=frozenset)


# ---------------------------------------------------------------------------
# Known providers
# ---------------------------------------------------------------------------
# Add new providers here only. Nothing else needs to change.
# Keys are lowercase context provider names matching INNERLIGHT_HOST values.
#
# Tier and capability classification is evidence-based.
# Source of truth: runtime/host_shims/<provider>/ directory contents.
# Update classification only when the corresponding shim changes.

_REGISTRY: dict[str, ProviderRecord] = {
    # --- Tier: implemented ---
    # Full host shim: wrapper + artifact_handoff + kernel_state + runtime_append
    "claude": ProviderRecord(
        provider="claude",
        adapter="generic+claude",
        tier="implemented",
        capabilities=frozenset(
            {
                "host_wrapper",
                "artifact_handoff",
                "kernel_state",
                "runtime_append",
            }
        ),
    ),
    # Full host shim: wrapper + artifact_handoff + kernel_state + validation_sweep
    "gpt": ProviderRecord(
        provider="gpt",
        adapter="generic+gpt",
        tier="implemented",
        capabilities=frozenset(
            {
                "host_wrapper",
                "artifact_handoff",
                "kernel_state",
                "runtime_append",
                "validation_sweep",
            }
        ),
    ),
    # --- Tier: partial ---
    # Partial shim: wrapper + response_guard only; no artifact_handoff or kernel_state
    "grok": ProviderRecord(
        provider="grok",
        adapter="generic+grok",
        tier="partial",
        capabilities=frozenset(
            {
                "host_wrapper",
                "response_guard",
            }
        ),
    ),
    # --- Tier: partial ---
    # Partial shim: host_wrapper + response_guard; no artifact_handoff or kernel_state
    "gemini": ProviderRecord(
        provider="gemini",
        adapter="generic+gemini",
        tier="partial",
        capabilities=frozenset(
            {
                "host_wrapper",
                "response_guard",
            }
        ),
    ),
    # --- Tier: partial ---
    # Partial shim: host_wrapper + response_guard; sovereign/local provider
    "llama": ProviderRecord(
        provider="llama",
        adapter="generic+llama",
        tier="partial",
        capabilities=frozenset(
            {
                "host_wrapper",
                "response_guard",
            }
        ),
    ),
    # --- Tier: registry_only ---
    # Registered for future use; no host shim present
    "copilot": ProviderRecord(
        provider="copilot",
        adapter="generic+copilot",
        tier="registry_only",
        capabilities=frozenset(),
    ),
    "deepseek": ProviderRecord(
        provider="deepseek",
        adapter="generic+deepseek",
        tier="registry_only",
        capabilities=frozenset(),
    ),
}

# Fallback record — used when provider is unknown or unspecified.
# Never raises, never returns None.
_FALLBACK = ProviderRecord(
    provider="host_unspecified",
    adapter="generic+host",
    tier="registry_only",
    capabilities=frozenset(),
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def lookup(provider: str) -> ProviderRecord:
    """
    Return the ProviderRecord for a given provider name.

    Normalises input to lowercase and strips whitespace.
    Returns the fallback record for unknown or empty providers.
    """
    key = str(provider or "").strip().lower()
    return _REGISTRY.get(key, _FALLBACK)


def adapter_for(provider: str) -> str:
    """
    Convenience accessor — returns just the adapter string.

    Replaces the inline hardcoded mapping in _runtime_adapter_for_host().
    """
    return lookup(provider).adapter


def known_providers() -> list[str]:
    """Return sorted list of known provider names."""
    return sorted(_REGISTRY.keys())


def tier_for(provider: str) -> str:
    """
    Return the capability tier for a given provider.

    Values: "implemented", "partial", "registry_only"
    Returns "registry_only" for unknown or unspecified providers.
    """
    return lookup(provider).tier


def capabilities_for(provider: str) -> frozenset[str]:
    """
    Return the capability surface for a given provider.

    Returns the frozenset of named capability strings declared for the provider.
    Returns an empty frozenset for unknown or unspecified providers.
    """
    return lookup(provider).capabilities


def providers_by_tier(tier: str) -> list[str]:
    """
    Return a sorted list of provider names matching the given tier.

    tier must be one of: "implemented", "partial", "registry_only"
    Returns an empty list if no providers match.
    """
    return sorted(name for name, record in _REGISTRY.items() if record.tier == tier)
