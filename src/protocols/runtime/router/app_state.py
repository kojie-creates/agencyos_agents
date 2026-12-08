#!/usr/bin/env python3
"""
InnerLight AppState — explicit shared runtime context object.

WQ-044: Formalizes the 4 observable gate-chain fields that were previously
scattered as implicit HostRouter instance state.

PermissionDecision is co-located here (moved from host_router.py, WQ-044)
to prevent a circular import: AppState holds a PermissionDecision field,
so both types must live in the same module or a module that host_router.py
imports from (not the other way around).

Read/write boundary (v2 — WQ-093):
  - HostRouter: authorized writer (runtime.router.host_router)
  - AdmissibilityClosureGuard: authorized writer (runtime.admissibility.admissibility_closure)
  - All other callers: read-only; mutation raises BoundaryViolationError at runtime
  - Test fixtures: exempt (write during __init__ is always permitted)
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Literal, TYPE_CHECKING

if TYPE_CHECKING:
    from ..skills.skill_loader import SkillMetadata
    from ..signal.continuation_validator import ExperimentRecord, ContinuationVerdict


@dataclass(frozen=True)
class IntegritySnapshot:
    """
    WQ-053 — Point-in-time capture of execution identity fields.

    Used to compare what was approved to run against what actually left.

    Fields:
        command_name:      The command slug at the capture point.
        active_skill_name: Name of the active skill at capture time, or None.
        response_hash:     SHA-256 hex digest of response_text at outbound
                           capture time. None for the approved snapshot (no
                           response exists before execution).
    """

    command_name: str
    active_skill_name: str | None
    response_hash: str | None


@dataclass(frozen=True)
class IntegrityResult:
    """
    WQ-053 — Outcome of a send-time integrity comparison.

    status:          "pass"  — approved and outbound snapshots match
                     "fail"  — mismatch detected between approved and outbound
                     "skip"  — no comparison run (non-command route, or
                               command blocked before execution)
    mismatch_fields: Names of fields that differed. Empty for pass or skip.
    approved:        Snapshot captured after gates cleared, pre-execution.
    outbound:        Snapshot captured after execution, pre-return.
    """

    status: Literal["pass", "fail", "skip"]
    mismatch_fields: tuple[str, ...]
    approved: IntegritySnapshot
    outbound: IntegritySnapshot


@dataclass(frozen=True)
class AdmissibilityResult:
    """
    WQ-067 — Result of an admissibility gate evaluation.

    admissible: True when the action may proceed; False when blocked.
    reason:     Always populated. Explains the decision.
    """

    admissible: bool
    reason: str


@dataclass(frozen=True)
class DenialRecord:
    """
    WQ-148 — Denial artifact emitted at every blocked bind transition.

    Produced exclusively by _emit_denial_record() on every path where
    admissibility resolves to inadmissible or unresolved. Stored on AppState
    as last_denial_record for observability and enforcement verification.

    Invariants enforced by every blocked path:
        token_issued:           Always False. No token is issued for blocked transitions.
        execution_path_entered: Always False. No execution path is entered on block.

    Fields:
        bind_site:      Identifies the execution path where blocking occurred.
                        One of: pre_routing | commit_boundary_command_followup |
                        commit_boundary_system_query | commit_boundary_general_conversation |
                        dispatch_choke | dispatch_attestation
        admissibility:  The outcome that triggered the denial.
                        One of: inadmissible | unresolved
        reason:         Forwarded from AdmissibilityResult.reason or block reason string.
        token_issued:           Always False.
        execution_path_entered: Always False.
    """

    bind_site: str
    admissibility: str  # "inadmissible" | "unresolved"
    reason: str
    token_issued: bool = False
    execution_path_entered: bool = False


@dataclass(frozen=True)
class PermissionDecision:
    """
    WQ-043 — Result of a permission_check() evaluation.
    Moved from host_router.py (WQ-044) to resolve potential circular import.

    decision:  context permission state. One of:
               "allow" — proceed with dispatch
               "deny"  — block; reason carries the explicit rejection
               "ask"   — blocks execution until explicit user confirmation
                         (WQ-076). Router surfaces a confirmation request
                         and waits for user response on the next turn.
    reason:    Always populated. Explains the decision.
    tool_name: The command/tool that was evaluated.
    """

    decision: Literal["allow", "deny", "ask"]
    reason: str
    tool_name: str


@dataclass(frozen=True)
class PendingConfirmation:
    """
    WQ-076 — Pending `ask` confirmation state.

    Created when permission_check() returns decision="ask".
    Stored in AppState.pending_confirmation until the user responds
    or the turn window expires (fail-closed).

    Fields:
        tool_name:       Command awaiting confirmation.
        reason:          Why confirmation was requested.
        requested_at_turn: Turn number when confirmation was requested.
        raw_input:       Original user input that triggered the command.
        args_text:       Parsed arguments for the command.
    """

    tool_name: str
    reason: str
    requested_at_turn: int
    raw_input: str
    args_text: str


@dataclass(frozen=True)
class AttestationPayload:
    """
    WQ-069 — Commit attestation proof object.

    Produced exclusively by the commit boundary gate pass path.
    Required on every _dispatch() call. No default or inferred attestation.
    Consumed (cleared to None) inside _dispatch() after validation.

    Fields map to Commit-Bound Contract v0.2 admissibility conditions:
        attester              → Authority Validity (condition 1)
        turn_class            → Causal Provenance (condition 2)
        resolved_provider     → Causal Provenance (condition 2)
        admissibility_reason  → Causal Integrity (condition 3)
        dispatch_sequence     → Time-of-Resolution Consistency (condition 6)
    """

    attester: str  # required: "commit_boundary_gate"
    turn_class: str  # required: non-empty; matches active turn
    resolved_provider: str  # required: non-empty; matches _dispatch() provider arg
    admissibility_reason: str  # required: non-empty; from AdmissibilityResult.reason
    dispatch_sequence: int  # required: > 0; strictly greater than last consumed


# WQ-093 — Authorized AppState mutation modules.
# Only these modules may write to AppState fields at runtime.
# Violations raise BoundaryViolationError immediately.
_BOUNDARY_WRITERS: frozenset[str] = frozenset(
    {
        "runtime.router.host_router",
        "runtime.admissibility.admissibility_closure",
    }
)

# Internal control fields exempt from boundary enforcement.
# _test_mode is included so that __setattr__ does not intercept it — it is
# set only during dataclass __init__ (init window) and must not be writable
# after that. The exemption here ensures the guard itself doesn't crash when
# inspecting _test_mode during __setattr__ evaluation.
_BOUNDARY_EXEMPT_FIELDS: frozenset[str] = frozenset(
    {
        "_initializing",
        "_test_mode",
    }
)


class BoundaryViolationError(RuntimeError):
    """
    WQ-093 — Raised when an unauthorized module attempts to mutate AppState.

    AppState mutation is restricted to authorized writers defined in
    _BOUNDARY_WRITERS. Any write from outside that set raises this error.
    """


@dataclass
class AppState:
    """
    WQ-044 — Explicit shared runtime context for the InnerLight gate chain.

    Contains the 4 observable fields needed by the permission gate,
    skill gate, execution dispatch, and /debug surface.

    Fields:
        runtime_run_id:           Session-unique run identifier.
        command_mode_active:      Execution lock; True during _route_command().
                                  Prevents mid-execution fallback to conversation
                                  routing (command_router.md section 11).
        active_skill:             Current skill context for per-skill tool gating.
                                  None → unrestricted dispatch (default, backward
                                  compatible). Mutated only via
                                  HostRouter.set_active_skill() /
                                  HostRouter.clear_active_skill().
        last_permission_decision: Most recent permission_check() result.
                                  None until the first command is routed this
                                  session.
    """

    runtime_run_id: str
    command_mode_active: bool = False
    active_skill: "SkillMetadata | None" = field(default=None)
    last_permission_decision: "PermissionDecision | None" = field(default=None)

    # WQ-053 — Most recent send-time integrity check result.
    # None until first gate-cleared command execution this session.
    # "skip" for non-command routes and commands blocked before execution.
    last_integrity_result: "IntegrityResult | None" = field(default=None)

    # WQ-047 — Signal pipeline cross-turn state.
    # Stores the dominant signal category from the previous general-conversation
    # turn so the signal engine can boost persistence scoring.
    # None until first signal pipeline execution this session.
    prior_signal: str | None = field(default=None)

    # WQ-055 — Active experiment record for continuation validation.
    # Set when a resolve-type response initiates an experiment.
    # Cleared when ContinuationValidator returns terminate_and_recompute.
    # None when no experiment is active.
    active_experiment: "ExperimentRecord | None" = field(default=None)

    # WQ-057 — Most recent continuation verdict from the checkpoint.
    # Persisted so the execution enforcement gate in _route_command() can
    # read it without re-derivation. Set after every continuation checkpoint
    # in _handle_general_conversation(). None until first checkpoint runs.
    last_continuation_verdict: "ContinuationVerdict | None" = field(default=None)

    # WQ-067 — Most recent admissibility gate evaluation result.
    # Updated at every pre-routing and commit-boundary gate evaluation.
    # None until the first route() call this session.
    last_admissibility_result: "AdmissibilityResult | None" = field(default=None)

    # WQ-UNI-3543 — Classification state from the last classified input.
    # Set by host_router.route() after classification gate runs.
    # Contains: classification, source, classified_by, classified_at, lineage_id.
    # Never contains raw input values.
    classification_state: dict | None = field(default=None)

    # WQ-068 — Non-Bypassable Execution Choke Point.
    # One-shot dispatch clearance token. Set to True exclusively by the commit
    # boundary gate pass path immediately before a _dispatch() call.
    # Consumed (reset to False) by _dispatch() itself.
    # _dispatch() fails closed when this is False — execution cannot proceed
    # without explicit gate clearance regardless of call path.
    dispatch_cleared: bool = False

    # WQ-069 — Attestation Enforcement Binding.
    # pending_attestation: proof object produced exclusively by the commit
    # boundary gate pass path, after admissible=True and before
    # dispatch_cleared=True. Consumed (cleared to None) inside _dispatch()
    # after validation. _dispatch() fails closed if None or invalid.
    pending_attestation: "AttestationPayload | None" = field(default=None)

    # WQ-069 — Last consumed dispatch_sequence value.
    # Enforces freshness: incoming attestation.dispatch_sequence must be
    # strictly greater than this. Initialized to 0 (issued sequences start at 1).
    last_consumed_attestation_sequence: int = 0

    # WQ-069 — Monotonic counter for issuing dispatch_sequence values.
    # Incremented at each attestation issuance. First issued sequence = 1.
    attestation_sequence_counter: int = field(default=0)

    # WQ-074 — Context-pressure extraction trigger state.
    # turn_number: monotonically incremented on every route() call.
    # last_extraction_turn: turn_number at which extraction last ran.
    # Used for debounce: extraction skips if turn_number - last_extraction_turn < debounce window.
    turn_number: int = 0
    last_extraction_turn: int = 0

    # WQ-077 — Outcome Boundary state.
    # Tracks the most recent outcome validation verdict for /debug observability.
    # None until first outcome validation runs this session.
    # Values: "release_cleared" | "release_blocked" | None
    last_outcome_validation_verdict: str | None = field(default=None)
    last_outcome_validation_reason: str = ""

    # WQ-076 — `ask` confirmation mechanism state.
    # pending_confirmation: set when permission_check() returns "ask".
    # Cleared on user confirm/deny or turn-window expiry (fail-closed).
    # None when no confirmation is pending.
    pending_confirmation: "PendingConfirmation | None" = field(default=None)

    # WQ-148 — Most recent denial artifact emitted at a blocked bind transition.
    # Set by _emit_denial_record() on every inadmissible or unresolved path.
    # None until first blocked transition this session.
    last_denial_record: "DenialRecord | None" = field(default=None)

    # WQ-149 — Constructor-injected test-mode flag.
    # _test_mode=True permits direct AppState mutation from test fixtures without
    # requiring authorized module position. Not toggleable after construction.
    # Non-observable: absent from repr, comparison, and all runtime/debug surfaces.
    # Replaces the ambient sys.modules/"pytest" check removed by WQ-149.
    # Must be the last field before the control fields so it receives its value
    # during the dataclass __init__ window before __post_init__ closes it.
    _test_mode: bool = field(default=False, init=True, repr=False, compare=False)

    # WQ-093 — Boundary enforcement init flag.
    # True during __init__ only; allows dataclass field initialization
    # from any caller. Set to False by __post_init__.
    _initializing: bool = field(default=True, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Close the init window — all subsequent writes go through __setattr__ guard.
        object.__setattr__(self, "_initializing", False)

    def __setattr__(self, name: str, value: object) -> None:
        # Always allow writes to exempt control fields (_initializing, _test_mode).
        # _test_mode is in _BOUNDARY_EXEMPT_FIELDS so the guard does not intercept
        # it during dataclass __init__. After __post_init__ closes _initializing,
        # any attempt to write _test_mode goes through this branch — which means
        # it is silently allowed by the exempt path. To enforce immutability of
        # _test_mode post-construction, we block it explicitly here.
        if name == "_test_mode":
            # Allow only during the init window (before __post_init__ runs).
            try:
                initializing = object.__getattribute__(self, "_initializing")
            except AttributeError:
                initializing = True  # very early in __init__
            if initializing:
                object.__setattr__(self, name, value)
                return
            # Post-init: _test_mode is frozen. Raise to signal immutability.
            raise BoundaryViolationError(
                "_test_mode cannot be set after AppState construction."
            )

        if name in _BOUNDARY_EXEMPT_FIELDS:
            object.__setattr__(self, name, value)
            return

        # Allow all writes during dataclass __init__.
        if self._initializing:
            object.__setattr__(self, name, value)
            return

        # WQ-149 — Test-mode exemption via constructor-injected flag only.
        if object.__getattribute__(self, "_test_mode"):
            object.__setattr__(self, name, value)
            return

        # Enforce boundary: caller module must be an authorized writer.
        frame = inspect.stack()[1]
        caller_module: str = frame[0].f_globals.get("__name__", "") or ""
        if caller_module not in _BOUNDARY_WRITERS:
            raise BoundaryViolationError(
                f"Unauthorized AppState mutation: module '{caller_module}' "
                f"is not an authorized writer. "
                f"Authorized: {sorted(_BOUNDARY_WRITERS)}. "
                f"Field: '{name}'."
            )
        object.__setattr__(self, name, value)
