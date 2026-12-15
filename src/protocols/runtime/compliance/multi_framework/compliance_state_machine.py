"""
Multi-Framework Compliance State Machine — WQ-UNI-008
======================================================
Core detection engine. Receives a MultiFrameworkComplianceContext,
compares per-framework control states via FrameworkBridge, emits
violations via RTKCrossFrameworkViolationWriter.

Design constraints:
- All outputs are deterministic — no inferred states.
- Missing/unknown/unverifiable data → failure state (UNVERIFIABLE).
- OBEXGATE modules are read-only — this module never touches them.
- Violation emission uses runtime.compliance.invariant.writers.rtk_cross_framework_violation_writer
  (the governed artifact) for the writer, and
  runtime.state.rtk_cross_framework_violation_writer for RtkCrossFrameworkViolationRecord.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional

from .framework_bridge import FrameworkBridge, NormalizedControl
from .mismatch_detector import MismatchDetector, MismatchResult
from .temporal_validator import TemporalValidator


class StateMachineState(str, Enum):
    """
    Lifecycle states of the compliance state machine.

    IDLE:         Initial state; no evaluation in progress.
    EVALUATING:   Evaluation in progress across frameworks.
    VIOLATION:    Cross-framework conflict detected; violation emitted.
    PASSED:       All frameworks consistent; no conflict.
    UNVERIFIABLE: Insufficient or unverifiable data; deterministic failure.
    """
    IDLE = "idle"
    EVALUATING = "evaluating"
    VIOLATION = "violation"
    PASSED = "passed"
    UNVERIFIABLE = "unverifiable"


REQUIRED_FRAMEWORKS = frozenset({"ucl", "iso27001", "soc2"})


@dataclass(frozen=True)
class MultiFrameworkComplianceContext:
    """
    Input context for a multi-framework compliance evaluation.

    Fields:
        trace_id:         Causal trace identifier from the enclosing operation.
        turn_number:      Turn number from the enclosing causal trace context.
        control_id:       UCL control identifier being evaluated.
        framework_states: Mapping of framework name → raw framework state dict.
                          Must include all required frameworks (ucl, iso27001, soc2).
                          Missing frameworks → UNVERIFIABLE.
        jurisdiction:     Primary jurisdiction identifier (e.g. "EU").
        region:           Region identifier (e.g. "EU").
        evaluated_at:     ISO 8601 UTC timestamp of evaluation initiation.
                          If absent, defaults to now at evaluation time.
    """
    trace_id: str
    turn_number: int
    control_id: str
    framework_states: Dict[str, dict]
    jurisdiction: str
    region: str
    evaluated_at: Optional[str] = None


@dataclass(frozen=True)
class StateMachineResult:
    """
    Deterministic result of a compliance state machine evaluation.

    Fields:
        final_state:    The terminal state reached (PASSED, VIOLATION, UNVERIFIABLE).
        mismatches:     List of MismatchResult objects for each conflict detected.
        violation_ids:  List of violation IDs emitted (if state == VIOLATION).
        reason:         Human-readable reason for the terminal state.
        evaluated_at:   ISO 8601 UTC timestamp of evaluation completion.
    """
    final_state: StateMachineState
    mismatches: List[MismatchResult]
    violation_ids: List[str]
    reason: str
    evaluated_at: str


class ComplianceStateMachine:
    """
    Multi-Framework Compliance State Machine.

    Evaluates a MultiFrameworkComplianceContext across all required compliance
    frameworks (UCL, ISO27001, SOC2). Detects cross-framework control state
    mismatches and emits violations via RTKCrossFrameworkViolationWriter when
    conflicts are detected.

    States: IDLE → EVALUATING → (PASSED | VIOLATION | UNVERIFIABLE)

    Usage::

        from src.protocols.runtime.compliance.invariant.writers.rtk_cross_framework_violation_writer import (
            RTKCrossFrameworkViolationWriter,
        )
        writer = RTKCrossFrameworkViolationWriter()
        machine = ComplianceStateMachine(violation_writer=writer)
        result = machine.evaluate(context)

    The machine is stateless between evaluate() calls; each call is independent.
    """

    def __init__(self, violation_writer=None) -> None:
        """
        Initialize the state machine.

        Parameters
        ----------
        violation_writer:
            Optional RTKCrossFrameworkViolationWriter instance.
            If None, violations are still detected but not persisted.
            In production, always supply a writer so violations are emitted.
        """
        self._writer = violation_writer
        self._bridge = FrameworkBridge()
        self._detector = MismatchDetector()
        self._temporal_validator = TemporalValidator()

    def evaluate(self, context: MultiFrameworkComplianceContext) -> StateMachineResult:
        """
        Evaluate a multi-framework compliance context.

        Transition: IDLE → EVALUATING → terminal state.

        Terminal states:
            PASSED:       All frameworks present and no mismatches detected.
            VIOLATION:    One or more cross-framework mismatches detected.
            UNVERIFIABLE: Missing required framework, unverifiable temporal bounds,
                          or bridge normalization failure.

        Parameters
        ----------
        context: MultiFrameworkComplianceContext
            The evaluation context.

        Returns
        -------
        StateMachineResult
            Deterministic result containing the terminal state and all mismatches.
        """
        evaluated_at = datetime.now(timezone.utc).isoformat()

        # --- IDLE → EVALUATING ---
        state = StateMachineState.EVALUATING

        # Step 1: Verify all required frameworks are present.
        missing = REQUIRED_FRAMEWORKS - set(context.framework_states.keys())
        if missing:
            return StateMachineResult(
                final_state=StateMachineState.UNVERIFIABLE,
                mismatches=[],
                violation_ids=[],
                reason=f"Missing required frameworks: {sorted(missing)}. All of {sorted(REQUIRED_FRAMEWORKS)} are required.",
                evaluated_at=evaluated_at,
            )

        # Step 2: Normalize each framework via FrameworkBridge.
        normalized: Dict[str, Optional[NormalizedControl]] = {}
        for fw_name, fw_state in context.framework_states.items():
            result = self._bridge.normalize(fw_name, fw_state, context.control_id)
            if result is None:
                # Bridge returned None → unverifiable (unknown framework or missing control data).
                return StateMachineResult(
                    final_state=StateMachineState.UNVERIFIABLE,
                    mismatches=[],
                    violation_ids=[],
                    reason=f"Framework '{fw_name}' could not be normalized to common schema (unknown or missing control data).",
                    evaluated_at=evaluated_at,
                )
            # Validate temporal bounds on the normalized control.
            temporal_ok, temporal_reason = self._temporal_validator.validate(result)
            if not temporal_ok:
                return StateMachineResult(
                    final_state=StateMachineState.UNVERIFIABLE,
                    mismatches=[],
                    violation_ids=[],
                    reason=f"Temporal validation failed for framework '{fw_name}': {temporal_reason}",
                    evaluated_at=evaluated_at,
                )
            normalized[fw_name] = result

        # Step 3: Detect cross-framework mismatches.
        mismatches = self._detector.detect(
            control_id=context.control_id,
            normalized_controls=normalized,
        )

        # Step 4: Determine terminal state and emit violations.
        if not mismatches:
            return StateMachineResult(
                final_state=StateMachineState.PASSED,
                mismatches=[],
                violation_ids=[],
                reason="All frameworks consistent; no cross-framework conflicts detected.",
                evaluated_at=evaluated_at,
            )

        # VIOLATION path — emit for each mismatch.
        violation_ids: List[str] = []
        for mismatch in mismatches:
            violation_id = str(uuid.uuid4())
            if self._writer is not None:
                self._writer.write(
                    violation_id=violation_id,
                    control_id=context.control_id,
                    frameworks_involved=[mismatch.source_framework, mismatch.target_framework],
                    conflict_description=mismatch.description,
                    payload={
                        "control_id": context.control_id,
                        "source_framework": mismatch.source_framework,
                        "target_framework": mismatch.target_framework,
                        "source_state": mismatch.source_state,
                        "target_state": mismatch.target_state,
                        "trace_id": context.trace_id,
                        "turn_number": context.turn_number,
                    },
                    jurisdiction=context.jurisdiction,
                )
            violation_ids.append(violation_id)

        return StateMachineResult(
            final_state=StateMachineState.VIOLATION,
            mismatches=mismatches,
            violation_ids=violation_ids,
            reason=f"{len(mismatches)} cross-framework conflict(s) detected for control '{context.control_id}'.",
            evaluated_at=evaluated_at,
        )
