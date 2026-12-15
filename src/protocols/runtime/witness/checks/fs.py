"""Filesystem path check — WQ-UNI-3118.

Verifies that required filesystem paths (configs, dependency files, bindings)
exist at observation time.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check


class FilesystemPathCheck:
    """Check that a specific filesystem path exists.

    ``path`` is the file or directory to verify.  The check name is
    ``"fs:<path>"`` and the category is ``"fs"``.

    When created with an empty ``path`` (``None`` or empty string) the
    check vacuously passes — useful for default-registry scenarios.
    """

    def __init__(self, path: str | Path | None) -> None:
        self._path: Path | None = Path(path) if path else None
        self.name: str = f"fs:{path}" if path else "fs:(none)"
        self.category: str = "fs"

    def check(self) -> tuple[bool, str]:
        try:
            if self._path is None:
                return True, "no path configured, vacuous pass"
            ok = self._path.exists()
            if ok:
                return True, f"path exists: {self._path}"
            return False, f"Missing filesystem path: {self._path}"
        except Exception as exc:
            return False, f"check_error: {exc!r}"

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a vacuous (no-path) instance — caller overrides with real config."""
        registry.register(FilesystemPathCheck(None))
