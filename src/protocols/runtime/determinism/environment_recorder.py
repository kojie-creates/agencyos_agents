"""
EnvironmentRecorder — WQ-358: Deterministic Execution Guarantees.

Collects execution environment metadata at the time of a workflow run
and returns it as a plain JSON-serialisable dict.  The caller passes
the result as ``extra_metadata`` to ``SnapshotCapturer.capture()`` so
that the resulting ``SystemStateSnapshot.environment_metadata`` field
carries a complete environment record for reproducibility audits.

Design rules:
  - Stateless — no instance fields required.
  - No I/O — reads only sys, platform, and os.environ.
  - git_sha is sourced from os.environ.get("ORIN_GIT_SHA") or
    os.environ.get("GIT_SHA"); None when both are absent.
  - Must not import from src.protocols.runtime.snapshot (no circular dependency).
  - Must not introduce any new event types or stores.
"""

from __future__ import annotations

import os
import platform
import sys
from typing import Optional


class EnvironmentRecorder:
    """
    Stateless utility that captures the current execution environment.

    Usage::

        recorder = EnvironmentRecorder()
        env_meta = recorder.record()
        snapshot = capturer.capture(
            kind=SnapshotKind.decision_point,
            decision_id="dec-001",
            extra_metadata=env_meta,
        )

    The returned dict is JSON-serialisable (all values are strings or None).
    """

    def record(self) -> dict:
        """
        Return a dict describing the current execution environment.

        Keys
        ----
        python_version : str
            Full Python version string, e.g. "3.13.0".
        python_executable : str
            Absolute path to the active Python interpreter.
        platform_system : str
            OS name as returned by ``platform.system()``, e.g. "Linux".
        platform_release : str
            OS release identifier as returned by ``platform.release()``.
        platform_version : str
            Detailed OS version string as returned by ``platform.version()``.
        machine : str
            Hardware machine type as returned by ``platform.machine()``.
        git_sha : str or None
            Value of ``ORIN_GIT_SHA`` environment variable if set, otherwise
            ``GIT_SHA``, otherwise None.  Never raises if neither is set.
        """
        git_sha: Optional[str] = (
            os.environ.get("ORIN_GIT_SHA")
            or os.environ.get("GIT_SHA")
            or None
        )

        return {
            "python_version": platform.python_version(),
            "python_executable": sys.executable,
            "platform_system": platform.system(),
            "platform_release": platform.release(),
            "platform_version": platform.version(),
            "machine": platform.machine(),
            "git_sha": git_sha,
        }
