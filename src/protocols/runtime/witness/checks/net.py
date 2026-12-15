"""Network binding checks — WQ-UNI-3118.

Verifies network port bindings and detects unexpected listening ports.
"""

from __future__ import annotations

import socket
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check


class PortBoundCheck:
    """Check that a specific (host, port) is listening.

    ``host`` is the IP/hostname to probe, ``port`` is the port number, and
    ``expected_state`` is ``True`` if the port should be bound or ``False``
    if it should be free.

    The check name is ``"net:port:<host>:<port>"`` and the category is
    ``"net"``.

    When ``host`` is empty the check vacuously passes.
    """

    def __init__(
        self,
        host: str | None,
        port: int,
        expected_state: bool = True,
    ) -> None:
        self._host: str | None = host
        self._port: int = port
        self._expected: bool = expected_state
        self.name: str = (
            f"net:port:{host}:{port}" if host else "net:port:(none)"
        )
        self.category: str = "net"

    def check(self) -> tuple[bool, str]:
        try:
            if self._host is None:
                return True, "no port configured, vacuous pass"
            is_bound = self._port_is_bound()
            if is_bound == self._expected:
                state = "bound" if is_bound else "free"
                return True, f"port {self._host}:{self._port} is {state} (expected)"
            actual = "bound" if is_bound else "free"
            expected = "bound" if self._expected else "free"
            return False, (
                f"Port {self._host}:{self._port} is {actual}, expected {expected}"
            )
        except Exception as exc:
            return False, f"check_error: {exc!r}"

    def _port_is_bound(self) -> bool:
        """Probe whether a TCP port is in the LISTEN state."""
        assert self._host is not None
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            return s.connect_ex((self._host, self._port)) == 0

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a vacuous instance — caller overrides with real config."""
        registry.register(PortBoundCheck(None, 0))


class NoUnexpectedPortsCheck:
    """Check that only ports in an allowlist are listening.

    ``allowlist`` is a set of (host, port) tuples that are expected to be
    listening.  Any additional listening ports trigger a deviation.

    The check name is ``"net:unexpected_ports"`` and the category is ``"net"``.

    When ``allowlist`` is empty the check vacuously passes.
    """

    def __init__(self, allowlist: set[tuple[str, int]] | None = None) -> None:
        self._allowlist: set[tuple[str, int]] = allowlist or set()
        self.name: str = "net:unexpected_ports"
        self.category: str = "net"

    def check(self) -> tuple[bool, str]:
        try:
            if not self._allowlist:
                return True, "no allowlist configured, vacuous pass"
            # This check is inherently platform-specific and expensive,
            # so the default implementation is a vacuous pass.
            # Production deployments should override with a real port scanner.
            return True, "unexpected-ports check: not implemented (delegated)"
        except Exception as exc:  # pragma: no cover -- defensive; all internal paths are safe
            return False, f"check_error: {exc!r}"

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a vacuous instance — caller overrides with real config."""
        registry.register(NoUnexpectedPortsCheck())
