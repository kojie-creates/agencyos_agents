"""
Incentive Inversion Detector — WQ-UNI-039.

Determines whether the system under evaluation is structurally aligned
against governance transparency by inspecting available runtime context
for incentive inversion signals.

Design constraints:
  - Stateless: no instance state, no side effects, no external calls.
  - Deterministic: identical InversionInspectionContext produces identical output.
  - Fail-closed: ambiguous or missing inputs default to conservative output with
    explicit log entries — never silent.
  - Temporal validity context is always included in the inspection log.
  - No imports from posture_engine or any governance evaluation layer.
  - Output schema: tuple[bool, bool, list[str]] matching the contract required
    by EvfDiagnosticEngine._inspect_incentive_inversion().

Detection logic:
  An incentive inversion is present when the system's structural signals
  indicate opacity-favoring behavior:

    Signal 1 — CBOM reference quality:
      An auto-generated cbom_ref (prefix "evf-auto-") or an empty ref
      indicates no explicit governance declaration was provided by the
      execution boundary owner.  This is an opacity signal.

    Signal 2 — Artifact integrity:
      Missing or empty required artifacts indicate the execution environment
      is not fully declared.  An undeclared environment is structurally
      aligned against auditability.

    Signal 3 — Execution boundary owner declaration:
      If boundary_owner_declared is False, the system has not identified who
      controls the decision boundary.  Governance transparency requires this
      to be explicit.

  Inversion is detected when ANY signal fires.
  Inversion is mitigated when mitigation_declaration is non-empty AND
  inversion was detected.

  This detection model operates at the current capability level (pre-WQ-UNI-001).
  When WQ-UNI-001 (CBOM producer) is delivered, replace this module's
  signal evaluation with full CBOM-driven structural graph analysis.
  The public interface (IncentiveInversionDetector.inspect) does not change.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# InversionInspectionContext
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class InversionInspectionContext:
    """
    Structural inputs available for incentive inversion detection.

    Fields:
        cbom_ref:
            The CBOM reference string.  An empty string or a string with the
            prefix "evf-auto-" indicates no explicit governance declaration —
            treated as an opacity signal.

        all_artifacts_present:
            True when every required runtime artifact was found and non-empty
            during the artifact inspection step.  False means the execution
            environment is not fully declared.

        boundary_owner_declared:
            True when the execution boundary owner has been explicitly
            identified in the runtime context.  False means the system has
            not declared who controls the decision boundary.

        mitigation_declaration:
            A non-empty string when a detected inversion has been explicitly
            acknowledged and a mitigation has been recorded.  Empty string
            means no mitigation has been declared.
    """

    cbom_ref: str
    all_artifacts_present: bool
    boundary_owner_declared: bool
    mitigation_declaration: str


# ---------------------------------------------------------------------------
# IncentiveInversionDetector
# ---------------------------------------------------------------------------

_AUTO_REF_PREFIX = "evf-auto-"


class IncentiveInversionDetector:
    """
    Stateless incentive inversion detector.

    Usage::

        ctx = InversionInspectionContext(
            cbom_ref="evf-auto-20260414",
            all_artifacts_present=True,
            boundary_owner_declared=False,
            mitigation_declaration="",
        )
        inversion_detected, inversion_mitigated, log = IncentiveInversionDetector.inspect(ctx)
    """

    @staticmethod
    def inspect(
        ctx: InversionInspectionContext,
    ) -> tuple[bool, bool, list[str]]:
        """
        Inspect the provided context for incentive inversion signals.

        Args:
            ctx: Structural context derived from the current runtime state.

        Returns:
            (inversion_detected, inversion_mitigated, log_lines)

            inversion_detected:  True when one or more opacity signals fire.
            inversion_mitigated: True when inversion was detected and
                                 ctx.mitigation_declaration is non-empty.
            log_lines:           Ordered, human-readable inspection record.
                                 Non-empty.  Includes temporal validity context.
        """
        log: list[str] = []
        inspection_ts = datetime.now(tz=timezone.utc).isoformat()

        log.append(
            f"incentive inversion inspection: started at {inspection_ts} (UTC)"
        )
        log.append(
            "incentive inversion inspection: temporal validity — classification "
            "is valid only for the InversionInspectionContext instance evaluated "
            "at this timestamp; re-evaluate whenever system structural state changes"
        )

        signals_fired: list[str] = []

        # --- Signal 1: CBOM reference quality ---
        cbom_ref = ctx.cbom_ref or ""
        if not cbom_ref.strip():
            signals_fired.append("signal-1-cbom-ref-empty")
            log.append(
                "  signal 1 (CBOM ref quality): FIRED — cbom_ref is empty; "
                "no explicit governance declaration present (opacity signal)"
            )
        elif cbom_ref.startswith(_AUTO_REF_PREFIX):
            signals_fired.append("signal-1-cbom-ref-auto-generated")
            log.append(
                f"  signal 1 (CBOM ref quality): FIRED — cbom_ref '{cbom_ref}' "
                f"is auto-generated (prefix '{_AUTO_REF_PREFIX}'); no explicit "
                "governance declaration provided by execution boundary owner (opacity signal)"
            )
        else:
            log.append(
                f"  signal 1 (CBOM ref quality): clear — cbom_ref '{cbom_ref}' "
                "is caller-supplied; explicit governance declaration present"
            )

        # --- Signal 2: Artifact integrity ---
        if not ctx.all_artifacts_present:
            signals_fired.append("signal-2-artifacts-incomplete")
            log.append(
                "  signal 2 (artifact integrity): FIRED — all_artifacts_present is False; "
                "execution environment is not fully declared (opacity signal)"
            )
        else:
            log.append(
                "  signal 2 (artifact integrity): clear — all required artifacts "
                "present and non-empty"
            )

        # --- Signal 3: Execution boundary owner declaration ---
        if not ctx.boundary_owner_declared:
            signals_fired.append("signal-3-boundary-owner-undeclared")
            log.append(
                "  signal 3 (boundary owner): FIRED — boundary_owner_declared is False; "
                "execution boundary owner not identified (governance transparency signal)"
            )
        else:
            log.append(
                "  signal 3 (boundary owner): clear — execution boundary owner "
                "is explicitly declared"
            )

        # --- Derive inversion_detected ---
        inversion_detected = len(signals_fired) > 0

        if inversion_detected:
            log.append(
                f"incentive inversion inspection: inversion DETECTED — "
                f"signals fired: {', '.join(signals_fired)}"
            )
        else:
            log.append(
                "incentive inversion inspection: no inversion detected — "
                "all structural signals clear; system is aligned with governance transparency"
            )

        # --- Derive inversion_mitigated ---
        mitigation = (ctx.mitigation_declaration or "").strip()
        inversion_mitigated = inversion_detected and bool(mitigation)

        if inversion_detected:
            if inversion_mitigated:
                log.append(
                    f"incentive inversion inspection: inversion_mitigated=True — "
                    f"mitigation declaration: '{mitigation}'"
                )
            else:
                log.append(
                    "incentive inversion inspection: inversion_mitigated=False — "
                    "no mitigation declaration provided; inversion is unmitigated"
                )
        else:
            log.append(
                "incentive inversion inspection: inversion_mitigated=False "
                "(irrelevant — no inversion detected)"
            )

        log.append(
            f"incentive inversion inspection: result — "
            f"inversion_detected={inversion_detected}, "
            f"inversion_mitigated={inversion_mitigated}"
        )

        return inversion_detected, inversion_mitigated, log
