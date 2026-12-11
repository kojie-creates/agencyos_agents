"""L1 Substrate Integrity Gate integrator — wires gate into intake boot sequence.

Part of WQ-UNI-3062. Provides an external integration point that calls the
L1 gate before field-ID mapping and EVF intake, preserving the Niti Logic
IP boundary on runtime/evf/.

WQ-UNI-3120: Witness observation now traverses the IPC boundary by default
(``WITNESS_TRANSPORT=ipc``). The in-process observer path is preserved as an
opt-in (``WITNESS_TRANSPORT=in_process``) for dev / single-binary topologies.
See joint ADR ``team/handoffs/WQ-UNI-3117_3120_joint_adr.md`` §2.5 + §2.8.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from src.protocols.runtime.substrate.gate import SubstrateGate, SubstrateGateConfig
from src.protocols.runtime.substrate.schema import (
    EpistemicContext,
    GateVerdict,
    SubstrateIntegrityResult,
    SubstrateManifest,
    WitnessObservation,
)
from src.protocols.runtime.substrate.witness import emit_substrate_integrity_event
from src.protocols.runtime.substrate.witness_client import (
    ClientBlockReason,
    WitnessClient,
    WitnessClientConfig,
)
from src.protocols.runtime.witness.observer import WitnessObserver

logger = logging.getLogger(__name__)

TRANSPORT_IPC = "ipc"
TRANSPORT_IN_PROCESS = "in_process"
VALID_TRANSPORTS = frozenset({TRANSPORT_IPC, TRANSPORT_IN_PROCESS})

# Production runpack default = ``ipc``; tests / dev override via env.
DEFAULT_TRANSPORT = TRANSPORT_IPC


def _resolve_transport(env: dict[str, str] | None = None) -> str:
    """Resolve the active witness transport from env (ADR §2.9).

    Falls back to :data:`DEFAULT_TRANSPORT` when the variable is unset.
    Unknown values raise :class:`ValueError` rather than silently defaulting —
    fail-closed posture extends to configuration parsing.
    """
    e = env if env is not None else os.environ
    value = e.get("WITNESS_TRANSPORT", DEFAULT_TRANSPORT).strip().lower()
    if value not in VALID_TRANSPORTS:
        raise ValueError(
            f"WITNESS_TRANSPORT must be one of {sorted(VALID_TRANSPORTS)}, got {value!r}"
        )
    return value


class GateIntegrator:
    """Wires L1 Substrate Integrity Gate into the pre-EVF boot sequence.

    Call run_gate() before field-ID mapping or EVF intake begins.
    On BLOCK: writes rejection event, returns BLOCK result.
    On PASS/FLAG: issues integrity_token for downstream consumers.

    Witness observation is sourced per the ``WITNESS_TRANSPORT`` config:

    - ``ipc`` (production default): observation comes from the Witness
      daemon over IPC (:class:`WitnessClient`). Any IPC failure → BLOCK.
    - ``in_process``: the optional ``witness_observer`` constructor argument
      is used directly (legacy / dev path).

    Backward compatibility (ADR §2.8): ``GateIntegrator(witness_observer=...)``
    constructor preserved. Behavior:

    - witness_observer set + transport=in_process → use it directly.
    - witness_observer set + transport=ipc → log warning, ignore in-process
      observer, use IPC client (refusing to silently weaken independence).
    - witness_observer None + transport=ipc → construct :class:`WitnessClient`.
    - witness_observer None + transport=in_process → no witness observation.
    """

    def __init__(
        self,
        gate: SubstrateGate | None = None,
        witness_observer: WitnessObserver | None = None,
        *,
        witness_client: WitnessClient | None = None,
        transport: str | None = None,
    ) -> None:
        self._gate = gate or SubstrateGate()
        self._witness_observer = witness_observer
        self._transport = transport if transport is not None else _resolve_transport()
        if self._transport not in VALID_TRANSPORTS:
            raise ValueError(
                f"transport must be one of {sorted(VALID_TRANSPORTS)}, got {self._transport!r}"
            )
        if self._transport == TRANSPORT_IPC and witness_observer is not None:
            logger.warning(
                "GateIntegrator: ignoring in-process witness_observer because "
                "WITNESS_TRANSPORT=ipc; pass transport='in_process' explicitly to use it."
            )
        self._witness_client = witness_client
        if self._transport == TRANSPORT_IPC and self._witness_client is None:
            self._witness_client = WitnessClient(WitnessClientConfig.from_env())

    def run_gate(
        self,
        manifest: SubstrateManifest,
        data: dict[str, Any],
        system_id: str = "",
        schema_id: str = "",
        epistemic_context: EpistemicContext | None = None,
        required_fields: tuple[str, ...] | None = None,
        schema_field_types: dict[str, type] | None = None,
        velocity_class: str = "HUMAN_READABLE",
    ) -> SubstrateIntegrityResult:
        """Run L1 gate and handle escalation.

        ``velocity_class`` (ADR §2.6) selects the witness IPC timeout bound.
        Default ``HUMAN_READABLE`` is correct for user-facing intake; hot-path
        callers must pass ``SUB_SECOND`` explicitly.

        If a witness path is configured, runs independent observation before
        gate evaluation. Witness BLOCK overrides gate PASS.

        Returns SubstrateIntegrityResult. On BLOCK, witness event is
        emitted automatically. Caller should check result.verdict and
        not proceed to field-ID mapping or EVF intake on BLOCK.
        """
        witness_observation = self._observe(velocity_class)

        try:
            result = self._gate.evaluate(
                manifest=manifest,
                data=data,
                system_id=system_id,
                schema_id=schema_id,
                epistemic_context=epistemic_context,
                required_fields=required_fields,
                schema_field_types=schema_field_types,
                witness_observation=witness_observation,
            )
            return result
        except Exception as exc:
            from src.protocols.runtime.substrate.schema import SubstrateIntegrityError
            if isinstance(exc, SubstrateIntegrityError):
                report = exc.report
                return SubstrateIntegrityResult(
                    verdict=report.verdict,
                    stage_results=report.stage_results,
                    blocked_at=report.blocked_at,
                    evaluated_at=report.evaluated_at,
                    manifest=report.manifest,
                    integrity_token=None,
                )
            raise

    def _observe(self, velocity_class: str) -> WitnessObservation | None:
        """Resolve a witness observation per the active transport.

        Returns ``None`` when no witness path is configured (in_process mode
        without an injected observer). All IPC failure modes return a BLOCK
        observation — they never return ``None`` and never raise.
        """
        if self._transport == TRANSPORT_IPC:
            assert self._witness_client is not None  # constructor invariant
            return self._witness_client.observe(velocity_class=velocity_class)
        # in_process
        if self._witness_observer is not None:
            return self._witness_observer.observe()
        return None

    def is_passed(self, result: SubstrateIntegrityResult) -> bool:
        """Convenience: check if gate passed (PASS or FLAG)."""
        return result.verdict in (GateVerdict.PASS, GateVerdict.FLAG)

    def is_blocked(self, result: SubstrateIntegrityResult) -> bool:
        """Convenience: check if gate blocked."""
        return result.verdict == GateVerdict.BLOCK


__all__ = [
    "DEFAULT_TRANSPORT",
    "GateIntegrator",
    "TRANSPORT_IPC",
    "TRANSPORT_IN_PROCESS",
    "VALID_TRANSPORTS",
]
