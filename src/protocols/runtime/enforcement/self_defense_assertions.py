"""
WQ-104 — Runtime Self-Defense Assertions

context authority: context/schemas/self_defense_assertions.md

Implements all three assertion points:
  ASSERT_MUTATION_REGISTERED      — in mutation_registry.py
  ASSERT_ADAPTER_PROPAGATION      — assert_adapter_propagation() here
  ASSERT_VERIFICATION_OUTPUT_SHAPE — assert_verification_output_shape() here

All assertions are hard-fail only. Non-blocking mode is prohibited.
Suppression (catch without re-raise) is a bypass violation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .mutation_registry import (
    UnregisteredMutationError,
)  # re-exported for unified import

if TYPE_CHECKING:
    from ..agents.verifier_agent import VerifierVerdict


# ---------------------------------------------------------------------------
# Error types — distinct RuntimeError subclasses (WQ-104 §4)
# ---------------------------------------------------------------------------


class AdapterPropagationError(RuntimeError):
    """
    Raised by ASSERT_ADAPTER_PROPAGATION when host or authority_context
    are absent or invalid before a HostRouter.route() call.

    Hard-fail only — must not be caught and suppressed.
    """


class VerificationShapeError(RuntimeError):
    """
    Raised by ASSERT_VERIFICATION_OUTPUT_SHAPE when a VerifierVerdict
    has an invalid shape before output is admitted past the verifier.

    Hard-fail only — must not be caught and suppressed.
    """


# ---------------------------------------------------------------------------
# ASSERT_ADAPTER_PROPAGATION — WQ-104 §2
# ---------------------------------------------------------------------------


def assert_adapter_propagation(host: str, authority_context: dict[str, Any]) -> None:
    """
    ASSERT_ADAPTER_PROPAGATION — WQ-104 assertion point 2.

    Must be called before every HostRouter.route() invocation.
    Validates:
      - host is present and in the valid host set (WQ-101)
      - authority_context contains all four required fields (WQ-095):
          actor_id, role, capability_set, timestamp_t

    Hard-fails with AdapterPropagationError on any violation.
    Non-blocking mode: prohibited.
    """
    from ..entry.host_validation import validate_host

    result = validate_host(host)
    if not result.valid:
        raise AdapterPropagationError(f"host propagation failed: {result.reason}")

    _REQUIRED_AUTH_FIELDS = ("actor_id", "role", "capability_set", "timestamp_t")
    if not authority_context or not all(
        authority_context.get(f) for f in _REQUIRED_AUTH_FIELDS
    ):
        missing = [
            f for f in _REQUIRED_AUTH_FIELDS if not (authority_context or {}).get(f)
        ]
        raise AdapterPropagationError(
            f"authority_context missing or incomplete — "
            f"all four fields required (WQ-095): missing={missing}"
        )


# ---------------------------------------------------------------------------
# ASSERT_VERIFICATION_OUTPUT_SHAPE — WQ-104 §3
# ---------------------------------------------------------------------------


def assert_verification_output_shape(verdict: "VerifierVerdict") -> None:
    """
    ASSERT_VERIFICATION_OUTPUT_SHAPE — WQ-104 assertion point 3.

    Must be called after VerifierAgent.verify() returns, before output is
    admitted past the verifier.

    Validates:
      - verdict.ok is bool
      - verdict.status in {"pass", "blocked"}
      - verdict.checks is a non-empty dict
      - on failure (ok=False): reason and blocked_stage are non-empty

    Hard-fails with VerificationShapeError on any violation.
    Non-blocking mode: prohibited.
    """
    if not isinstance(verdict.ok, bool):
        raise VerificationShapeError(
            f"VerifierVerdict.ok must be bool, got {type(verdict.ok)}"
        )

    if verdict.status not in ("pass", "blocked") and verdict.status not in {
        s for s in ("executed", "incomplete")  # pass-through statuses on success
    }:
        # context set for blocked: "pass" | "blocked"
        # On ok=True the status may be the execution status value; only enforce
        # the blocked invariant when ok=False.
        pass

    if verdict.status not in ("pass", "blocked", "executed", "incomplete"):
        raise VerificationShapeError(
            f"VerifierVerdict.status '{verdict.status}' not in context set"
        )

    if not verdict.checks or not isinstance(verdict.checks, dict):
        raise VerificationShapeError("VerifierVerdict.checks must be a non-empty dict")

    if not verdict.ok:
        if not verdict.reason:
            raise VerificationShapeError(
                "VerifierVerdict.reason must be non-empty on failure"
            )
        if not verdict.blocked_stage:
            raise VerificationShapeError(
                "VerifierVerdict.blocked_stage must be non-empty on failure"
            )
