"""
InnerLight Bandwidth-Saturation Admission Policy — WQ-UNI-3012-C.

Implements the three-mode admission policy defined in
`context/governance/operational_reachability_policy.md` (SS6, SS8, SS9).

Integration flow per design §3:
    EVF returns (verdict, bandwidth_class)
               |
               v
    InnerLight checks: governance_throughput_available(bandwidth_class.velocity)?
               |
         YES --+-- NO
               |
               v
        Apply EVF verdict      Select admission policy per
        (normal path)          bandwidth_class.reversibility:
                               - REVERSIBLE      -> ALLOW_WITH_MONITOR
                               - PARTIALLY_REV.  -> QUEUE_WITH_BACKPRESSURE
                               - IRREVERSIBLE    -> REJECT_SATURATED
                               |
                               v
                        Emit BandwidthOverflow event to Witness

Public surface:
    SaturationDetector    — per-velocity-class saturation state tracking
    select_admission_policy — map BandwidthClass + saturation flag to policy
    emit_bandwidth_overflow  — write BandwidthOverflow event to ImmutableEventLog
    BandwidthAdmissionResult — combined decision result dataclass
    evaluate_admission       — top-level admission evaluation entry point
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from src.protocols.runtime.evf.bandwidth_classifier import (
    AdmissionPolicy,
    BandwidthClass,
    ReversibilityClass,
    VelocityClass,
)
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Default saturation thresholds (configurable per deployment)
# ---------------------------------------------------------------------------

SATURATION_THRESHOLDS: Dict[str, Any] = {
    "SUB_SECOND": {
        "window_seconds": 60,
        "threshold_pct": 90.0,  # < 90% of decisions within 1s = saturated
    },
    "HUMAN_READABLE": {
        "queue_depth_multiplier": 2.0,  # > 2x reviewer FTE capacity = saturated
    },
    "BATCH": {
        "backlog_multiplier": 2.0,  # > 2x batch window duration = saturated
    },
}


# ---------------------------------------------------------------------------
# Saturation Detector — per-velocity-class saturation state
# ---------------------------------------------------------------------------


@dataclass
class VelocitySaturationState:
    """Rolling saturation state for a single velocity class.

    Attributes:
        decisions_in_window: Number of decisions recorded in the current window.
        on_time_decisions: Number of decisions completed within the latency bound.
        queue_depth: Current governance queue depth (human-readable only).
        reviewer_fte: Reviewer full-time-equivalent count (human-readable only).
        batch_backlog_duration_s: Backlog duration in seconds (batch only).
    """
    decisions_in_window: int = 0
    on_time_decisions: int = 0
    queue_depth: int = 0
    reviewer_fte: int = 1
    batch_backlog_duration_s: float = 0.0


class SaturationDetector:
    """Tracks per-velocity-class saturation state.

    Default thresholds are pulled from SATURATION_THRESHOLDS but can be
    overridden per deployment via constructor argument.
    """

    def __init__(
        self,
        thresholds: Optional[Dict[str, Any]] = None,
    ) -> None:
        self._thresholds = thresholds or SATURATION_THRESHOLDS
        self._state: Dict[VelocityClass, VelocitySaturationState] = {
            VelocityClass.SUB_SECOND: VelocitySaturationState(),
            VelocityClass.HUMAN_READABLE: VelocitySaturationState(),
            VelocityClass.BATCH: VelocitySaturationState(),
        }

    # ------------------------------------------------------------------
    # State mutation helpers (for testability and integration)
    # ------------------------------------------------------------------

    def record_decision(
        self,
        velocity: VelocityClass,
        *,
        on_time: bool = True,
    ) -> None:
        """Record a decision in the rolling window for the given velocity class."""
        state = self._state[velocity]
        state.decisions_in_window += 1
        if on_time:
            state.on_time_decisions += 1

    def set_queue_depth(self, velocity: VelocityClass, depth: int) -> None:
        """Set the governance queue depth (human-readable only)."""
        self._state[velocity].queue_depth = depth

    def set_reviewer_fte(self, velocity: VelocityClass, fte: int) -> None:
        """Set the reviewer FTE count (human-readable only)."""
        self._state[velocity].reviewer_fte = max(1, fte)

    def set_batch_backlog(self, velocity: VelocityClass, backlog_s: float) -> None:
        """Set the batch processing backlog in seconds (batch only)."""
        self._state[velocity].batch_backlog_duration_s = backlog_s

    def reset(self) -> None:
        """Reset all saturation state (for test isolation)."""
        for vc in VelocityClass:
            self._state[vc] = VelocitySaturationState()

    # ------------------------------------------------------------------
    # Saturation check
    # ------------------------------------------------------------------

    def is_saturated(self, velocity: VelocityClass) -> bool:
        """Return True if the given velocity class is currently saturated.

        Per design §3 saturation detection rules:

            SUB_SECOND: processed < 90% of decisions within 1s over 60s window.
            HUMAN_READABLE: queue depth > 2x reviewer FTE capacity.
            BATCH: backlog > 2x batch window duration.
        """
        state = self._state[velocity]
        thresholds = self._thresholds[velocity.value]

        if velocity == VelocityClass.SUB_SECOND:
            if state.decisions_in_window == 0:
                return False
            actual_pct = (state.on_time_decisions / state.decisions_in_window) * 100.0
            return actual_pct < thresholds["threshold_pct"]

        if velocity == VelocityClass.HUMAN_READABLE:
            max_queue = int(thresholds["queue_depth_multiplier"] * state.reviewer_fte)
            return state.queue_depth > max_queue

        if velocity == VelocityClass.BATCH:
            max_backlog = thresholds["backlog_multiplier"] * 60.0  # default batch window 60s
            return state.batch_backlog_duration_s > max_backlog

        return False

    def throughput_snapshot(self) -> Dict[str, Any]:
        """Return a snapshot of current throughput per velocity class."""
        return {
            vc.value: {
                "decisions_in_window": st.decisions_in_window,
                "on_time_decisions": st.on_time_decisions,
                "queue_depth": st.queue_depth,
                "saturated": self.is_saturated(vc),
            }
            for vc, st in self._state.items()
        }


# ---------------------------------------------------------------------------
# Admission Policy Selection
# ---------------------------------------------------------------------------


def select_admission_policy(
    bandwidth: BandwidthClass,
    saturated: bool,
) -> AdmissionPolicy:
    """Select the admission policy for a decision cell.

    Normal path (not saturated): apply the default policy from the classifier.
    Saturated path: apply the saturation policy per reversibility.

    Mapping per design §3:

        REVERSIBLE      -> ALLOW_WITH_MONITOR
        PARTIALLY_REV.  -> QUEUE_WITH_BACKPRESSURE
        IRREVERSIBLE    -> REJECT_SATURATED
    """
    if not saturated:
        # Normal path — use derive_admission_policy from the classifier
        from src.protocols.runtime.evf.bandwidth_classifier import derive_admission_policy
        return derive_admission_policy(bandwidth)

    # Saturated — use saturation rules
    mapping = {
        ReversibilityClass.REVERSIBLE: AdmissionPolicy.ALLOW_WITH_MONITOR,
        ReversibilityClass.PARTIALLY_REVERSIBLE: AdmissionPolicy.QUEUE_WITH_BACKPRESSURE,
        ReversibilityClass.IRREVERSIBLE: AdmissionPolicy.REJECT_SATURATED,
    }
    return mapping[bandwidth.reversibility]


# ---------------------------------------------------------------------------
# Bandwidth Overflow Event Emission
# ---------------------------------------------------------------------------


def _build_overflow_payload(
    action_id: str,
    bandwidth: BandwidthClass,
    policy: AdmissionPolicy,
    saturation_snapshot: Dict[str, Any],
    **extra: Any,
) -> Dict[str, Any]:
    """Build the payload dict for a BandwidthOverflow event."""
    payload: Dict[str, Any] = {
        "action_id": action_id,
        "bandwidth_class": {
            "velocity": bandwidth.velocity.value,
            "reversibility": bandwidth.reversibility.value,
        },
        "admission_policy_applied": policy.value,
        "governance_throughput": saturation_snapshot,
    }
    payload.update(extra)
    return payload


def emit_bandwidth_overflow(
    event_log: ImmutableEventLog,
    action_id: str,
    bandwidth: BandwidthClass,
    policy: AdmissionPolicy,
    *,
    region: str = "EU",
    jurisdiction: str = "EU",
    ai_system_id: str = "obexgate",
    trace_id: Optional[str] = None,
    turn_number: int = 0,
    saturation_snapshot: Optional[Dict[str, Any]] = None,
    **extra: Any,
) -> str:
    """Emit a BandwidthOverflow event to the ImmutableEventLog (Witness).

    The event_type is determined by the admission policy applied:
        ALLOW_WITH_MONITOR      -> bandwidth_overflow_allow_monitor (action)
        QUEUE_WITH_BACKPRESSURE -> bandwidth_overflow_queue_backpressure (action)
        REJECT_SATURATED        -> bandwidth_overflow_reject_saturated (violation)

    Returns the event_id of the emitted event.
    """
    _event_type_map = {
        AdmissionPolicy.ALLOW_WITH_MONITOR: EventType.bandwidth_overflow_allow_monitor,
        AdmissionPolicy.QUEUE_WITH_BACKPRESSURE: EventType.bandwidth_overflow_queue_backpressure,
        AdmissionPolicy.REJECT_SATURATED: EventType.bandwidth_overflow_reject_saturated,
    }

    event_type = _event_type_map[policy]

    payload = _build_overflow_payload(
        action_id=action_id,
        bandwidth=bandwidth,
        policy=policy,
        saturation_snapshot=saturation_snapshot or {},
        **extra,
    )

    event_id = event_log.append_event(
        trace_id=trace_id or f"bw-{uuid.uuid4().hex[:12]}",
        turn_number=turn_number,
        sequence=0,
        event_type=event_type.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
    )
    return event_id


# ---------------------------------------------------------------------------
# Bandwidth Override Event Emission
# ---------------------------------------------------------------------------


def emit_bandwidth_override(
    event_log: ImmutableEventLog,
    action_id: str,
    bandwidth: BandwidthClass,
    override_reason: str,
    override_authority: str,
    *,
    region: str = "EU",
    jurisdiction: str = "EU",
    ai_system_id: str = "obexgate",
    trace_id: Optional[str] = None,
    turn_number: int = 0,
    **extra: Any,
) -> str:
    """Emit a BandwidthOverride event to the ImmutableEventLog (Witness).

    Logged when a human authority overrides a REJECT_SATURATED decision.

    Returns the event_id of the emitted event.
    """
    payload: Dict[str, Any] = {
        "action_id": action_id,
        "bandwidth_class": {
            "velocity": bandwidth.velocity.value,
            "reversibility": bandwidth.reversibility.value,
        },
        "override_reason": override_reason,
        "override_authority": override_authority,
    }
    payload.update(extra)

    event_id = event_log.append_event(
        trace_id=trace_id or f"bw-override-{uuid.uuid4().hex[:12]}",
        turn_number=turn_number,
        sequence=0,
        event_type=EventType.bandwidth_override.value,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id=ai_system_id,
    )
    return event_id


# ---------------------------------------------------------------------------
# Combined Admission Evaluation
# ---------------------------------------------------------------------------


@dataclass
class BandwidthAdmissionResult:
    """Combined result of a bandwidth admission evaluation.

    Attributes:
        action_id: Identifier for the governed action.
        bandwidth: The bandwidth class of the action.
        saturated: Whether the velocity class was saturated.
        admission_policy: The selected admission policy.
        event_id: Event ID of the emitted BandwidthOverflow event, or None.
        override_event_id: Event ID of a bandwidth override event, or None.
    """
    action_id: str
    bandwidth: BandwidthClass
    saturated: bool
    admission_policy: AdmissionPolicy
    event_id: Optional[str] = None
    override_event_id: Optional[str] = None


def evaluate_admission(
    event_log: ImmutableEventLog,
    detector: SaturationDetector,
    action_id: str,
    bandwidth: BandwidthClass,
    *,
    region: str = "EU",
    jurisdiction: str = "EU",
    ai_system_id: str = "obexgate",
    trace_id: Optional[str] = None,
    turn_number: int = 0,
) -> BandwidthAdmissionResult:
    """Top-level admission evaluation entry point.

    Integration flow per design §3:
        1. Check governance_throughput_available(bandwidth.velocity)
        2. If saturated, select admission policy per reversibility
        3. If not saturated, use default policy
        4. Emit BandwidthOverflow event (only when saturated)
        5. Return combined result

    Parameters
    ----------
    event_log: The ImmutableEventLog to emit events to.
    detector: The SaturationDetector to use for saturation checks.
    action_id: Identifier for the governed action.
    bandwidth: The bandwidth class of the action.
    region: Deployment region for event binding.
    jurisdiction: Jurisdiction for event binding.
    ai_system_id: AI system identifier for event traceability.
    trace_id: Optional trace ID (auto-generated if not provided).
    turn_number: Turn number for event sequencing.

    Returns
    -------
    BandwidthAdmissionResult with the evaluation outcome.
    """
    saturated = detector.is_saturated(bandwidth.velocity)
    policy = select_admission_policy(bandwidth, saturated)

    event_id = None
    if saturated:
        snapshot = detector.throughput_snapshot()
        event_id = emit_bandwidth_overflow(
            event_log=event_log,
            action_id=action_id,
            bandwidth=bandwidth,
            policy=policy,
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id=ai_system_id,
            trace_id=trace_id,
            turn_number=turn_number,
            saturation_snapshot=snapshot,
        )

    return BandwidthAdmissionResult(
        action_id=action_id,
        bandwidth=bandwidth,
        saturated=saturated,
        admission_policy=policy,
        event_id=event_id,
    )
