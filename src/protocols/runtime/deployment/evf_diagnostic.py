"""
EVF Diagnostic Engine — WQ-UNI-034.

Autonomously inspects runtime system state and derives a CBOMOutput for use
by PreFlightGate.evaluate().  The engine does NOT call PreFlightGate directly;
the caller chains engine.run() → PreFlightGate.evaluate().

Design constraints:
  - Stateless: no instance state, no side effects, no external calls.
  - Deterministic: identical system state produces identical EvfDiagnosticResult.
  - Fail-closed: any uninspectable or missing required artifact → all_inputs_validated=False.
  - No circular imports: imports only CBOMOutput from src.protocols.runtime.deployment.preflight_gate
    and IncentiveInversionDetector from src.protocols.runtime.deployment.incentive_inversion.

Extension point (WQ-UNI-039 delivered):
  _inspect_incentive_inversion() now delegates to IncentiveInversionDetector.inspect()
  with an InversionInspectionContext derived from available runtime state.
  When WQ-UNI-001 (CBOM producer) is delivered, enrich InversionInspectionContext
  with full CBOM-driven structural graph data.  The public interface
  (EvfDiagnosticEngine.run) does not change.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Sequence

from src.protocols.runtime.deployment.incentive_inversion import (
    IncentiveInversionDetector,
    InversionInspectionContext,
)
from src.protocols.runtime.deployment.preflight_gate import CBOMOutput


# ---------------------------------------------------------------------------
# Required runtime artifact paths.
#
# These are the files the engine asserts must exist and be non-empty for
# all_inputs_validated to be True.  Paths are relative to the runtime/
# deployment package directory so the check works regardless of cwd.
# ---------------------------------------------------------------------------

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))

_REQUIRED_ARTIFACTS: tuple[tuple[str, str], ...] = (
    ("preflight_gate.py", os.path.join(_THIS_DIR, "preflight_gate.py")),
    ("evf_diagnostic.py", os.path.join(_THIS_DIR, "evf_diagnostic.py")),
)


# ---------------------------------------------------------------------------
# EvfDiagnosticResult — engine output.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvfDiagnosticResult:
    """
    Output of EvfDiagnosticEngine.run().

    Fields:
        cbom_output:    Derived CBOMOutput ready for PreFlightGate.evaluate().
        inspection_log: Ordered, human-readable record of every inspection step
                        and its outcome.  Non-empty.
        derived_at:     ISO-8601 UTC timestamp of when the inspection ran.
    """

    cbom_output: CBOMOutput
    inspection_log: tuple[str, ...]
    derived_at: str


# ---------------------------------------------------------------------------
# EvfDiagnosticEngine
# ---------------------------------------------------------------------------


class EvfDiagnosticEngine:
    """
    Stateless EVF diagnostic engine.

    Usage::

        result = EvfDiagnosticEngine.run()
        verdict = PreFlightGate.evaluate(result.cbom_output)
        # result.inspection_log contains the full reasoning trace.
    """

    @staticmethod
    def run(cbom_ref: str = "") -> EvfDiagnosticResult:
        """
        Inspect runtime state and derive a CBOMOutput.

        Args:
            cbom_ref: Optional stable identifier for this CBOM instance.
                      When empty or whitespace-only, an auto-ref is generated
                      from the UTC timestamp in the form ``evf-auto-<date>``.

        Returns:
            EvfDiagnosticResult with a fully-populated CBOMOutput and an
            inspection_log documenting every check and its outcome.
        """
        derived_at = datetime.now(tz=timezone.utc).isoformat()
        log: list[str] = []

        # --- Step 1: resolve cbom_ref ---
        if not cbom_ref or not cbom_ref.strip():
            date_str = datetime.now(tz=timezone.utc).strftime("%Y%m%d")
            cbom_ref = f"evf-auto-{date_str}"
            log.append(f"cbom_ref: auto-generated as '{cbom_ref}' (no ref supplied by caller)")
        else:
            log.append(f"cbom_ref: caller-supplied '{cbom_ref}'")

        # --- Step 2: inspect required artifacts ---
        all_inputs_validated, artifact_log = EvfDiagnosticEngine._inspect_artifacts()
        log.extend(artifact_log)

        # --- Step 3: inspect incentive inversion ---
        inversion_detected, inversion_mitigated, inversion_log = (
            EvfDiagnosticEngine._inspect_incentive_inversion(
                cbom_ref=cbom_ref,
                all_artifacts_present=all_inputs_validated,
            )
        )
        log.extend(inversion_log)

        # --- Step 4: summarise ---
        log.append(
            f"summary: all_inputs_validated={all_inputs_validated}, "
            f"incentive_inversion_detected={inversion_detected}, "
            f"inversion_mitigated={inversion_mitigated}"
        )

        cbom = CBOMOutput(
            cbom_ref=cbom_ref,
            all_inputs_validated=all_inputs_validated,
            incentive_inversion_detected=inversion_detected,
            inversion_mitigated=inversion_mitigated,
        )
        return EvfDiagnosticResult(
            cbom_output=cbom,
            inspection_log=tuple(log),
            derived_at=derived_at,
        )

    # -----------------------------------------------------------------------
    # Private inspection methods
    # -----------------------------------------------------------------------

    @staticmethod
    def _inspect_artifacts() -> tuple[bool, list[str]]:
        """
        Check that all required runtime artifact files exist and are non-empty.

        Returns:
            (all_valid, log_lines)
        """
        log: list[str] = []
        all_valid = True

        log.append(
            f"artifact inspection: checking {len(_REQUIRED_ARTIFACTS)} required file(s)"
        )

        for name, path in _REQUIRED_ARTIFACTS:
            if not os.path.isfile(path):
                log.append(f"  MISSING: {name} not found at expected path")
                all_valid = False
            elif os.path.getsize(path) == 0:
                log.append(f"  EMPTY: {name} exists but is zero bytes")
                all_valid = False
            else:
                size = os.path.getsize(path)
                log.append(f"  OK: {name} present ({size} bytes)")

        if all_valid:
            log.append("artifact inspection: all required artifacts present and non-empty → all_inputs_validated=True")
        else:
            log.append("artifact inspection: one or more required artifacts missing or empty → all_inputs_validated=False")

        return all_valid, log

    @staticmethod
    def _inspect_incentive_inversion(
        cbom_ref: str = "",
        all_artifacts_present: bool = False,
    ) -> tuple[bool, bool, list[str]]:
        """
        Determine whether incentive inversion is detected and mitigated.

        Delegates to IncentiveInversionDetector (WQ-UNI-039) with an
        InversionInspectionContext derived from available runtime state.

        At the current capability level (pre-WQ-UNI-001), boundary_owner_declared
        is False because the full CBOM producer has not been delivered.  When
        WQ-UNI-001 lands, pass boundary_owner_declared=True when the CBOM
        explicitly identifies the execution boundary owner.

        Args:
            cbom_ref:              The CBOM reference resolved in Step 1.
            all_artifacts_present: Result of artifact inspection from Step 2.

        Returns:
            (inversion_detected, inversion_mitigated, log_lines)
        """
        ctx = InversionInspectionContext(
            cbom_ref=cbom_ref,
            all_artifacts_present=all_artifacts_present,
            boundary_owner_declared=False,  # requires WQ-UNI-001 to declare
            mitigation_declaration="",      # no mitigation declared at runtime
        )
        return IncentiveInversionDetector.inspect(ctx)
