"""Dependency HTTP check — WQ-UNI-3118.

Verifies that an external HTTP dependency is reachable and returns the
expected status code.
"""

from __future__ import annotations

import logging
import urllib.request
import urllib.error
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check

logger = logging.getLogger(__name__)


class DependencyHttpCheck:
    """Check that an HTTP endpoint is reachable and returns the expected status.

    ``url`` is the URL to probe, ``expected_status`` is the expected HTTP
    status code (default 200), and ``timeout_ms`` is the request timeout in
    milliseconds.

    The check name is ``"http:<url>"`` and the category is ``"http"``.

    When ``url`` is empty the check vacuously passes.
    """

    def __init__(
        self,
        url: str | None,
        expected_status: int = 200,
        timeout_ms: int = 5000,
    ) -> None:
        self._url: str | None = url
        self._expected: int = expected_status
        self._timeout_s: float = timeout_ms / 1000.0
        self.name: str = f"http:{url}" if url else "http:(none)"
        self.category: str = "http"

    def check(self) -> tuple[bool, str]:
        try:
            if self._url is None:
                return True, "no URL configured, vacuous pass"
            req = urllib.request.Request(self._url, method="HEAD")
            with urllib.request.urlopen(req, timeout=self._timeout_s) as resp:
                actual = resp.status
            if actual == self._expected:
                return True, f"HTTP {self._url} returned {actual}"
            return False, (
                f"HTTP {self._url} returned {actual}, expected {self._expected}"
            )
        except urllib.error.HTTPError as exc:
            actual = exc.code
            if actual == self._expected:
                return True, f"HTTP {self._url} returned {actual} (via exc)"
            return False, (
                f"HTTP {self._url} returned {actual} (error), expected {self._expected}"
            )
        except Exception as exc:
            return False, f"check_error: {exc!r}"

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a vacuous instance — caller overrides with real config."""
        registry.register(DependencyHttpCheck(None))
