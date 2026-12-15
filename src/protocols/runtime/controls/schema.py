"""
WQ-UNI-002 — Unified Control Layer.

Schema definitions for the unified control layer:
  - ControlType: categorises what kind of check a control performs.
  - Control: a named governance control referencing one or more frameworks.
  - ControlResult: the outcome of evaluating a single control.

All dataclasses are frozen (immutable after construction).
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import List


class ControlType(str, enum.Enum):
    """
    Categorises the nature of a governance control.

      PREVENTIVE  — blocks a prohibited action before it occurs.
      DETECTIVE   — identifies a violation after the fact.
      CORRECTIVE  — remediation applied once a violation is detected.
      DIRECTIVE   — a policy mandate that must be followed.
    """

    PREVENTIVE = "preventive"
    DETECTIVE = "detective"
    CORRECTIVE = "corrective"
    DIRECTIVE = "directive"


@dataclass(frozen=True)
class Control:
    """
    A named governance control.

    Fields:
        control_id:     Unique identifier for this control (e.g. "ctrl-001").
        name:           Human-readable name.
        framework_refs: List of framework identifiers this control maps to
                        (e.g. ["SOC2-CC6.1", "ISO27001-A.9"]).
        control_type:   The ControlType that categorises this control.
    """

    control_id: str
    name: str
    framework_refs: List[str]
    control_type: ControlType


@dataclass(frozen=True)
class ControlResult:
    """
    The outcome of evaluating a single control against a context.

    Fields:
        control_id: The control that was evaluated.
        passed:     True if the control evaluation succeeded.
        reason:     Human-readable explanation of the outcome.
    """

    control_id: str
    passed: bool
    reason: str
