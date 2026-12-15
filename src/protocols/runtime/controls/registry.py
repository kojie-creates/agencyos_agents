"""
WQ-UNI-002 — Unified Control Layer.

ControlRegistry — stores governance controls and provides lookup by id or
framework reference. Constructor injection only. No module-level singletons.
"""

from __future__ import annotations

import threading
from typing import Dict, List

from src.protocols.runtime.controls.schema import Control


class ControlNotFoundError(Exception):
    """Raised when a control_id is not found in the registry."""


class DuplicateControlError(Exception):
    """Raised when registering a control_id that is already registered."""


class ControlRegistry:
    """
    Registry of governance controls.

    Provides:
      - register(control): add a new control (raises if control_id exists).
      - get(control_id): retrieve a control by id.
      - list_by_framework(framework_id): return all controls that reference
        the given framework_id in their framework_refs list.

    Thread-safe.
    """

    def __init__(self) -> None:
        self._controls: Dict[str, Control] = {}
        self._lock = threading.Lock()

    def register(self, control: Control) -> None:
        """
        Register a governance control.

        Raises DuplicateControlError if a control with the same control_id
        is already registered.
        """
        with self._lock:
            if control.control_id in self._controls:
                raise DuplicateControlError(
                    f"Control '{control.control_id}' is already registered."
                )
            self._controls[control.control_id] = control

    def get(self, control_id: str) -> Control:
        """
        Return the Control with the given control_id.

        Raises ControlNotFoundError if not found.
        """
        with self._lock:
            control = self._controls.get(control_id)
        if control is None:
            raise ControlNotFoundError(
                f"No control registered with id '{control_id}'."
            )
        return control

    def list_by_framework(self, framework_id: str) -> List[Control]:
        """
        Return all controls whose framework_refs contain framework_id.

        Returns an empty list if no controls match.
        """
        with self._lock:
            return [
                c for c in self._controls.values()
                if framework_id in c.framework_refs
            ]
