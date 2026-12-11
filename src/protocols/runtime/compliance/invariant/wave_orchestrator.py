"""
Cryptographic Transformation Wave Orchestrator
===============================================
WQ-UNI-278 — Orchestration layer for multi-wave cryptographic migration programmes.

Grounds entirely in InnerLight's own enforcement primitives:
  - shadow_mode.py / shadow_graduation.py: per-control state machine and graduation pathway
  - EnforcementGate / tier_enforcement patterns: evidence bundle model

Design (architect note 3176):
  (a) Wave definition: group controls into named, risk-tiered waves (CRITICAL, HIGH, MEDIUM)
  (b) Wave sequencing gate: wave N+1 blocked until wave N emits a closed WaveEvidenceBundle
  (c) Rollback gate: wave commit requires rollback_plan artifact + rollback_test_evidence
  (d) Evidence bundle: per-wave with entry_ts, exit_ts, rollback record, wave status,
      control_ids, graduation_records
  (e) Integration hook: calls shadow_graduation pathway for controls transitioning within a wave

CBOM dependency (WQ-UNI-277): optional — degrades gracefully if absent.
"""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable, Optional

# ---------------------------------------------------------------------------
# Optional CBOM import — degrade gracefully if WQ-UNI-277 not yet landed
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.invariant.cbom import CBOMEntry  # type: ignore
    _CBOM_AVAILABLE = True  # pragma: no cover — unreachable until WQ-UNI-277 lands
except ImportError:
    CBOMEntry = None  # type: ignore[assignment,misc]
    _CBOM_AVAILABLE = False


# ---------------------------------------------------------------------------
# Wave tier
# ---------------------------------------------------------------------------

class WaveTier(str, Enum):
    """Risk tier for a wave — controls sequencing priority."""
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"


# ---------------------------------------------------------------------------
# WaveGateError
# ---------------------------------------------------------------------------

class WaveGateError(Exception):
    """
    Raised when a wave sequencing or rollback gate is violated.

    Gate violations include:
    - Starting wave N+1 before wave N has a closed WaveEvidenceBundle
    - Committing a wave without rollback_plan or rollback_test_evidence
    """


# ---------------------------------------------------------------------------
# WaveDefinition
# ---------------------------------------------------------------------------

@dataclass
class WaveDefinition:
    """
    Defines a single migration wave.

    Parameters
    ----------
    wave_id:
        Unique identifier for this wave (e.g. "WAVE-1").
    tier:
        Risk tier — CRITICAL, HIGH, or MEDIUM.
    control_ids:
        Ordered list of UCL control IDs assigned to this wave.
    cbom_entries:
        Optional list of CBOMEntry instances if WQ-UNI-277 is available.
        Ignored gracefully when CBOM is absent.
    """
    wave_id: str
    tier: WaveTier
    control_ids: list[str]
    cbom_entries: list = field(default_factory=list)  # list[CBOMEntry] when available


# ---------------------------------------------------------------------------
# WaveEvidenceBundle
# ---------------------------------------------------------------------------

@dataclass
class WaveEvidenceBundle:
    """
    Per-wave evidence record emitted when a wave is committed.

    Fields
    ------
    wave_id:
        Identifier of the committed wave.
    entry_ts:
        ISO8601 timestamp when the wave was opened.
    exit_ts:
        ISO8601 timestamp when the wave was committed (closed).
    rollback_plan_sha256:
        SHA-256 hex digest of the rollback plan artifact string.
    rollback_test_result:
        Attestation string for rollback test evidence.
    control_ids:
        Snapshot of the wave's control_ids at commit time.
    graduation_records:
        List of graduation record dicts emitted by the graduation hook.
    wave_status:
        "committed" when closed normally.
    cbom_available:
        True if CBOM integration was active at commit time.
    """
    wave_id: str
    entry_ts: str
    exit_ts: str
    rollback_plan_sha256: str
    rollback_test_result: str
    control_ids: list[str]
    graduation_records: list[dict]
    wave_status: str = "committed"
    cbom_available: bool = False

    def to_dict(self) -> dict:
        """Serialise to a plain dict — no heavy dependencies."""
        return {
            "wave_id": self.wave_id,
            "entry_ts": self.entry_ts,
            "exit_ts": self.exit_ts,
            "rollback_plan_sha256": self.rollback_plan_sha256,
            "rollback_test_result": self.rollback_test_result,
            "control_ids": list(self.control_ids),
            "graduation_records": list(self.graduation_records),
            "wave_status": self.wave_status,
            "cbom_available": self.cbom_available,
        }


# ---------------------------------------------------------------------------
# GraduationHook type
# ---------------------------------------------------------------------------

# A graduation hook accepts (wave_id, control_id) and returns a dict record.
GraduationHook = Callable[[str, str], dict]


def _default_graduation_hook(wave_id: str, control_id: str) -> dict:
    """
    Default graduation hook: records the graduation event without calling
    the full GraduatedControls pathway (which requires a live registry).
    Implementations that have a registry should supply their own hook.
    """
    return {
        "wave_id": wave_id,
        "control_id": control_id,
        "graduated_at": datetime.now(tz=timezone.utc).isoformat(),
        "source": "wave_orchestrator_default_hook",
    }


# ---------------------------------------------------------------------------
# CryptoWaveOrchestrator
# ---------------------------------------------------------------------------

class CryptoWaveOrchestrator:
    """
    Orchestrates multi-wave cryptographic migration programmes.

    Enforces:
    - Strict wave sequencing: wave N+1 cannot start until wave N is closed.
    - Rollback gate: commit requires rollback_plan artifact + rollback_test_evidence.
    - Evidence emission: each committed wave produces a WaveEvidenceBundle.
    - Graduation integration: optional hook called per control at wave commit.

    Parameters
    ----------
    waves:
        Ordered list of WaveDefinition objects. Order determines sequencing.
    graduation_hook:
        Optional callable(wave_id, control_id) -> dict.
        Called for each control_id in a wave at commit time.
        Defaults to _default_graduation_hook.

    Usage
    -----
        orchestrator = CryptoWaveOrchestrator(waves=[wave1, wave2])
        orchestrator.open_wave("WAVE-1")
        bundle = orchestrator.commit_wave(
            wave_id="WAVE-1",
            rollback_plan="...",
            rollback_test_evidence="all rollback tests passed",
        )
    """

    def __init__(
        self,
        waves: list[WaveDefinition],
        graduation_hook: Optional[GraduationHook] = None,
    ) -> None:
        if not waves:
            raise ValueError("CryptoWaveOrchestrator requires at least one WaveDefinition")
        self._waves: list[WaveDefinition] = list(waves)
        self._wave_index: dict[str, int] = {w.wave_id: i for i, w in enumerate(waves)}
        self._graduation_hook: GraduationHook = graduation_hook or _default_graduation_hook
        self._lock = threading.Lock()
        # State
        self._open_waves: dict[str, str] = {}     # wave_id -> entry_ts
        self._closed_bundles: dict[str, WaveEvidenceBundle] = {}  # wave_id -> bundle

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def open_wave(self, wave_id: str) -> None:
        """
        Open a wave, making it active for commit.

        Raises WaveGateError if wave_id is unknown or if any predecessor
        wave (lower index) has not yet been committed.

        Parameters
        ----------
        wave_id:
            The wave to open.
        """
        with self._lock:
            if wave_id not in self._wave_index:
                raise WaveGateError(f"Unknown wave_id: {wave_id!r}")

            idx = self._wave_index[wave_id]

            # Check all predecessor waves are closed
            for predecessor in self._waves[:idx]:
                if predecessor.wave_id not in self._closed_bundles:
                    raise WaveGateError(
                        f"Cannot open wave {wave_id!r}: predecessor wave "
                        f"{predecessor.wave_id!r} has not been committed yet"
                    )

            if wave_id in self._open_waves:
                # Already open — idempotent
                return

            if wave_id in self._closed_bundles:
                raise WaveGateError(f"Wave {wave_id!r} has already been committed")

            self._open_waves[wave_id] = datetime.now(tz=timezone.utc).isoformat()

    def commit_wave(
        self,
        wave_id: str,
        rollback_plan: str,
        rollback_test_evidence: str,
    ) -> WaveEvidenceBundle:
        """
        Commit a wave, emitting a WaveEvidenceBundle.

        Raises WaveGateError if:
        - wave_id is not open
        - rollback_plan is empty
        - rollback_test_evidence is empty

        Calls the graduation hook for each control_id in the wave.

        Parameters
        ----------
        wave_id:
            The wave to commit.
        rollback_plan:
            Artifact string describing the rollback plan. SHA-256 is recorded.
        rollback_test_evidence:
            Attestation string for rollback test results.

        Returns
        -------
        WaveEvidenceBundle
        """
        if not rollback_plan or not rollback_plan.strip():
            raise WaveGateError(
                f"Wave {wave_id!r} commit requires a non-empty rollback_plan"
            )
        if not rollback_test_evidence or not rollback_test_evidence.strip():
            raise WaveGateError(
                f"Wave {wave_id!r} commit requires non-empty rollback_test_evidence"
            )

        with self._lock:
            if wave_id not in self._wave_index:
                raise WaveGateError(f"Unknown wave_id: {wave_id!r}")

            if wave_id not in self._open_waves:
                raise WaveGateError(
                    f"Wave {wave_id!r} is not open; call open_wave() first"
                )

            entry_ts = self._open_waves.pop(wave_id)
            wave_def = self._waves[self._wave_index[wave_id]]

        exit_ts = datetime.now(tz=timezone.utc).isoformat()
        rollback_sha = hashlib.sha256(rollback_plan.encode()).hexdigest()

        # Graduation hook — called outside the lock
        graduation_records: list[dict] = []
        for control_id in wave_def.control_ids:
            try:
                record = self._graduation_hook(wave_def.wave_id, control_id)
                graduation_records.append(record)
            except Exception as exc:
                # Non-blocking — graduation hook failure must not block commit
                graduation_records.append({
                    "wave_id": wave_def.wave_id,
                    "control_id": control_id,
                    "error": str(exc),
                    "source": "wave_orchestrator_hook_error",
                })

        bundle = WaveEvidenceBundle(
            wave_id=wave_id,
            entry_ts=entry_ts,
            exit_ts=exit_ts,
            rollback_plan_sha256=rollback_sha,
            rollback_test_result=rollback_test_evidence,
            control_ids=list(wave_def.control_ids),
            graduation_records=graduation_records,
            wave_status="committed",
            cbom_available=_CBOM_AVAILABLE,
        )

        with self._lock:
            self._closed_bundles[wave_id] = bundle

        return bundle

    def get_bundle(self, wave_id: str) -> Optional[WaveEvidenceBundle]:
        """Return the committed WaveEvidenceBundle for wave_id, or None."""
        with self._lock:
            return self._closed_bundles.get(wave_id)

    def is_open(self, wave_id: str) -> bool:
        """Return True if wave_id is currently open."""
        with self._lock:
            return wave_id in self._open_waves

    def is_committed(self, wave_id: str) -> bool:
        """Return True if wave_id has been committed."""
        with self._lock:
            return wave_id in self._closed_bundles

    def wave_ids(self) -> list[str]:
        """Return wave_ids in definition order."""
        return [w.wave_id for w in self._waves]
