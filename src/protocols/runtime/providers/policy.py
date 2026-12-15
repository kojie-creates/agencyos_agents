from __future__ import annotations

"""
InnerLight provider selection policy.

Single source of truth for:
  - which turn classes require model invocation
  - which provider is preferred for a given turn class
  - the fallback chain when policy has no preference
  - which capabilities a turn class requires from the selected provider

Fallback chain (explicit, never magic):
  turn_class policy → deployment default (MODEL_HOST) → registry fallback

Capability gating (WQ-011):
  SelectionPolicy.required_capabilities declares the capability surface a
  provider must support for this turn class. The routing layer calls
  capability_gate.check_all_capabilities(provider, required_capabilities)
  before dispatching. Empty frozenset means no capability requirement.

Design intent:
  - Declarative: one file, no hidden branching in handlers
  - preferred_provider=None honestly means "defer to deployment default"
  - Adding a new turn class rule = one change here, nothing else breaks
  - 5c will use this to derive model_host as output, not input
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SelectionPolicy:
    """
    Policy record for a single turn class.

    model_required:
        True  — this turn class needs a model call to produce a response.
        False — this turn class can be handled without model invocation
                (commands execute deterministically; OS-aware turns inject
                context but the handler decides whether to call the model).

    preferred_provider:
        str  — prefer this provider when available (must be a known registry key).
        None — no preference; defer to deployment default (MODEL_HOST env var).

    required_capabilities:
        frozenset of capability strings the resolved provider must declare.
        Empty frozenset means no capability requirement for this turn class.
        The routing layer gates against this before dispatching — see
        capability_gate.check_all_capabilities().

    Frozen so records are safe to cache and pass around.
    Designed to extend cleanly for Phase 5c (cost, latency, capability fields).
    """

    turn_class: str
    model_required: bool
    preferred_provider: str | None  # None = defer to deployment default
    required_capabilities: frozenset[str] = field(default_factory=frozenset)


# ---------------------------------------------------------------------------
# Selection policy table
# ---------------------------------------------------------------------------
# Keys are turn_class values from conversation_mediator.py.
# Add new rules here only. Nothing else needs to change.

_POLICY: dict[str, SelectionPolicy] = {
    # Commands execute deterministically through the runtime.
    # No model invocation required or desired.
    "command": SelectionPolicy(
        turn_class="command",
        model_required=False,
        preferred_provider=None,
    ),
    # System queries inject live OS context before the handler.
    # Model is not strictly required — handler decides — but if a model
    # call does occur, prefer no specific provider (defer to deployment).
    "system_query": SelectionPolicy(
        turn_class="system_query",
        model_required=False,
        preferred_provider=None,
    ),
    # Command followup turns inject last-command context before the handler.
    # Same pattern as system_query — model not strictly required.
    "command_followup": SelectionPolicy(
        turn_class="command_followup",
        model_required=False,
        preferred_provider=None,
    ),
    # General conversation always requires model invocation.
    # No specific provider preference — defer to deployment default.
    # Requires host_wrapper capability: general conversation needs a live model
    # adapter (host shim). Providers without host_wrapper cannot handle this turn class.
    # Gate skips for host_unspecified (documented fallback mode, not a capability failure).
    "general_conversation": SelectionPolicy(
        turn_class="general_conversation",
        model_required=True,
        preferred_provider=None,
        required_capabilities=frozenset({"host_wrapper"}),
    ),
}

# Fallback policy — used when turn_class is unknown or unregistered.
# Conservative: assume model is required, no provider preference.
_FALLBACK_POLICY = SelectionPolicy(
    turn_class="unknown",
    model_required=True,
    preferred_provider=None,
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_policy(turn_class: str) -> SelectionPolicy:
    """
    Return the SelectionPolicy for a given turn class.

    Normalises input. Returns fallback policy for unknown turn classes —
    never raises, never returns None.
    """
    key = str(turn_class or "").strip().lower()
    return _POLICY.get(key, _FALLBACK_POLICY)


def model_required_for(turn_class: str) -> bool:
    """Convenience accessor — returns whether this turn class needs a model call."""
    return get_policy(turn_class).model_required


def preferred_provider_for(turn_class: str) -> str | None:
    """
    Convenience accessor — returns the preferred provider for this turn class.

    Returns None when policy defers to deployment default.
    Callers must handle None explicitly — do not treat it as 'no provider'.
    """
    return get_policy(turn_class).preferred_provider


def resolve_provider(turn_class: str, deployment_default: str) -> str:
    """
    Full resolution: policy preference → deployment default → 'host_unspecified'.

    This is the context fallback chain. Use this when you need a concrete
    provider string rather than an optional.

    Args:
        turn_class:         The classified turn type.
        deployment_default: MODEL_HOST value from the ingress server.

    Returns:
        A concrete provider string, never None or empty.
    """
    preferred = preferred_provider_for(turn_class)
    if preferred:
        return preferred
    if deployment_default and deployment_default.strip():
        return deployment_default.strip().lower()
    return "host_unspecified"


def required_capabilities_for(turn_class: str) -> frozenset[str]:
    """
    Return the required capability set for a given turn class.

    Returns an empty frozenset when the turn class has no capability requirement
    or is unknown. The routing layer passes this to capability_gate.check_all_capabilities()
    before dispatching to a provider.
    """
    return get_policy(turn_class).required_capabilities


def known_turn_classes() -> list[str]:
    """Return sorted list of registered turn classes."""
    return sorted(_POLICY.keys())
