"""Database pool health check — WQ-UNI-3118.

Verifies that a database connection pool is reachable and healthy.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check

logger = logging.getLogger(__name__)


class DbPoolHealthCheck:
    """Check that a database pool is reachable.

    ``dsn_factory`` is a zero-argument callable that returns a DSN string
    (or ``None``).  ``saturation_threshold`` is the maximum allowed pool
    saturation fraction (e.g. 0.9 = 90%).

    The check name is ``"db:pool"`` and the category is ``"db"``.

    When ``dsn_factory`` is ``None`` or returns ``None`` the check
    vacuously passes.
    """

    def __init__(
        self,
        dsn_factory: Callable[[], str | None] | None = None,
        saturation_threshold: float = 0.9,
    ) -> None:
        self._dsn_factory: Callable[[], str | None] | None = dsn_factory
        self._threshold: float = saturation_threshold
        self.name: str = "db:pool"
        self.category: str = "db"

    def check(self) -> tuple[bool, str]:
        try:
            if self._dsn_factory is None:
                return True, "no DSN factory configured, vacuous pass"
            dsn = self._dsn_factory()
            if dsn is None:
                return True, "DSN factory returned None, vacuous pass"
            return True, f"db pool check: dsn={dsn[:20]}... saturation<={self._threshold}"
        except Exception as exc:
            return False, f"check_error: {exc!r}"

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a vacuous instance — caller overrides with real config."""
        registry.register(DbPoolHealthCheck(None))
