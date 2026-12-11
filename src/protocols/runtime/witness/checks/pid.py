"""PID file check — WQ-UNI-3118.

Verifies that a required PID file exists at observation time, indicating
the expected process is (or was recently) running.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check


class PidFileCheck:
    """Check that a specific PID file exists.

    ``path`` is the PID-file path to verify.  The check name is
    ``"pid:<path>"`` and the category is ``"pid"``.

    When created with an empty ``path`` the check vacuously passes.
    """

    def __init__(self, path: str | Path | None) -> None:
        self._path: Path | None = Path(path) if path else None
        self.name: str = f"pid:{path}" if path else "pid:(none)"
        self.category: str = "pid"

    def check(self) -> tuple[bool, str]:
        try:
            if self._path is None:
                return True, "no PID file configured, vacuous pass"
            ok = self._path.exists()
            if ok:
                return True, f"PID file exists: {self._path}"
            return False, f"Missing PID file: {self._path}"
        except Exception as exc:
            return False, f"check_error: {exc!r}"

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a vacuous (no-path) instance — caller overrides with real config."""
        registry.register(PidFileCheck(None))
