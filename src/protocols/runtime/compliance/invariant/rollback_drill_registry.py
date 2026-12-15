"""
Rollback Drill Registry
=======================
WQ-UNI-285 — Graduation gate: shadow → enforce requires a rollback drill artifact.

A RollbackDrillArtifact records that an operator executed a rollback drill for a
specific control and recorded the outcome.  The RollbackDrillRegistry stores those
artifacts and answers has_drill(control_id) queries used by the graduation gate.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Literal


@dataclass
class RollbackDrillArtifact:
    """Evidence that a rollback drill was executed for a control."""

    control_id: str
    drilled_at: str          # ISO 8601 timestamp
    outcome: Literal["pass", "fail"]
    operator: str


class RollbackDrillRegistry:
    """Thread-safe store of rollback drill artifacts."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._artifacts: dict[str, list[RollbackDrillArtifact]] = {}

    def register(self, artifact: RollbackDrillArtifact) -> None:
        """Record a rollback drill artifact for the given control."""
        with self._lock:
            self._artifacts.setdefault(artifact.control_id, []).append(artifact)

    def has_drill(self, control_id: str) -> bool:
        """Return True if at least one drill artifact exists for control_id."""
        with self._lock:
            return bool(self._artifacts.get(control_id))
