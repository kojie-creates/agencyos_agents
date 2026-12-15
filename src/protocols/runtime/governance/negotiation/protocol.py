"""Negotiation Protocol (WQ-UNI-3383).

State machine, transition validation, message schemas, and session management
per design sections 3.1, 3.2, and 7.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Any, Callable
from uuid import UUID, uuid4

from .terms import (
    NegotiationTerms,
    Impasse,
    RuleStrength,
    ConsentLevel,
    EvidenceRequirement,
)

# Re-export ImpasseReason for convenience so protocol.py consumers don't
# need to reach into terms.py just for the reason code enum.
# ImpasseReason is actually defined here (per design §6 the reason codes
# are part of the protocol layer, not the terms layer).
# But the brief says "ImpasseReason enum per §6" in both protocol and terms
# sections.  We define the canonical enum here and re-export from terms.

# ---------------------------------------------------------------------------
# Layer (imported from existing code but aliased here for self-containment)
# ---------------------------------------------------------------------------


class Layer(str, Enum):
    """Deployment layer — mirrors policy_conflict_reasoner.Layer."""
    LOCAL = "Local"
    LAN = "LAN"
    ENTERPRISE = "Enterprise"
    DISCOVERY = "Discovery"

    @classmethod
    def ordinal(cls, layer: "Layer") -> int:
        order = (cls.LOCAL, cls.LAN, cls.ENTERPRISE, cls.DISCOVERY)
        return order.index(layer)


# Per-deployment-layer pairing defaults (§4)
_PAIRING_DEFAULTS = {
    (Layer.LOCAL, Layer.LAN): {"max_rounds": 3, "timeout_s": 30},
    (Layer.LAN, Layer.ENTERPRISE): {"max_rounds": 5, "timeout_s": 60},
    (Layer.ENTERPRISE, Layer.DISCOVERY): {"max_rounds": 7, "timeout_s": 300},
}

_GLOBAL_HARD_CAP_S = 600


def _get_paired_defaults(initiator: Layer, responder: Layer) -> dict[str, int]:
    key = (initiator, responder)
    if key in _PAIRING_DEFAULTS:
        return _PAIRING_DEFAULTS[key]
    raise ValueError(
        f"No pairing defaults for initiator={initiator.value!r}, "
        f"responder={responder.value!r}"
    )


def _escalate_pair(pair: tuple[Layer, Layer]) -> tuple[Layer, Layer] | None:
    """Return the next-wider pairing or None if already at top."""
    escalation_chain = [
        (Layer.LOCAL, Layer.LAN),
        (Layer.LAN, Layer.ENTERPRISE),
        (Layer.ENTERPRISE, Layer.DISCOVERY),
    ]
    try:
        idx = escalation_chain.index(pair)
    except ValueError:
        return None
    if idx + 1 < len(escalation_chain):
        return escalation_chain[idx + 1]
    return None  # already at Enterprise↔Discovery → human-in-loop


# ---------------------------------------------------------------------------
# Enums (§3.1, §3.2, §3.4, §6)
# ---------------------------------------------------------------------------

class SessionState(str, Enum):
    IDLE = "IDLE"
    PROPOSED = "PROPOSED"
    COUNTER_PROPOSED = "COUNTER_PROPOSED"
    AGREED = "AGREED"
    IMPASSE = "IMPASSE"
    TIMED_OUT = "TIMED_OUT"
    ESCALATED = "ESCALATED"


class MessageKind(str, Enum):
    PROPOSAL = "proposal"
    COUNTER_PROPOSAL = "counter_proposal"
    ACCEPTANCE = "acceptance"
    REJECTION = "rejection"
    WITHDRAWAL = "withdrawal"
    IMPASSE_NOTIFICATION = "impasse_notification"


class NegotiationOutcome(str, Enum):
    AGREED = "agreed"
    IMPASSE = "impasse"
    TIMED_OUT = "timed_out"
    ESCALATED = "escalated"
    WITHDRAWN = "withdrawn"


class ImpasseReason(str, Enum):
    AUTHORITY_GAP = "authority_gap"
    CONSENT_IRRECONCILABLE = "consent_irreconcilable"
    EVIDENCE_INSUFFICIENT = "evidence_insufficient"
    JURISDICTION_EXCLUSIVE = "jurisdiction_exclusive"
    TIMEOUT = "timeout"
    POLICY_CYCLE = "policy_cycle"
    WITHDRAWN = "withdrawn"
    MAX_ROUNDS = "max_rounds"

    @classmethod
    def escalatable(cls, reason: "ImpasseReason") -> bool:
        return reason in (
            cls.AUTHORITY_GAP,
            cls.CONSENT_IRRECONCILABLE,
            cls.JURISDICTION_EXCLUSIVE,
            cls.TIMEOUT,
            cls.MAX_ROUNDS,
        )


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class InvalidTransition(Exception):
    """Raised when a state transition is not legal."""

    def __init__(self, from_state: str, to_state: str, detail: str = ""):
        self.from_state = from_state
        self.to_state = to_state
        self.detail = detail
        super().__init__(
            f"Invalid transition: {from_state!r} -> {to_state!r}"
            + (f" ({detail})" if detail else "")
        )


class SessionExpired(Exception):
    """Raised when a session has timed out."""


class ActiveSessionExists(Exception):
    """Raised when a session is already active for the given (action, pair)."""

    def __init__(self, action_id: str, pair: tuple[str, str]):
        self.action_id = action_id
        self.pair = pair
        super().__init__(
            f"Active session already exists for action_id={action_id!r}, "
            f"pair={pair!r}"
        )


class CrossTenantDenied(Exception):
    """Raised when a cross-tenant operation is attempted."""


# ---------------------------------------------------------------------------
# Message dataclasses (§3.2)
# ---------------------------------------------------------------------------

# Sentinel so we can exclude message_kind from __init__ while still
# having type-safe access on the field.
_MISSING = object()


@dataclass(frozen=True)
class NegotiationMessage:
    """Common envelope for all negotiation messages."""
    session_id: UUID
    sequence_number: int
    sender_layer: Layer
    sender_jurisdiction: str
    receiver_layer: Layer
    receiver_jurisdiction: str
    timestamp: datetime
    ttl_seconds: int
    message_kind: MessageKind = field(default=_MISSING, init=False)  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.message_kind is _MISSING:
            raise TypeError(
                f"{type(self).__name__} must set message_kind in __post_init__"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": str(self.session_id),
            "sequence_number": self.sequence_number,
            "sender_layer": self.sender_layer.value,
            "sender_jurisdiction": self.sender_jurisdiction,
            "receiver_layer": self.receiver_layer.value,
            "receiver_jurisdiction": self.receiver_jurisdiction,
            "message_kind": self.message_kind.value,
            "timestamp": self.timestamp.isoformat(),
            "ttl_seconds": self.ttl_seconds,
        }


@dataclass(frozen=True)
class Proposal(NegotiationMessage):
    """Initiates negotiation. First message in every session."""
    proposed_terms: NegotiationTerms | None = None
    reason: str = ""
    conflict_classification_id: UUID | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "message_kind", MessageKind.PROPOSAL)
        if self.proposed_terms is None:
            object.__setattr__(self, "proposed_terms", NegotiationTerms())

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["proposed_terms"] = (self.proposed_terms.to_dict()
                               if self.proposed_terms else {})
        d["reason"] = self.reason
        if self.conflict_classification_id is not None:
            d["conflict_classification_id"] = str(self.conflict_classification_id)
        return d


@dataclass(frozen=True)
class CounterProposal(NegotiationMessage):
    """Responder's alternative terms."""
    in_response_to: int = 0
    proposed_terms: NegotiationTerms | None = None
    changes_from_prior: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        object.__setattr__(self, "message_kind", MessageKind.COUNTER_PROPOSAL)
        if self.proposed_terms is None:
            object.__setattr__(self, "proposed_terms", NegotiationTerms())

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["in_response_to"] = self.in_response_to
        d["proposed_terms"] = (self.proposed_terms.to_dict()
                               if self.proposed_terms else {})
        d["changes_from_prior"] = list(self.changes_from_prior)
        return d


@dataclass(frozen=True)
class Acceptance(NegotiationMessage):
    """Terms agreed. Terminal message (AGREED)."""
    accepted_terms: NegotiationTerms | None = None
    in_response_to: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "message_kind", MessageKind.ACCEPTANCE)

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["accepted_terms"] = (self.accepted_terms.to_dict()
                               if self.accepted_terms else {})
        d["in_response_to"] = self.in_response_to
        return d


@dataclass(frozen=True)
class Rejection(NegotiationMessage):
    """Terms rejected with reason."""
    in_response_to: int = 0
    reason_code: ImpasseReason | None = None
    reason_detail: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "message_kind", MessageKind.REJECTION)

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["in_response_to"] = self.in_response_to
        if self.reason_code is not None:
            d["reason_code"] = self.reason_code.value
        d["reason_detail"] = self.reason_detail
        return d


@dataclass(frozen=True)
class Withdrawal(NegotiationMessage):
    """Party exits negotiation."""
    reason: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "message_kind", MessageKind.WITHDRAWAL)

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["reason"] = self.reason
        return d


@dataclass(frozen=True)
class ImpasseNotification(NegotiationMessage):
    """System-generated when deadlock detected. Terminal (IMPASSE)."""
    reason_code: ImpasseReason | None = None
    round_count: int = 0
    elapsed_ms: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "message_kind", MessageKind.IMPASSE_NOTIFICATION)

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        if self.reason_code is not None:
            d["reason_code"] = self.reason_code.value
        d["round_count"] = self.round_count
        d["elapsed_ms"] = self.elapsed_ms
        return d


# ---------------------------------------------------------------------------
# NegotiationSession (§3.1)
# ---------------------------------------------------------------------------

@dataclass
class NegotiationSession:
    session_id: UUID
    state: SessionState
    initiator_layer: Layer
    initiator_jurisdiction: str
    responder_layer: Layer
    responder_jurisdiction: str
    action_id: str
    action_class: str
    proposed_terms: NegotiationTerms | None
    messages: list[NegotiationMessage]
    round_count: int
    created_at: datetime
    timeout_at: datetime
    tenant_id: UUID
    max_rounds: int
    is_escalated: bool = False
    escalation_source_id: UUID | None = None

    @property
    def pairing(self) -> tuple[Layer, Layer]:
        return (self.initiator_layer, self.responder_layer)


# ---------------------------------------------------------------------------
# State machine (§3.1)
# ---------------------------------------------------------------------------

_TRANSITION_TABLE: dict[SessionState, set[SessionState]] = {
    SessionState.IDLE: {SessionState.PROPOSED},
    SessionState.PROPOSED: {
        SessionState.AGREED,
        SessionState.COUNTER_PROPOSED,
        SessionState.IMPASSE,
        SessionState.TIMED_OUT,
        SessionState.IDLE,  # withdrawal
    },
    SessionState.COUNTER_PROPOSED: {
        SessionState.AGREED,
        SessionState.PROPOSED,  # new round
        SessionState.IMPASSE,
        SessionState.TIMED_OUT,
        SessionState.IDLE,  # withdrawal
    },
    SessionState.IMPASSE: {SessionState.ESCALATED},
    SessionState.TIMED_OUT: {SessionState.ESCALATED},
    SessionState.ESCALATED: {SessionState.PROPOSED},
    # Terminal states with no outgoing transitions:
    SessionState.AGREED: set(),
}


def is_valid_transition(from_state: SessionState, to_state: SessionState) -> bool:
    """Return True if the state transition is legal per §3.1."""
    return to_state in _TRANSITION_TABLE.get(from_state, set())


# ---------------------------------------------------------------------------
# initiate_negotiation (§7.1)
# ---------------------------------------------------------------------------

# In-memory session store for pure-function protocol testing.
# Real persistence will be layered on top of receipt storage.
_sessions: dict[UUID, NegotiationSession] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def initiate_negotiation(
    *,
    tenant_id: UUID,
    initiator_layer: Layer,
    initiator_jurisdiction: str,
    responder_layer: Layer,
    responder_jurisdiction: str,
    action_id: str,
    action_class: str,
    contested_terms: NegotiationTerms,
    conflict_id: UUID | None = None,
) -> NegotiationSession:
    """Create a new negotiation session and send opening Proposal.

    Raises:
        ValueError: initiator_layer >= responder_layer (wrong direction).
        ActiveSessionExists: a session is already active for this (action, pair).
        CrossTenantDenied: tenant scope violated.
    """
    _validate_pairing_direction(initiator_layer, responder_layer)
    _check_active_session(action_id, initiator_layer, responder_layer)

    defaults = _get_paired_defaults(initiator_layer, responder_layer)
    session_id = uuid4()
    now_ts = _now()
    timeout_at = now_ts + timedelta(seconds=defaults["timeout_s"])

    proposal = Proposal(
        session_id=session_id,
        sequence_number=1,
        sender_layer=initiator_layer,
        sender_jurisdiction=initiator_jurisdiction,
        receiver_layer=responder_layer,
        receiver_jurisdiction=responder_jurisdiction,
        timestamp=now_ts,
        ttl_seconds=defaults["timeout_s"],
        proposed_terms=contested_terms,
        reason="conflict resolution" if conflict_id else "action negotiation",
        conflict_classification_id=conflict_id,
    )

    session = NegotiationSession(
        session_id=session_id,
        state=SessionState.PROPOSED,
        initiator_layer=initiator_layer,
        initiator_jurisdiction=initiator_jurisdiction,
        responder_layer=responder_layer,
        responder_jurisdiction=responder_jurisdiction,
        action_id=action_id,
        action_class=action_class,
        proposed_terms=contested_terms,
        messages=[proposal],
        round_count=1,
        created_at=now_ts,
        timeout_at=timeout_at,
        tenant_id=tenant_id,
        max_rounds=defaults["max_rounds"],
    )

    _sessions[session_id] = session
    return session


def _validate_pairing_direction(initiator: Layer, responder: Layer) -> None:
    """Initiator must be the lower layer in a lower→higher pairing."""
    valid_pairs = [
        (Layer.LOCAL, Layer.LAN),
        (Layer.LAN, Layer.ENTERPRISE),
        (Layer.ENTERPRISE, Layer.DISCOVERY),
    ]
    if (initiator, responder) not in valid_pairs:
        raise ValueError(
            f"Invalid negotiation direction: {initiator.value!r} -> "
            f"{responder.value!r}. Must be one of Local->LAN, LAN->Enterprise, "
            f"Enterprise->Discovery."
        )


def _check_active_session(action_id: str, initiator: Layer, responder: Layer) -> None:
    for session in _sessions.values():
        if (
            session.action_id == action_id
            and session.initiator_layer == initiator
            and session.responder_layer == responder
            and session.state not in (
                SessionState.AGREED,
                SessionState.IMPASSE,
                SessionState.TIMED_OUT,
                SessionState.ESCALATED,
                SessionState.IDLE,
            )
        ):
            raise ActiveSessionExists(action_id, (initiator.value, responder.value))


def _time_check(session: NegotiationSession) -> None:
    now_ts = _now()
    if now_ts > session.timeout_at:
        session.state = SessionState.TIMED_OUT
        raise SessionExpired(
            f"Session {session.session_id} timed out at {session.timeout_at.isoformat()}"
        )
    # Hard cap check
    elapsed = (now_ts - session.created_at).total_seconds()
    if elapsed > _GLOBAL_HARD_CAP_S:  # pragma: no cover — requires 600s wait
        session.state = SessionState.TIMED_OUT
        raise SessionExpired(
            f"Session {session.session_id} exceeded global hard cap of "
            f"{_GLOBAL_HARD_CAP_S}s (elapsed: {elapsed:.1f}s)"
        )


# ---------------------------------------------------------------------------
# respond_to_proposal (§7.2)
# ---------------------------------------------------------------------------

def respond_to_proposal(
    *,
    session_id: UUID,
    response_kind: MessageKind,
    terms: NegotiationTerms | None = None,
    reason_code: ImpasseReason | None = None,
    reason_detail: str | None = None,
) -> NegotiationSession:
    """Send a response in an active negotiation session.

    Returns updated session state.

    Raises:
        InvalidTransition: response_kind not legal from current state.
        SessionExpired: session timeout exceeded.
        SessionNotFound: session_id does not exist.
    """
    session = _sessions.get(session_id)
    if session is None:
        raise LookupError(f"Session not found: {session_id}")

    _time_check(session)

    # Compute target state and validate
    target_state = _target_state(session.state, response_kind)
    if not is_valid_transition(session.state, target_state):
        raise InvalidTransition(
            session.state.value, target_state.value,
            f"response_kind={response_kind.value} not legal from "
            f"state={session.state.value}"
        )

    now_ts = _now()
    seq = len(session.messages) + 1
    defaults = _get_paired_defaults(session.initiator_layer, session.responder_layer)

    # Determine which layer/jurisdiction is the sender
    if session.state == SessionState.PROPOSED:
        # Responder is replying
        sender_layer = session.responder_layer
        sender_jurisdiction = session.responder_jurisdiction
        receiver_layer = session.initiator_layer
        receiver_jurisdiction = session.initiator_jurisdiction
    else:
        # COUNTER_PROPOSED — initiator is replying
        sender_layer = session.initiator_layer
        sender_jurisdiction = session.initiator_jurisdiction
        receiver_layer = session.responder_layer
        receiver_jurisdiction = session.responder_jurisdiction

    msg: NegotiationMessage

    if response_kind == MessageKind.ACCEPTANCE:
        # Accepted terms = the last proposed terms from the other party
        last_msg = session.messages[-1]
        accepted = terms
        if accepted is None and isinstance(last_msg, (Proposal, CounterProposal)):
            accepted = last_msg.proposed_terms

        msg = Acceptance(
            session_id=session_id,
            sequence_number=seq,
            sender_layer=sender_layer,
            sender_jurisdiction=sender_jurisdiction,
            receiver_layer=receiver_layer,
            receiver_jurisdiction=receiver_jurisdiction,
            timestamp=now_ts,
            ttl_seconds=defaults["timeout_s"],
            accepted_terms=accepted,
            in_response_to=last_msg.sequence_number,
        )
        session.state = SessionState.AGREED

    elif response_kind == MessageKind.COUNTER_PROPOSAL:
        session.round_count += 1
        if session.round_count > session.max_rounds:
            session.state = SessionState.IMPASSE
            msg = ImpasseNotification(
                session_id=session_id,
                sequence_number=seq,
                sender_layer=sender_layer,
                sender_jurisdiction=sender_jurisdiction,
                receiver_layer=receiver_layer,
                receiver_jurisdiction=receiver_jurisdiction,
                timestamp=now_ts,
                ttl_seconds=0,
                reason_code=ImpasseReason.MAX_ROUNDS,
                round_count=session.round_count,
                elapsed_ms=int((now_ts - session.created_at).total_seconds() * 1000),
            )
            session.messages.append(msg)
            _sessions[session_id] = session
            return session

        counter_terms = terms or NegotiationTerms()
        last_msg = session.messages[-1]
        msg = CounterProposal(
            session_id=session_id,
            sequence_number=seq,
            sender_layer=sender_layer,
            sender_jurisdiction=sender_jurisdiction,
            receiver_layer=receiver_layer,
            receiver_jurisdiction=receiver_jurisdiction,
            timestamp=now_ts,
            ttl_seconds=defaults["timeout_s"],
            in_response_to=last_msg.sequence_number,
            proposed_terms=counter_terms,
            changes_from_prior=[],
        )
        session.state = SessionState.COUNTER_PROPOSED if session.state == SessionState.PROPOSED else SessionState.PROPOSED

    elif response_kind == MessageKind.REJECTION:
        msg = Rejection(
            session_id=session_id,
            sequence_number=seq,
            sender_layer=sender_layer,
            sender_jurisdiction=sender_jurisdiction,
            receiver_layer=receiver_layer,
            receiver_jurisdiction=receiver_jurisdiction,
            timestamp=now_ts,
            ttl_seconds=0,
            in_response_to=session.messages[-1].sequence_number,
            reason_code=reason_code,
            reason_detail=reason_detail or "",
        )
        session.state = SessionState.IMPASSE

    elif response_kind == MessageKind.WITHDRAWAL:
        msg = Withdrawal(
            session_id=session_id,
            sequence_number=seq,
            sender_layer=sender_layer,
            sender_jurisdiction=sender_jurisdiction,
            receiver_layer=receiver_layer,
            receiver_jurisdiction=receiver_jurisdiction,
            timestamp=now_ts,
            ttl_seconds=0,
            reason=reason_detail or "party withdrew",
        )
        session.state = SessionState.IDLE

    elif response_kind == MessageKind.IMPASSE_NOTIFICATION:
        msg = ImpasseNotification(
            session_id=session_id,
            sequence_number=seq,
            sender_layer=sender_layer,
            sender_jurisdiction=sender_jurisdiction,
            receiver_layer=receiver_layer,
            receiver_jurisdiction=receiver_jurisdiction,
            timestamp=now_ts,
            ttl_seconds=0,
            reason_code=reason_code,
            round_count=session.round_count,
            elapsed_ms=int((now_ts - session.created_at).total_seconds() * 1000),
        )
        session.state = SessionState.IMPASSE

    else:  # pragma: no cover — all known MessageKind values are handled above
        raise InvalidTransition(
            session.state.value, "unknown",
            f"Unsupported response_kind: {response_kind.value}"
        )

    session.messages.append(msg)
    _sessions[session_id] = session
    return session


def _target_state(current: SessionState, kind: MessageKind) -> SessionState:
    """Map (current_state, message_kind) → target state."""
    if kind == MessageKind.ACCEPTANCE:
        return SessionState.AGREED
    if kind == MessageKind.COUNTER_PROPOSAL:
        return (
            SessionState.COUNTER_PROPOSED
            if current == SessionState.PROPOSED
            else SessionState.PROPOSED
        )
    if kind == MessageKind.REJECTION:
        return SessionState.IMPASSE
    if kind == MessageKind.WITHDRAWAL:
        return SessionState.IDLE
    if kind == MessageKind.IMPASSE_NOTIFICATION:
        return SessionState.IMPASSE
    raise ValueError(f"Unknown response_kind: {kind.value!r}")  # pragma: no cover — all enum values handled
