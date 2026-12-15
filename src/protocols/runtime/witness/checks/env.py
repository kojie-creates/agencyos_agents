"""Environment variable check — WQ-UNI-3118.

Verifies that a required environment variable is set at observation time.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check


class EnvVarCheck:
    """Check that a specific environment variable is set (non-None).

    ``var_name`` is the environment variable name.  The check name is
    ``"env:<var_name>"`` and the category is ``"env"``.

    When created with an empty ``var_name`` the check vacuously passes.
    """

    def __init__(self, var_name: str | None) -> None:
        self._var_name: str | None = var_name
        self.name: str = f"env:{var_name}" if var_name else "env:(none)"
        self.category: str = "env"

    def check(self) -> tuple[bool, str]:
        try:
            if self._var_name is None:
                return True, "no env var configured, vacuous pass"
            ok = os.environ.get(self._var_name) is not None
            if ok:
                return True, f"env var set: {self._var_name}"
            return False, f"Missing env var: {self._var_name}"
        except Exception as exc:
            return False, f"check_error: {exc!r}"

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a vacuous (no-var) instance — caller overrides with real config."""
        registry.register(EnvVarCheck(None))
