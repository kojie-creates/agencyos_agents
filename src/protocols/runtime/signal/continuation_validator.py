"""
InnerLight Continuation Validator — WQ-055

Evaluates whether an in-progress experiment should continue or terminate
and re-enter the signal loop.

Design principle:
    Validity is continuous. Validation is discrete.

This module does NOT:
  - Modify SignalEngine logic, token sets, or archetype mapping
  - Run continuously or in the background
  - Enforce hard stops (advisory only, human-centered)
  - Label identity or judge behavior

This module DOES:
  - Accept a current SignalContext and an active experiment record
  - Evaluate signal validity, alignment, and drift/friction
  - Return exactly one of: "continue" or "terminate_and_recompute"

Trigger conditions (all discrete, event-driven):
  - User return (new turn while experiment is active)
  - Explicit checkpoint (user invokes /checkpoint or similar)
  - Detected friction signal (boundary category surfaces during experiment)

Pipeline position:
  - Runs AFTER SignalEngine.process() produces a SignalContext
  - Runs BEFORE response generation
  - Does not replace or wrap the signal pipeline
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.signal_runtime.signal_engine import SignalContext


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExperimentRecord:
    """
    Minimal record of an active experiment.

    Fields:
        originating_signal:    The dominant signal category when the experiment
                               was initiated (e.g. "decision", "creation").
        originating_archetype: The archetype at experiment initiation.
        experiment_summary:    Brief description of the experiment (human-readable).
        turn_count:            Number of turns since experiment was initiated.
                               Incremented by the router at each general-conversation turn.
    """

    originating_signal: str
    originating_archetype: str
    experiment_summary: str = ""
    turn_count: int = 0


@dataclass(frozen=True)
class ContinuationVerdict:
    """
    Output of continuation validation.

    Fields:
        action:       "continue" or "terminate_and_recompute"
        reason:       Human-readable explanation of the verdict.
        signal_valid: Whether the originating signal is still present/dominant.
        aligned:      Whether current signal aligns with the experiment.
        drift_detected: Whether drift away from originating signal was found.
        friction_detected: Whether a friction signal (boundary) surfaced.
    """

    action: str  # "continue" | "terminate_and_recompute"
    reason: str
    signal_valid: bool
    aligned: bool
    drift_detected: bool
    friction_detected: bool


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Friction signal — boundary signals during an active experiment indicate
# the person may be feeling pushed, overwhelmed, or misaligned.
_FRICTION_SIGNAL = "boundary"

# Minimum evaluation score for the originating signal to be considered
# still valid when it reappears as a non-dominant candidate.
_WEAK_PRESENCE_THRESHOLD = 0.3


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------


class ContinuationValidator:
    """
    Discrete checkpoint validator for active experiments.

    Accepts the current signal pipeline output and the active experiment
    record. Returns a ContinuationVerdict advising whether to continue
    or terminate and re-enter the signal loop.

    Stateless — all context is passed per call.
    """

    def validate(
        self,
        signal_ctx: SignalContext,
        experiment: ExperimentRecord,
    ) -> ContinuationVerdict:
        """
        Evaluate continuation at a discrete checkpoint.

        Rules (evaluated in order):

        1. Friction override — if current dominant signal is "boundary",
           terminate immediately. The person is signaling friction and the
           experiment should not continue without re-evaluation.

        2. Signal gone — if the originating signal is not dominant AND not
           present as any candidate, the signal has left. Terminate.

        3. Signal displaced — if a different signal is now dominant and the
           originating signal is only weakly present, drift is real. Terminate.

        4. Signal persists — if the originating signal is still dominant,
           continue. Alignment is confirmed.

        5. Clarification needed — if the signal pipeline returned
           clarification_needed, the current state is ambiguous. Terminate
           and let the signal loop re-establish clarity.

        Args:
            signal_ctx:  Output of SignalEngine.process() for this turn.
            experiment:  The active ExperimentRecord.

        Returns:
            ContinuationVerdict with action and diagnostic fields.
        """
        originating = experiment.originating_signal
        dominant = signal_ctx.dominant_signal
        candidates = signal_ctx._candidates

        # Build lookup of candidate categories and their scores.
        candidate_map = {c.category: c for c in candidates}
        originating_candidate = candidate_map.get(originating)
        originating_present = originating_candidate is not None

        # --- Rule 1: Friction override ---
        if dominant == _FRICTION_SIGNAL and originating != _FRICTION_SIGNAL:
            return ContinuationVerdict(
                action="terminate_and_recompute",
                reason=(
                    f"Friction signal detected (boundary) during active "
                    f"experiment rooted in '{originating}'. Terminating to "
                    f"honor the person's current state."
                ),
                signal_valid=False,
                aligned=False,
                drift_detected=True,
                friction_detected=True,
            )

        # --- Rule 2: Signal gone ---
        if not dominant and signal_ctx.clarification_needed:
            # No dominant signal at all — ambiguous.
            return ContinuationVerdict(
                action="terminate_and_recompute",
                reason=(
                    f"No dominant signal resolved. Originating signal "
                    f"'{originating}' is no longer readable. Re-entering "
                    f"signal loop."
                ),
                signal_valid=False,
                aligned=False,
                drift_detected=True,
                friction_detected=False,
            )

        if dominant and dominant != originating and not originating_present:
            # Originating signal is completely absent from candidates.
            return ContinuationVerdict(
                action="terminate_and_recompute",
                reason=(
                    f"Originating signal '{originating}' is no longer present. "
                    f"Current dominant signal is '{dominant}'. Terminating "
                    f"experiment."
                ),
                signal_valid=False,
                aligned=False,
                drift_detected=True,
                friction_detected=False,
            )

        # --- Rule 3: Signal displaced ---
        if dominant and dominant != originating and originating_present:
            orig_score = originating_candidate.evaluation_score
            if orig_score < _WEAK_PRESENCE_THRESHOLD:
                return ContinuationVerdict(
                    action="terminate_and_recompute",
                    reason=(
                        f"Originating signal '{originating}' is weakly present "
                        f"(score {orig_score:.2f}) but displaced by '{dominant}'. "
                        f"Drift detected."
                    ),
                    signal_valid=False,
                    aligned=False,
                    drift_detected=True,
                    friction_detected=False,
                )
            # Originating signal is still reasonably present but not dominant.
            # This is mild drift — still terminate to be safe.
            return ContinuationVerdict(
                action="terminate_and_recompute",
                reason=(
                    f"Originating signal '{originating}' is present but no "
                    f"longer dominant. Current dominant is '{dominant}'. "
                    f"Re-evaluating."
                ),
                signal_valid=True,
                aligned=False,
                drift_detected=True,
                friction_detected=False,
            )

        # --- Rule 4: Signal persists ---
        if dominant == originating:
            return ContinuationVerdict(
                action="continue",
                reason=(
                    f"Originating signal '{originating}' remains dominant. "
                    f"Experiment aligned."
                ),
                signal_valid=True,
                aligned=True,
                drift_detected=False,
                friction_detected=False,
            )

        # --- Rule 5: Clarification needed ---
        if signal_ctx.clarification_needed:
            return ContinuationVerdict(
                action="terminate_and_recompute",
                reason=(
                    f"Signal pipeline requires clarification. Cannot confirm "
                    f"originating signal '{originating}' is still active. "
                    f"Terminating experiment."
                ),
                signal_valid=False,
                aligned=False,
                drift_detected=False,
                friction_detected=False,
            )

        # Fallback — should not be reached if signal pipeline is well-formed.
        return ContinuationVerdict(
            action="terminate_and_recompute",
            reason="Unexpected signal state. Terminating as precaution.",
            signal_valid=False,
            aligned=False,
            drift_detected=False,
            friction_detected=False,
        )
