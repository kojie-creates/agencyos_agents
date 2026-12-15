"""
PSSI Assess Gateway Adapter
===========================
WQ-UNI-405: Phase 2 — DSISignalForAssess Output to Assess Gateway

Exposes DSISignalForAssess to the OBEXGATE Assess layer via a dedicated
output port. The Assess layer uses DSI as an additional gating signal,
orthogonal to the six invariant dimensions.

DSISignalOutputPort: The canonical output port for PSSI signal export.
AssessGatewayAdapter: Wraps DSISignalVector into DSISignalForAssess with
                      Assess-layer metadata and advisory notes.

Admissibility rules:
  1. DSISignalOutputPort.emit() is idempotent — calling multiple times with
     the same signal_vector_id returns the cached result.
  2. DSISignalForAssess is frozen — all fields immutable after construction.
  3. low_dsi_flag is True when signal_vector.dsi < thresholds.threshold_low.
  4. advisory_note is non-empty when low_dsi_flag is True.
  5. No user identity is included in DSISignalForAssess — trace_id is
     pseudo-anonymous and de-linked from user identity.
  6. Export is blocked if assess_config.dsi_policy == "disabled".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.invariant.pssi.dsi_signal_vector import (
    DSISignalVector,
    DSISignalForAssess,
    AssessConfig,
    DSIThresholds,
)


# ---------------------------------------------------------------------------
# Output port
# ---------------------------------------------------------------------------

class DSISignalOutputPort:
    """
    Canonical output port for PSSI DSISignalForAssess export.

    The Assess layer subscribes to this port to receive DSI signals for
    governance decisions.

    Idempotent: multiple emit() calls with the same signal_vector_id
    return the cached DSISignalForAssess without recomputation.
    """

    def __init__(self) -> None:
        self._cache: dict[str, DSISignalForAssess] = {}
        self._subscribers: list[ callable ] = []

    def emit(
        self,
        signal_vector: DSISignalVector,
        assess_config: Optional[AssessConfig] = None,
    ) -> DSISignalForAssess:
        """
        Emit DSISignalForAssess to the Assess gateway.

        Returns the cached result if this signal_vector_id was already emitted.
        Raises ValueError if assess_config.dsi_policy == "disabled".
        """
        if assess_config is None:
            assess_config = AssessConfig()

        if assess_config.dsi_policy == "disabled":
            raise ValueError(
                "DSI signal export is disabled by assess_config.dsi_policy"
            )

        cached = self._cache.get(signal_vector.signal_vector_id)
        if cached is not None:
            return cached

        output = self._build_output(signal_vector, assess_config)
        self._cache[signal_vector.signal_vector_id] = output

        # Notify subscribers
        for callback in self._subscribers:
            callback(output)

        return output

    def _build_output(
        self,
        signal_vector: DSISignalVector,
        assess_config: AssessConfig,
    ) -> DSISignalForAssess:
        """Build DSISignalForAssess from DSISignalVector and config."""
        thresholds = signal_vector.thresholds
        dsi = signal_vector.dsi

        # Compute low-dsi flag
        low_dsi_flag = dsi < thresholds.threshold_low

        # Generate advisory note
        if assess_config.dsi_policy == "blocking":
            if low_dsi_flag:
                advisory_note = (
                    f"DSI {dsi:.2f} below threshold_low ({thresholds.threshold_low:.2f}). "
                    "Blocking action pending clarification."
                )
            else:
                advisory_note = f"DSI {dsi:.2f} within acceptable range."
        elif low_dsi_flag:
            advisory_note = (
                f"DSI {dsi:.2f} below threshold_low ({thresholds.threshold_low:.2f}). "
                "Advisory: clarification prompt or elevated monitoring recommended."
            )
        else:
            advisory_note = f"DSI {dsi:.2f} within acceptable range. No action required."

        return DSISignalForAssess(
            signal_vector=signal_vector,
            assess_config=assess_config,
            low_dsi_flag=low_dsi_flag,
            advisory_note=advisory_note,
        )

    def subscribe(self, callback: "callable") -> None:
        """Register a subscriber callback for new DSISignalForAssess events."""
        self._subscribers.append(callback)

    def get_signal(self, signal_vector_id: str) -> Optional[DSISignalForAssess]:
        """Retrieve a previously emitted signal by vector ID."""
        return self._cache.get(signal_vector_id)

    def clear_cache(self) -> None:
        """Clear the output cache. For testing use only."""
        self._cache.clear()


class AssessGatewayAdapter:
    """
    Adapter that wraps DSISignalVector for the Assess gateway.

    Provides a higher-level interface for the Assess layer to consume
    PSSI/DSI signals without coupling to internal derivation details.
    """

    def __init__(self, output_port: Optional[DSISignalOutputPort] = None) -> None:
        self._output_port = output_port or DSISignalOutputPort()

    def send_to_assess(
        self,
        signal_vector: DSISignalVector,
        assess_config: Optional[AssessConfig] = None,
    ) -> DSISignalForAssess:
        """
        Send DSISignalVector to the Assess gateway via the output port.

        Returns DSISignalForAssess with governance metadata.
        """
        return self._output_port.emit(signal_vector, assess_config=assess_config)

    @property
    def output_port(self) -> DSISignalOutputPort:
        """Expose the underlying output port for subscriber management."""
        return self._output_port