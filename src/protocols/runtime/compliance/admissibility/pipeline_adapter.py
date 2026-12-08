"""WQ-SEC-004 — ActionRequest -> AdmissionPipelineResult-shaped verdict.

REQ-SEC-004-004 (verdict shape half): reuses the decision-packet SHAPE of
runtime/admissibility/admission_pipeline.AdmissionPipelineResult (frozen
dataclass with fields admitted/rejection_reason/gate_failed) and the
result-with-trace SHAPE of runtime/evf/admissibility_validator.EVFAdmissibilityResult.

For this smoke skeleton the verdict is ALWAYS-DENY:
  - Real condition evaluation lands in WQ-SEC-008 (sampling-rate engine).
  - Real calling-system auth lands in WQ-SEC-011 (mTLS + ES256 JWT).
Until those land, every action denied. Caller-side fail-closed default (§2.4)
is honoured by returning a verdict of "deny" with explicit reason.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class DynamicTraceEntry:
    """Single trace entry on a dynamic-path verdict (mirrors ConditionTraceEntry)."""

    condition_id: str
    satisfied: bool
    reason: str


@dataclass(frozen=True)
class DynamicVerdict:
    """Verdict for a single ActionRequest.

    Mirrors AdmissionPipelineResult (admitted/rejection_reason/gate_failed)
    and EVFAdmissibilityResult (trace tuple) so a future unified
    AdmissibilityVerdict (WQ-SEC-013) can merge all three shapes.
    """

    admitted: bool
    verdict: str  # one of "admit" | "deny" | "require_witness"
    rejection_reason: str
    gate_failed: int | None
    trace: Tuple[DynamicTraceEntry, ...]


def evaluate(action_type: str, calling_system_id: str) -> DynamicVerdict:
    """Always-deny evaluation for the smoke skeleton.

    WQ-SEC-008 (sampling rate) + WQ-SEC-011 (calling-system auth) provide
    the real evaluation surface; the smoke skeleton denies all actions and
    records the deferral as the rejection_reason so the contract round-trip
    can be proven without the deferred surface.
    """
    trace = (
        DynamicTraceEntry(
            condition_id="smoke_always_deny",
            satisfied=False,
            reason=(
                "WQ-SEC-004 smoke skeleton: always-deny pending "
                "WQ-SEC-008 sampling-rate engine + WQ-SEC-011 calling-system auth"
            ),
        ),
    )
    return DynamicVerdict(
        admitted=False,
        verdict="deny",
        rejection_reason="smoke_skeleton_always_deny",
        gate_failed=0,
        trace=trace,
    )
