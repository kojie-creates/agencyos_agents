"""Process-local check registry — WQ-UNI-3118.

``CheckRegistry`` holds all registered :class:`Check` instances and is the
sole source of truth the observer iterates.  Daemon-agnostic — the observer
consumes whatever the registry holds, regardless of in-process or daemon mode.

IP boundary: stdlib only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check


class CheckRegistry:
    """Process-local check registry.

    Thread-safe for concurrent ``register`` / ``all`` access under the
    assumption that registration happens during startup (single-threaded)
    and iteration happens during observation (possibly multi-threaded
    in the Jester cohort driver).
    """

    def __init__(self) -> None:
        self._checks: dict[str, Check] = {}

    def register(self, check: Check) -> None:
        """Register *check*. Replaces any existing check with the same name."""
        self._checks[check.name] = check

    def unregister(self, name: str) -> None:
        """Remove a check by *name*. Idempotent (no-op if missing)."""
        self._checks.pop(name, None)

    def all(self) -> tuple[Check, ...]:
        """Return all registered checks in registration order."""
        return tuple(self._checks.values())

    def by_category(self, category: str) -> tuple[Check, ...]:
        """Return all checks whose ``category`` matches *category*."""
        return tuple(c for c in self._checks.values() if c.category == category)

    @property
    def count(self) -> int:
        """Return the number of registered checks."""
        return len(self._checks)


def default_registry() -> CheckRegistry:
    """Return a new :class:`CheckRegistry` pre-populated with all built-in checks.

    Convenience for callers that want the full set without manually calling
    :func:`register_builtins`.
    """
    from src.protocols.runtime.witness.checks import register_builtins

    reg = CheckRegistry()
    register_builtins(reg)
    return reg


__all__ = [
    "CheckRegistry",
    "default_registry",
]
