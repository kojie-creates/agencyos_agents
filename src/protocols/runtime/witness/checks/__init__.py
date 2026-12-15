"""Pluggable Witness check protocol — WQ-UNI-3118.

Defines the ``Check`` :class:`Protocol` that all Witness checks conform to.
Every check module in this package exports one or more ``Check``-conforming
classes.

IP boundary: stdlib only + ``runtime.substrate.schema``. No Niti / EVF coupling.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from src.protocols.runtime.witness.checks.registry import CheckRegistry, default_registry


@runtime_checkable
class Check(Protocol):
    """A single Witness check.

    ``name`` is a stable identifier — written to the ``checks`` tuple AND
    used as the drift-detection key (WQ-UNI-3119). MUST NOT change once
    shipped.

    ``category`` is a namespace prefix: ``"fs"`` | ``"env"`` | ``"pid"`` |
    ``"net"`` | ``"db"`` | ``"http"`` | ``"kernel"`` | ``"tls"`` | ``<custom>``.
    """

    name: str
    category: str

    def check(self) -> tuple[bool, str]:
        """Run this check against current system state.

        Returns ``(passed, detail)``.

        * ``passed=True``  — the check observed the expected state. ``detail``
          is a short one-line summary safe to log.
        * ``passed=False`` — the check observed a deviation. ``detail`` is the
          reason string that the observer will surface in
          ``WitnessObservation.reasons``.

        MUST NOT raise. Internal exceptions MUST be caught and returned as
        ``(False, f"check_error: {exc!r}")``.

        MUST be deterministic w.r.t. the system state at call time.

        MUST complete within the bandwidth budget for SUB_SECOND class
        (target <10 ms p95 per check; absolute cap 100 ms).
        """


def register_builtins(registry: CheckRegistry) -> None:
    """Register all built-in check modules into *registry*.

    This is the single place a new built-in check module is wired in.
    Add one line per new module; no other edits required.
    """
    from src.protocols.runtime.witness.checks.fs import FilesystemPathCheck
    from src.protocols.runtime.witness.checks.env import EnvVarCheck
    from src.protocols.runtime.witness.checks.pid import PidFileCheck
    from src.protocols.runtime.witness.checks.net import PortBoundCheck, NoUnexpectedPortsCheck
    from src.protocols.runtime.witness.checks.db import DbPoolHealthCheck
    from src.protocols.runtime.witness.checks.http import DependencyHttpCheck
    from src.protocols.runtime.witness.checks.kernel import (
        CgroupLimitCheck,
        CpuUsageCheck,
        FileDescriptorCheck,
        MemoryUsageCheck,
    )
    from src.protocols.runtime.witness.checks.tls import TlsExpiryCheck

    # Each module also exports a ``register_with(registry)`` function so
    # callers can register specific subsets.  ``register_builtins`` calls
    # each for completeness.
    for mod_fn in (
        FilesystemPathCheck.register_with,
        EnvVarCheck.register_with,
        PidFileCheck.register_with,
        PortBoundCheck.register_with,
        NoUnexpectedPortsCheck.register_with,
        DbPoolHealthCheck.register_with,
        DependencyHttpCheck.register_with,
        MemoryUsageCheck.register_with,
        CpuUsageCheck.register_with,
        FileDescriptorCheck.register_with,
        CgroupLimitCheck.register_with,
        TlsExpiryCheck.register_with,
    ):
        mod_fn(registry)


__all__ = [
    "Check",
    "CheckRegistry",
    "default_registry",
    "register_builtins",
]
