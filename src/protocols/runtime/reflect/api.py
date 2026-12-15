"""Module-level Reflect facade for agent registration.

WQ-UNI-3124 (3114-B). Thin binder around a default ``AgentRegistry`` instance
so external callers can do::

    from src.protocols.runtime.reflect import api as Reflect
    Reflect.register_agent("agent-007")

The default registry is bound once at runtime startup by
``runtime.entry.runtime_entrypoint_wired``. Tests bind their own per-test
registry to keep state isolated. Calls before binding raise — silent no-ops
mask misconfiguration.
"""

from __future__ import annotations

from src.protocols.runtime.reflect.agent_registry import AgentRegistry

_default_registry: AgentRegistry | None = None


class ReflectAPIError(RuntimeError):
    """Raised when the Reflect facade is used before a registry is bound."""


def bind_default_registry(registry: AgentRegistry) -> None:
    """Bind (or replace) the default registry used by module-level helpers."""
    global _default_registry
    _default_registry = registry


def get_default_registry() -> AgentRegistry:
    """Return the bound default registry; raise if unbound."""
    if _default_registry is None:
        raise ReflectAPIError(
            "Reflect facade used before bind_default_registry(); "
            "the runtime entrypoint must bind a registry at startup."
        )
    return _default_registry


def register_agent(agent_id: str) -> bool:
    """Register *agent_id* with the bound default registry."""
    return get_default_registry().register(agent_id)


def unregister_agent(agent_id: str) -> bool:
    """Unregister *agent_id* from the bound default registry."""
    return get_default_registry().unregister(agent_id)


def reset_default_registry() -> None:
    """Test-only helper: clear the bound default registry."""
    global _default_registry
    _default_registry = None
