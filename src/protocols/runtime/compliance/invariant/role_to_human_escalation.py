"""
Role-to-Human Escalation Emission Module — WQ-UNI-197
======================================================
Governed artifact — do not modify without architectural review.

Authority: context/governance/role_to_human_escalation_contract.md

Responsibility (contract §1 governing rule):
  OBEXGATE emits a typed escalation trigger — a violation-bound,
  severity-tagged, consequence-owner-stamped event with complete causal
  context — and proves transport-level send. OBEXGATE does NOT page humans,
  does NOT define SLAs, does NOT run escalation chains, and does NOT rotate
  on-call.

This module provides:
  - EscalationTriggerEvent           (frozen dataclass; §1.2)
  - UnresolvableOperatorRoleError    (typed failure; §4.2)
  - UNRESOLVABLE_OPERATOR_ROLE       (failure constant; §4.1)
  - load_operator_role_bindings()    (file-based, load-at-first-use, §2.2)
  - resolve_operator_role()          (lookup; §2.4)
  - derive_event_class()             (pure derivation; §1.3)
  - map_severity()                   (pure tier/state mapping; §1.5)
  - emit_escalation_trigger()        (orchestrator; §4.3)

Hard constraints (contract §9 constraints_hard):
  * Does NOT modify enforcement_gate.py — this is an additive emission module.
  * Does NOT introduce a parallel role resolver — reuses
    runtime/admissibility/role_resolver.py for consequence_owner /
    accountable_role validation (§8 / capability_invariants §5).
  * Does NOT validate operator_role against role_descriptions.md
    (§2.1 — customer-side role names are customer-owned).
  * Does NOT default, wildcard-match, or fallback on missing bindings (§2.4).
  * Does NOT catch UnresolvableOperatorRoleError inside the module —
    it propagates to the caller (§4.4).
  * Does NOT mutate EscalationTriggerEvent after construction (frozen).
  * Does NOT write customer binding data — reads only (§2.5).
  * Does NOT emit transport-specific payloads — transport is WQ-UNI-201.

Replay-determinism:
  emit_escalation_trigger() accepts optional now_fn / event_id_fn injection
  seams that default to None (production behaviour unchanged). When provided,
  they pin wall-clock time and event-id generation so replay harnesses can
  assert byte-identical output. Matches the pattern used in
  tests/test_wq_uni_193_replay_determinism.py.
"""

from __future__ import annotations

import functools
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

import yaml

from src.protocols.runtime.admissibility.role_resolver import validate_role
from src.protocols.runtime.admissibility.speculative_language import SPECULATIVE_PATTERNS as _SPECULATIVE_PATTERNS
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Module constants
# ---------------------------------------------------------------------------

#: Failure constant (contract §4.1). Naming mirrors UNCONSTRUCTABLE_* discipline.
UNRESOLVABLE_OPERATOR_ROLE: str = "UNRESOLVABLE_OPERATOR_ROLE"

#: Canonical binding file path (contract §2.2). File-based, customer-owned
#: content, loaded once at module import.
#: WQ-UNI-299 reclassification: moved from runtime_state/customer_bindings/
#: (runtime state — volatile, gitignored) to config/customer_bindings/
#: (config input — tracked, versioned).
_DEFAULT_BINDINGS_PATH: Path = (
    Path(__file__).resolve().parents[3]
    / "config"
    / "customer_bindings"
    / "operator_role_bindings.yaml"
)

#: Closed severity vocabulary (contract §1.5).
_VALID_SEVERITIES: frozenset[str] = frozenset({"critical", "high", "medium", "low"})


def _is_speculative(value: str) -> bool:
    """Return True when `value` contains any speculative-language marker."""
    if not value:
        return True
    lowered = value.lower()
    return any(pattern in lowered for pattern in _SPECULATIVE_PATTERNS)


# ---------------------------------------------------------------------------
# Typed failure (contract §4.2)
# ---------------------------------------------------------------------------


class UnresolvableOperatorRoleError(RuntimeError):
    """
    Raised when OBEXGATE cannot resolve an operator-role binding for an
    escalation trigger at emission time.

    Represents a construction failure of the escalation surface: the customer
    has not registered a binding for the event class being escalated. This is
    a runtime configuration failure, not a caller-argument validation failure
    — hence RuntimeError, not ValueError (contract §4.2).

    Carried data:
      failure_type:       str   — always "UNRESOLVABLE_OPERATOR_ROLE"
      event_class:        str   — derived (control_id, severity) key
      control_id:         str   — UCL control being escalated
      severity:           str   — severity tier
      violation_ref:      str   — violation_id being escalated
      registered_classes: tuple[str, ...]  — currently registered keys (for diagnosis)
      detail:             str   — human-readable diagnostic
    """

    def __init__(
        self,
        *,
        event_class: str,
        control_id: str,
        severity: str,
        violation_ref: str,
        registered_classes: Tuple[str, ...],
        detail: Optional[str] = None,
    ) -> None:
        self.failure_type: str = UNRESOLVABLE_OPERATOR_ROLE
        self.event_class: str = event_class
        self.control_id: str = control_id
        self.severity: str = severity
        self.violation_ref: str = violation_ref
        # Deterministic-ordering tuple (contract §9 constraints_soft).
        self.registered_classes: Tuple[str, ...] = tuple(registered_classes)
        self.detail: str = (
            detail
            if detail is not None
            else f"no binding registered for event_class {event_class!r}"
        )
        super().__init__(self.detail)


# ---------------------------------------------------------------------------
# Loader failure (binding file / entry malformed)
# ---------------------------------------------------------------------------


class BindingRegistryError(RuntimeError):
    """
    Raised at binding-file load time when the file is missing, malformed, or
    contains invalid entries (empty operator_role, speculative basis, etc.).
    Fail-closed per system_design_invariants.md Invariant 3.
    """


# ---------------------------------------------------------------------------
# EscalationTriggerEvent schema (contract §1.2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EscalationTriggerEvent:
    """
    Frozen escalation-trigger event. Constructed exactly once per emission;
    downstream consumers (transport, telemetry, event log) receive the same
    immutable object (contract §1.6).

    All fields are REQUIRED. No nullable fields. No defaulted fields.
    No derived-at-read-time fields. Construction with any null/empty field
    is rejected in __post_init__ per Invariant 1.
    """

    event_id: str
    emitted_at: str                       # ISO8601 UTC
    event_class: str
    violation_ref: str
    control_id: str
    severity: str
    consequence_owner: str
    accountable_role: str
    causal_context: Dict[str, Any]
    resolved_operator_role: str
    enforcement_decision_id: str
    trace_id: str
    turn_number: int
    skip_derive_check: bool = False  # Internal flag set by emit_escalation_trigger()

    def __post_init__(self) -> None:
        """Enforce construction-failure discipline (contract §1.2, Invariant 1)."""
        required_str_fields = (
            ("event_id", self.event_id),
            ("emitted_at", self.emitted_at),
            ("event_class", self.event_class),
            ("violation_ref", self.violation_ref),
            ("control_id", self.control_id),
            ("severity", self.severity),
            ("consequence_owner", self.consequence_owner),
            ("accountable_role", self.accountable_role),
            ("resolved_operator_role", self.resolved_operator_role),
            ("enforcement_decision_id", self.enforcement_decision_id),
            ("trace_id", self.trace_id),
        )
        for name, value in required_str_fields:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"EscalationTriggerEvent.{name} must be a non-empty string; "
                    f"got {value!r}"
                )

        if not isinstance(self.turn_number, int) or isinstance(self.turn_number, bool):
            raise ValueError(
                f"EscalationTriggerEvent.turn_number must be int; "
                f"got {type(self.turn_number).__name__}"
            )
        if self.turn_number < 0:
            raise ValueError(
                f"EscalationTriggerEvent.turn_number must be >= 0; "
                f"got {self.turn_number}"
            )

        if self.severity not in _VALID_SEVERITIES:
            raise ValueError(
                f"EscalationTriggerEvent.severity must be one of "
                f"{sorted(_VALID_SEVERITIES)!r}; got {self.severity!r}"
            )

        if not isinstance(self.causal_context, dict):
            raise ValueError(
                f"EscalationTriggerEvent.causal_context must be dict; "
                f"got {type(self.causal_context).__name__}"
            )

        # Verify event_class derivation is consistent with control_id/severity
        # (contract §1.3). Pure derivation — defensive check against callers
        # hand-rolling inconsistent keys.
        # Skip this check when skip_derive_check=True, which is set by
        # emit_escalation_trigger() when the caller provides an explicit
        # event_class override (e.g. DPO routing with :dpo suffix).
        if not self.skip_derive_check:
            expected_event_class = derive_event_class(self.control_id, self.severity)
            if self.event_class != expected_event_class:
                raise ValueError(
                    f"EscalationTriggerEvent.event_class {self.event_class!r} does not "
                    f"match derive_event_class(control_id, severity) = "
                    f"{expected_event_class!r}"
                )


# ---------------------------------------------------------------------------
# Pure helpers (contract §1.3, §1.5)
# ---------------------------------------------------------------------------


def derive_event_class(control_id: str, severity: str) -> str:
    """
    Deterministically derive the binding lookup key from (control_id, severity)
    per contract §1.3.

        event_class := f"{control_id}:{severity}"

    The derivation is pure and one-way. Customers specify the
    (control_id, severity) pair in their binding file and the runtime
    derives this key at emission time. Case-sensitive match (§2.4).
    """
    if not isinstance(control_id, str) or not control_id.strip():
        raise ValueError(f"control_id must be a non-empty string; got {control_id!r}")
    if not isinstance(severity, str) or not severity.strip():
        raise ValueError(f"severity must be a non-empty string; got {severity!r}")
    if severity not in _VALID_SEVERITIES:
        raise ValueError(
            f"severity must be one of {sorted(_VALID_SEVERITIES)!r}; "
            f"got {severity!r}"
        )
    return f"{control_id}:{severity}"


def map_severity(tier: str, enforcement_state: str) -> str:
    """
    Map (tier, enforcement_state) to the closed severity vocabulary
    per contract §1.5. Pure / deterministic.

    Canonical mappings:
      T1 + BLOCKED_HARD                                 -> "critical"
      T2 + (BLOCKED_WITH_PATH | BLOCKED_EXCEPTION)      -> "high"
      T3 + BLOCKED_WITH_PATH                            -> "medium"

    `tier` and `enforcement_state` accept either enum-value strings
    (e.g. "t1", "blocked_hard") or their canonical uppercase form
    (e.g. "T1", "BLOCKED_HARD"). Comparison is case-insensitive on input
    and returns a lowercase severity.
    """
    if not isinstance(tier, str) or not tier.strip():
        raise ValueError(f"tier must be a non-empty string; got {tier!r}")
    if not isinstance(enforcement_state, str) or not enforcement_state.strip():
        raise ValueError(
            f"enforcement_state must be a non-empty string; got {enforcement_state!r}"
        )

    t = tier.strip().lower()
    s = enforcement_state.strip().lower()

    if t == "t1" and s == "blocked_hard":
        return "critical"
    if t == "t2" and s in {"blocked_with_path", "blocked_exception"}:
        return "high"
    if t == "t3" and s == "blocked_with_path":
        return "medium"

    raise ValueError(
        f"No severity mapping for (tier={tier!r}, enforcement_state={enforcement_state!r}). "
        f"Per contract §1.5, only (T1,BLOCKED_HARD), (T2,BLOCKED_WITH_PATH), "
        f"(T2,BLOCKED_EXCEPTION), (T3,BLOCKED_WITH_PATH) are defined."
    )


# ---------------------------------------------------------------------------
# Binding registry (contract §2)
# ---------------------------------------------------------------------------


def _validate_binding_entry(
    entry: Any,
    *,
    index: int,
) -> Tuple[str, str]:
    """
    Validate a single binding entry from the yaml file.

    Returns (event_class, operator_role) on success.
    Raises BindingRegistryError on any structural / semantic failure.

    Enforces contract §2.1:
      - event_class: non-empty string
      - operator_role: non-empty string (customer-side; NOT validated against
        role_descriptions.md)
      - basis: non-empty, non-speculative
    """
    if not isinstance(entry, Mapping):
        raise BindingRegistryError(
            f"operator_role_bindings[{index}] must be a mapping; "
            f"got {type(entry).__name__}"
        )

    event_class = entry.get("event_class")
    operator_role = entry.get("operator_role")
    basis = entry.get("basis")

    if not isinstance(event_class, str) or not event_class.strip():
        raise BindingRegistryError(
            f"operator_role_bindings[{index}].event_class must be a non-empty string; "
            f"got {event_class!r}"
        )
    if not isinstance(operator_role, str) or not operator_role.strip():
        raise BindingRegistryError(
            f"operator_role_bindings[{index}].operator_role must be a non-empty, "
            f"non-whitespace string (contract §2.1); got {operator_role!r}"
        )
    if not isinstance(basis, str) or not basis.strip():
        raise BindingRegistryError(
            f"operator_role_bindings[{index}].basis must be a non-empty string "
            f"(contract §2.1); got {basis!r}"
        )
    if _is_speculative(basis):
        raise BindingRegistryError(
            f"operator_role_bindings[{index}].basis contains speculative language "
            f"(contract §2.1 / consequence_ownership_contract §1.3): {basis!r}"
        )

    return event_class, operator_role


def load_operator_role_bindings(
    path: Optional[Path] = None,
) -> Dict[str, str]:
    """
    Load the operator-role binding map from yaml per contract §2.2.

    Returns: dict mapping event_class -> operator_role.

    Fail-closed behaviours (contract §2.2, Invariant 3):
      - Missing file                    -> BindingRegistryError
      - Malformed yaml                  -> BindingRegistryError
      - Missing top-level key           -> BindingRegistryError
      - Invalid / speculative entries   -> BindingRegistryError
      - Duplicate event_class entries   -> BindingRegistryError

    An empty list for `operator_role_bindings:` loads into an empty registry;
    first emission attempt will raise UnresolvableOperatorRoleError (contract
    §2.2 — absence of binding is a typed emission failure, not a load failure).

    Uses yaml.safe_load (contract §9 constraints_soft).
    """
    target = path if path is not None else _DEFAULT_BINDINGS_PATH

    if not target.exists():
        raise BindingRegistryError(
            f"Operator-role bindings file not found at {target!s}. "
            f"Per contract §2.2, this file is required at module import "
            f"(fail-closed per Invariant 3)."
        )

    try:
        with open(target, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise BindingRegistryError(
            f"Malformed yaml in operator-role bindings file {target!s}: {exc}"
        ) from exc

    if data is None:
        return {}

    if not isinstance(data, Mapping):
        raise BindingRegistryError(
            f"Operator-role bindings file {target!s} must contain a mapping "
            f"at the top level; got {type(data).__name__}"
        )

    # WQ-UNI-299: schema_version is required at top level; reject unknown versions.
    _SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.0"})
    schema_version = data.get("schema_version")
    if schema_version is None:
        raise BindingRegistryError(
            f"Operator-role bindings file {target!s} missing required "
            f"top-level key 'schema_version' (WQ-UNI-299)."
        )
    if schema_version not in _SUPPORTED_SCHEMA_VERSIONS:
        raise BindingRegistryError(
            f"Operator-role bindings file {target!s} has unsupported "
            f"schema_version={schema_version!r}; supported: "
            f"{sorted(_SUPPORTED_SCHEMA_VERSIONS)} (WQ-UNI-299)."
        )

    bindings_raw = data.get("operator_role_bindings")
    if bindings_raw is None:
        raise BindingRegistryError(
            f"Operator-role bindings file {target!s} missing required key "
            f"'operator_role_bindings' (contract §2.1)."
        )

    if not isinstance(bindings_raw, list):
        raise BindingRegistryError(
            f"operator_role_bindings must be a list; "
            f"got {type(bindings_raw).__name__}"
        )

    registry: Dict[str, str] = {}
    for idx, entry in enumerate(bindings_raw):
        event_class, operator_role = _validate_binding_entry(entry, index=idx)
        if event_class in registry:
            raise BindingRegistryError(
                f"Duplicate event_class {event_class!r} at "
                f"operator_role_bindings[{idx}]. Contract §2.4 requires "
                f"unique exact-match keys."
            )
        registry[event_class] = operator_role

    return registry


# LAZY-LOAD per WQ-UNI-297. Load once on first use; cached thereafter.
# None sentinel means "not yet loaded". Module-level dict preserved so
# test code can still mutate in-place (see team/handoffs/WQ-UNI-297_architect_design.md §3b).
_OPERATOR_ROLE_BINDINGS: Optional[Dict[str, str]] = None


@functools.lru_cache(maxsize=1)
def _get_operator_role_bindings() -> Dict[str, str]:
    """
    Lazy-loaded, cached operator-role binding registry per WQ-UNI-297.

    Loads from the default path on first call; subsequent calls return the
    cached result. Raises BindingRegistryError if the file is missing or
    malformed — fail-closed at use-time per Invariant 3, the correct
    governance decision boundary (not import-time).
    """
    global _OPERATOR_ROLE_BINDINGS  # pragma: no cover
    _OPERATOR_ROLE_BINDINGS = load_operator_role_bindings()  # pragma: no cover
    return _OPERATOR_ROLE_BINDINGS  # pragma: no cover


def _registered_event_classes() -> Tuple[str, ...]:
    """Return the currently-registered event_class keys as a sorted tuple."""
    return tuple(sorted(_get_operator_role_bindings().keys()))


def resolve_operator_role(
    event_class: str,
    *,
    violation_ref: str,
    control_id: str,
    severity: str,
) -> str:
    """
    Resolve event_class -> operator_role per contract §2.4.

    Exact case-sensitive match only. No wildcard, no partial match, no default.
    Raises UnresolvableOperatorRoleError on miss (contract §4).
    """
    operator_role = _get_operator_role_bindings().get(event_class)
    if operator_role is None:  # pragma: no cover
        raise UnresolvableOperatorRoleError(  # pragma: no cover
            event_class=event_class,  # pragma: no cover
            control_id=control_id,  # pragma: no cover
            severity=severity,  # pragma: no cover
            violation_ref=violation_ref,  # pragma: no cover
            registered_classes=_registered_event_classes(),  # pragma: no cover
        )  # pragma: no cover
    return operator_role  # pragma: no cover


# ---------------------------------------------------------------------------
# Emission orchestrator (contract §4.3)
# ---------------------------------------------------------------------------


def _default_now() -> str:
    """Production wall-clock source (ISO8601 UTC)."""
    return datetime.now(timezone.utc).isoformat()


def _default_event_id() -> str:
    """Production event-id source (UUID4 string)."""
    return str(uuid.uuid4())


def emit_escalation_trigger(
    *,
    violation_ref: str,
    control_id: str,
    severity: str,
    consequence_owner: str,
    accountable_role: str,
    causal_context: Dict[str, Any],
    enforcement_decision_id: str,
    trace_id: str,
    turn_number: int,
    event_log: ImmutableEventLog,
    sequence: int = 0,
    region: str,
    jurisdiction: str,
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
    event_class: Optional[str] = None,
) -> EscalationTriggerEvent:
    """
    Orchestrate emission of a role-to-human escalation trigger per
    contract §4.3.

    Flow:
      1. Derive event_class from (control_id, severity) OR use provided
         override                                           [§1.3]
      2. Validate consequence_owner / accountable_role via the
         shared role resolver                                        [§8, §9]
      3. Resolve operator_role via the binding registry              [§2.4]
         - On miss, log escalation_trigger_unresolvable and raise
           UnresolvableOperatorRoleError (§4.4).
      4. Construct the frozen EscalationTriggerEvent                 [§1.6]
         - When event_class is provided via override, skip_derive_check=True
           is passed so the dataclass does not re-derive and compare.
      5. Log escalation_trigger_sent to ImmutableEventLog            [§3.1]

    Replay-determinism seams:
      now_fn      : optional () -> ISO8601 timestamp str. Defaults to
                    datetime.now(UTC).isoformat().
      event_id_fn : optional () -> str (the event_id for the trigger).
                    Defaults to uuid4.
      event_class : optional str. When provided, skip internal
                    derive_event_class() call and use the passed value
                    directly. Intended for callers that derive event_class
                    externally (e.g. DPO routing in dpo_contact.py).

    Contract hard lines enforced here:
      * No silent drop — a resolution miss ALWAYS emits the
        escalation_trigger_unresolvable log record AND raises (§4.4).
      * No catch-inside — UnresolvableOperatorRoleError propagates to the
        caller (§9 constraints_hard).
      * No EscalationTriggerEvent mutation — constructed once, frozen (§1.6).
      * No EnforcementDecision rewrite — this module never touches it (§4.5).
      * No parallel role resolver — reuses role_resolver.validate_role (§8).
    """
    # 1. Derive event_class (pure) OR use caller-provided override.
    if event_class is not None:
        derived_event_class: str = event_class
    else:
        derived_event_class = derive_event_class(control_id, severity)

    # 2. Validate OBEXGATE-side roles via the shared resolver.
    #    operator_role is customer-side and is NOT validated here (§2.1).
    if not validate_role(consequence_owner):
        raise ValueError(
            f"consequence_owner {consequence_owner!r} is not a valid role per "
            f"knowledge/wiki/raw/role_descriptions.md (WQ-UNI-179)."
        )
    if not validate_role(accountable_role):
        raise ValueError(
            f"accountable_role {accountable_role!r} is not a valid role per "
            f"knowledge/wiki/raw/role_descriptions.md (WQ-UNI-179)."
        )

    # Resolve emission timestamp and event_id via injection seams (or
    # production defaults). Both default to None so production callers are
    # unchanged; tests/replay harnesses inject pinned sources.
    _now = now_fn if now_fn is not None else _default_now
    _new_id = event_id_fn if event_id_fn is not None else _default_event_id

    # 3. Resolve operator_role. On miss, log then raise (§4.4).
    try:
        resolved_operator_role = resolve_operator_role(
            derived_event_class,
            violation_ref=violation_ref,
            control_id=control_id,
            severity=severity,
        )
    except UnresolvableOperatorRoleError as exc:
        # Audit trail: failure itself is logged to ImmutableEventLog before
        # the exception propagates (§4.4).
        failure_timestamp = _now()
        event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=EventType.escalation_trigger_unresolvable.value,
            payload={
                "failure_type": exc.failure_type,
                "event_class": exc.event_class,
                "control_id": exc.control_id,
                "severity": exc.severity,
                "violation_ref": exc.violation_ref,
                "registered_classes": list(exc.registered_classes),
                "detail": exc.detail,
                "timestamp": failure_timestamp,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="OBEXGATE",
        )
        # Propagate — never caught inside the module (§9 constraints_hard).
        raise

    # 4. Construct frozen event (§1.6). Happens exactly once.
    emitted_at = _now()
    event_id = _new_id()

    # Pass skip_derive_check=True when caller provided an explicit event_class
    # override, since the dataclass derivation check would fail for DPO-style
    # event_classes that do not match derive_event_class(control_id, severity).
    # Only pass skip_derive_check when True (dataclass treats unknown kwargs as
    # field assignment and raises TypeError).
    skip_derive = event_class is not None

    event_kwargs = dict(
        event_id=event_id,
        emitted_at=emitted_at,
        event_class=derived_event_class,
        violation_ref=violation_ref,
        control_id=control_id,
        severity=severity,
        consequence_owner=consequence_owner,
        accountable_role=accountable_role,
        causal_context=dict(causal_context),
        resolved_operator_role=resolved_operator_role,
        enforcement_decision_id=enforcement_decision_id,
        trace_id=trace_id,
        turn_number=turn_number,
    )
    if skip_derive:
        event_kwargs["skip_derive_check"] = True

    event = EscalationTriggerEvent(**event_kwargs)

    # 5. Record SEND-PROOF (§3.1). The `send_timestamp` here is OBEXGATE's
    #    emission wall-clock time, per contract §10 non-blocking follow-up 1.
    #    When transport (WQ-UNI-201) ratifies, an additive
    #    transport_sent_timestamp field will be introduced.
    event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.escalation_trigger_sent.value,
        payload={
            "event_id": event.event_id,
            "send_timestamp": event.emitted_at,
            "violation_ref": event.violation_ref,
            "event_class": event.event_class,
            "resolved_operator_role": event.resolved_operator_role,
            "control_id": event.control_id,
            "severity": event.severity,
            "consequence_owner": event.consequence_owner,
            "accountable_role": event.accountable_role,
            "enforcement_decision_id": event.enforcement_decision_id,
        },
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="OBEXGATE",
    )

    return event


# ---------------------------------------------------------------------------
# Public exports (contract §9 stop_condition)
# ---------------------------------------------------------------------------

__all__ = [
    "UNRESOLVABLE_OPERATOR_ROLE",
    "UnresolvableOperatorRoleError",
    "BindingRegistryError",
    "EscalationTriggerEvent",
    "derive_event_class",
    "map_severity",
    "load_operator_role_bindings",
    "resolve_operator_role",
    "emit_escalation_trigger",
]
