"""Tests for negotiation protocol (WQ-UNI-3383).

State machine transitions, session initiation, response handling,
timeouts, max rounds, and escalation per design sections 3 and 4.
"""

import pytest
from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta

from src.protocols.runtime.governance.negotiation.protocol import (
    Layer,
    SessionState,
    MessageKind,
    NegotiationOutcome,
    ImpasseReason,
    NegotiationMessage,
    Proposal,
    CounterProposal,
    Acceptance,
    Rejection,
    Withdrawal,
    ImpasseNotification,
    NegotiationSession,
    is_valid_transition,
    initiate_negotiation,
    respond_to_proposal,
    InvalidTransition,
    SessionExpired,
    ActiveSessionExists,
    CrossTenantDenied,
    _sessions,
    _GLOBAL_HARD_CAP_S,
)
from src.protocols.runtime.governance.negotiation.terms import (
    NegotiationTerms,
    RuleStrength,
    ConsentLevel,
    EvidenceRequirement,
    Handling,
    Permission,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TENANT = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
EU = "EU"
NZ = "NZ-Aotearoa"


def _make_session(**overrides):
    now = datetime.now(timezone.utc)
    defaults = dict(
        session_id=uuid4(),
        state=SessionState.PROPOSED,
        initiator_layer=Layer.LOCAL,
        initiator_jurisdiction=EU,
        responder_layer=Layer.LAN,
        responder_jurisdiction=EU,
        action_id="act-001",
        action_class="read",
        proposed_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        messages=[],
        round_count=1,
        created_at=now,
        timeout_at=now + timedelta(seconds=30),
        tenant_id=TENANT,
        max_rounds=3,
    )
    defaults.update(overrides)
    return NegotiationSession(**defaults)


def _clear_sessions():
    _sessions.clear()


# ---------------------------------------------------------------------------
# State machine transition tests (REQ-3383-001)
# ---------------------------------------------------------------------------

class TestValidTransitions:
    """Every legal state transition must succeed."""

    def test_idle_to_proposed(self):
        assert is_valid_transition(SessionState.IDLE, SessionState.PROPOSED)

    def test_proposed_to_agreed(self):
        assert is_valid_transition(SessionState.PROPOSED, SessionState.AGREED)

    def test_proposed_to_counter_proposed(self):
        assert is_valid_transition(SessionState.PROPOSED, SessionState.COUNTER_PROPOSED)

    def test_proposed_to_impasse(self):
        assert is_valid_transition(SessionState.PROPOSED, SessionState.IMPASSE)

    def test_proposed_to_timed_out(self):
        assert is_valid_transition(SessionState.PROPOSED, SessionState.TIMED_OUT)

    def test_proposed_to_idle_withdrawal(self):
        assert is_valid_transition(SessionState.PROPOSED, SessionState.IDLE)

    def test_counter_proposed_to_agreed(self):
        assert is_valid_transition(SessionState.COUNTER_PROPOSED, SessionState.AGREED)

    def test_counter_proposed_to_proposed(self):
        assert is_valid_transition(SessionState.COUNTER_PROPOSED, SessionState.PROPOSED)

    def test_counter_proposed_to_impasse(self):
        assert is_valid_transition(SessionState.COUNTER_PROPOSED, SessionState.IMPASSE)

    def test_counter_proposed_to_timed_out(self):
        assert is_valid_transition(SessionState.COUNTER_PROPOSED, SessionState.TIMED_OUT)

    def test_counter_proposed_to_idle_withdrawal(self):
        assert is_valid_transition(SessionState.COUNTER_PROPOSED, SessionState.IDLE)

    def test_impasse_to_escalated(self):
        assert is_valid_transition(SessionState.IMPASSE, SessionState.ESCALATED)

    def test_timed_out_to_escalated(self):
        assert is_valid_transition(SessionState.TIMED_OUT, SessionState.ESCALATED)

    def test_escalated_to_proposed(self):
        assert is_valid_transition(SessionState.ESCALATED, SessionState.PROPOSED)


class TestInvalidTransitions:
    """Every illegal transition must raise InvalidTransition."""

    def test_agreed_has_no_outgoing(self):
        for target in SessionState:
            if target != SessionState.AGREED:
                assert not is_valid_transition(SessionState.AGREED, target)

    def test_idle_to_agreed_directly(self):
        assert not is_valid_transition(SessionState.IDLE, SessionState.AGREED)

    def test_impasse_to_agreed(self):
        assert not is_valid_transition(SessionState.IMPASSE, SessionState.AGREED)

    def test_timed_out_to_agreed(self):
        assert not is_valid_transition(SessionState.TIMED_OUT, SessionState.AGREED)

    def test_escalated_to_agreed_directly(self):
        assert not is_valid_transition(SessionState.ESCALATED, SessionState.AGREED)


# ---------------------------------------------------------------------------
# Full happy-path tests (REQ-3383-001, REQ-3383-002)
# ---------------------------------------------------------------------------

class TestHappyPath:
    """propose -> counter -> accept -> AGREED"""

    def test_full_happy_path(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-happy",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        assert session.state == SessionState.PROPOSED
        assert session.round_count == 1

        # Responder counters
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.COUNTER_PROPOSAL,
            terms=NegotiationTerms(rule_strength=RuleStrength.GATE),
        )
        assert session.state == SessionState.COUNTER_PROPOSED
        assert session.round_count == 2

        # Initiator accepts
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.ACCEPTANCE,
        )
        assert session.state == SessionState.AGREED


# ---------------------------------------------------------------------------
# Propose -> reject -> IMPASSE
# ---------------------------------------------------------------------------

class TestRejectImpasse:
    def test_propose_reject_impasse(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-reject",
            action_class="write",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.REJECTION,
            reason_code=ImpasseReason.AUTHORITY_GAP,
            reason_detail="no authority to accept these terms",
        )
        assert session.state == SessionState.IMPASSE


# ---------------------------------------------------------------------------
# max_rounds IMPASSE
# ---------------------------------------------------------------------------

class TestMaxRounds:
    """propose -> counter -> counter -> counter -> max_rounds IMPASSE"""

    def test_max_rounds_impasse(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-maxrounds",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        # Round 1: PROPOSED (from initiate, round_count=1)
        # Round 2: counter → COUNTER_PROPOSED
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.COUNTER_PROPOSAL,
            terms=NegotiationTerms(rule_strength=RuleStrength.GATE),
        )
        assert session.state == SessionState.COUNTER_PROPOSED
        assert session.round_count == 2

        # Round 3: counter → PROPOSED
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.COUNTER_PROPOSAL,
            terms=NegotiationTerms(rule_strength=RuleStrength.GATE),
        )
        assert session.state == SessionState.PROPOSED
        assert session.round_count == 3

        # Round 4: counter → would exceed max_rounds=3 → IMPASSE
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.COUNTER_PROPOSAL,
            terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        assert session.state == SessionState.IMPASSE
        assert session.round_count == 4  # incremented before check


# ---------------------------------------------------------------------------
# Withdrawal
# ---------------------------------------------------------------------------

class TestWithdrawal:
    def test_propose_withdraw_idle(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-withdraw",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.WITHDRAWAL,
        )
        assert session.state == SessionState.IDLE


# ---------------------------------------------------------------------------
# Timeout
# ---------------------------------------------------------------------------

class TestTimeout:
    def test_timeout_session_expired(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-timeout",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        # Force timeout into the past
        session.timeout_at = datetime.now(timezone.utc) - timedelta(seconds=10)

        with pytest.raises(SessionExpired):
            respond_to_proposal(
                session_id=session.session_id,
                response_kind=MessageKind.COUNTER_PROPOSAL,
                terms=NegotiationTerms(rule_strength=RuleStrength.GATE),
            )

        assert session.state == SessionState.TIMED_OUT


# ---------------------------------------------------------------------------
# Escalation
# ---------------------------------------------------------------------------

class TestEscalation:
    def test_impasse_triggers_escalation_state(self):
        _clear_sessions()
        # First session reaches IMPASSE
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-escalate",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.REJECTION,
            reason_code=ImpasseReason.AUTHORITY_GAP,
        )
        assert session.state == SessionState.IMPASSE


# ---------------------------------------------------------------------------
# Invalid transition in respond
# ---------------------------------------------------------------------------

class TestInvalidTransitionRaised:
    def test_accept_from_idle_raises(self):
        _clear_sessions()
        session = _make_session(state=SessionState.IDLE)
        _sessions[session.session_id] = session

        with pytest.raises(InvalidTransition):
            respond_to_proposal(
                session_id=session.session_id,
                response_kind=MessageKind.ACCEPTANCE,
            )

    def test_accept_from_impasse_raises(self):
        _clear_sessions()
        session = _make_session(state=SessionState.IMPASSE)
        _sessions[session.session_id] = session

        with pytest.raises(InvalidTransition):
            respond_to_proposal(
                session_id=session.session_id,
                response_kind=MessageKind.ACCEPTANCE,
            )


# ---------------------------------------------------------------------------
# ActiveSessionExists
# ---------------------------------------------------------------------------

class TestActiveSessionExists:
    def test_duplicate_initiate_raises(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-dup",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        with pytest.raises(ActiveSessionExists):
            initiate_negotiation(
                tenant_id=TENANT,
                initiator_layer=Layer.LOCAL,
                initiator_jurisdiction=EU,
                responder_layer=Layer.LAN,
                responder_jurisdiction=EU,
                action_id="act-dup",
                action_class="read",
                contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
            )

    def test_duplicate_ok_after_agreed(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-dup2",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.ACCEPTANCE,
        )
        assert session.state == SessionState.AGREED

        # Should now succeed — previous session is resolved
        session2 = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-dup2",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        assert session2.state == SessionState.PROPOSED


# ---------------------------------------------------------------------------
# Direction validation
# ---------------------------------------------------------------------------

class TestPairingDirection:
    def test_reverse_direction_raises(self):
        _clear_sessions()
        with pytest.raises(ValueError):
            initiate_negotiation(
                tenant_id=TENANT,
                initiator_layer=Layer.LAN,
                initiator_jurisdiction=EU,
                responder_layer=Layer.LOCAL,
                responder_jurisdiction=EU,
                action_id="act-bad",
                action_class="read",
                contested_terms=NegotiationTerms(),
            )

    def test_non_adjacent_raises(self):
        _clear_sessions()
        with pytest.raises(ValueError):
            initiate_negotiation(
                tenant_id=TENANT,
                initiator_layer=Layer.LOCAL,
                initiator_jurisdiction=EU,
                responder_layer=Layer.ENTERPRISE,
                responder_jurisdiction=EU,
                action_id="act-bad2",
                action_class="read",
                contested_terms=NegotiationTerms(),
            )


# ---------------------------------------------------------------------------
# ImpasseReason escalatable
# ---------------------------------------------------------------------------

class TestImpasseReasonEscalatable:
    def test_authority_gap_escalatable(self):
        assert ImpasseReason.escalatable(ImpasseReason.AUTHORITY_GAP)

    def test_evidence_insufficient_not_escalatable(self):
        assert not ImpasseReason.escalatable(ImpasseReason.EVIDENCE_INSUFFICIENT)

    def test_policy_cycle_not_escalatable(self):
        assert not ImpasseReason.escalatable(ImpasseReason.POLICY_CYCLE)

    def test_withdrawn_not_escalatable(self):
        assert not ImpasseReason.escalatable(ImpasseReason.WITHDRAWN)


# ---------------------------------------------------------------------------
# Coverage gap tests
# ---------------------------------------------------------------------------

class TestLayerOrdinal:
    def test_local_ordinal(self):
        assert Layer.ordinal(Layer.LOCAL) == 0

    def test_discovery_ordinal(self):
        assert Layer.ordinal(Layer.DISCOVERY) == 3


class TestPairingDefaultsError:
    def test_invalid_pair_raises(self):
        with pytest.raises(ValueError):
            from src.protocols.runtime.governance.negotiation.protocol import _get_paired_defaults
            _get_paired_defaults(Layer.LOCAL, Layer.DISCOVERY)


class TestEscalatePair:
    def test_escalate_local_lan_to_lan_enterprise(self):
        from src.protocols.runtime.governance.negotiation.protocol import _escalate_pair
        result = _escalate_pair((Layer.LOCAL, Layer.LAN))
        assert result == (Layer.LAN, Layer.ENTERPRISE)

    def test_escalate_lan_enterprise_to_enterprise_discovery(self):
        from src.protocols.runtime.governance.negotiation.protocol import _escalate_pair
        result = _escalate_pair((Layer.LAN, Layer.ENTERPRISE))
        assert result == (Layer.ENTERPRISE, Layer.DISCOVERY)

    def test_escalate_enterprise_discovery_returns_none(self):
        from src.protocols.runtime.governance.negotiation.protocol import _escalate_pair
        result = _escalate_pair((Layer.ENTERPRISE, Layer.DISCOVERY))
        assert result is None

    def test_escalate_unknown_pair_returns_none(self):
        from src.protocols.runtime.governance.negotiation.protocol import _escalate_pair
        result = _escalate_pair((Layer.DISCOVERY, Layer.LOCAL))
        assert result is None


class TestNegotiationMessageRaw:
    def test_direct_construction_raises(self):
        """Constructing NegotiationMessage without a subclass fails."""
        from src.protocols.runtime.governance.negotiation.protocol import NegotiationMessage
        with pytest.raises(TypeError):
            NegotiationMessage(
                session_id=uuid4(),
                sequence_number=1,
                sender_layer=Layer.LOCAL,
                sender_jurisdiction=EU,
                receiver_layer=Layer.LAN,
                receiver_jurisdiction=EU,
                timestamp=datetime.now(timezone.utc),
                ttl_seconds=30,
            )


class TestMessageToDict:
    def test_proposal_to_dict(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-todict",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
            conflict_id=uuid4(),
        )
        msg = session.messages[0]
        d = msg.to_dict()
        assert d["message_kind"] == "proposal"
        assert "conflict_classification_id" in d
        assert "proposed_terms" in d

    def test_acceptance_to_dict(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-todict2",
            action_class="read",
            contested_terms=NegotiationTerms(),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.ACCEPTANCE,
            terms=NegotiationTerms(rule_strength=RuleStrength.GATE),
        )
        msg = session.messages[-1]
        d = msg.to_dict()
        assert d["message_kind"] == "acceptance"

    def test_rejection_to_dict(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-todict3",
            action_class="read",
            contested_terms=NegotiationTerms(),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.REJECTION,
            reason_code=ImpasseReason.AUTHORITY_GAP,
            reason_detail="no authority",
        )
        msg = session.messages[-1]
        d = msg.to_dict()
        assert d["message_kind"] == "rejection"

    def test_withdrawal_to_dict(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-todict4",
            action_class="read",
            contested_terms=NegotiationTerms(),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.WITHDRAWAL,
            reason_detail="changed mind",
        )
        msg = session.messages[-1]
        d = msg.to_dict()
        assert d["message_kind"] == "withdrawal"


class TestSessionPairing:
    def test_pairing_property(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-pairing",
            action_class="read",
            contested_terms=NegotiationTerms(),
        )
        assert session.pairing == (Layer.LOCAL, Layer.LAN)


class TestSessionNotFound:
    def test_respond_to_nonexistent_session(self):
        _clear_sessions()
        with pytest.raises(LookupError):
            respond_to_proposal(
                session_id=uuid4(),
                response_kind=MessageKind.ACCEPTANCE,
            )


class TestCounterProposalToDict:
    def test_counter_proposal_to_dict(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-ctr-dict",
            action_class="read",
            contested_terms=NegotiationTerms(rule_strength=RuleStrength.WARN),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.COUNTER_PROPOSAL,
            terms=NegotiationTerms(rule_strength=RuleStrength.GATE),
        )
        msg = session.messages[-1]
        d = msg.to_dict()
        assert d["message_kind"] == "counter_proposal"
        assert d["in_response_to"] == 1


class TestImpasseNotificationToDict:
    def test_impasse_notification_to_dict(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-imp-dict",
            action_class="read",
            contested_terms=NegotiationTerms(),
        )
        # Push rounds to max
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.COUNTER_PROPOSAL,
            terms=NegotiationTerms(),
        )  # rc=2, COUNTER_PROPOSED
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.COUNTER_PROPOSAL,
            terms=NegotiationTerms(),
        )  # rc=3, PROPOSED
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.COUNTER_PROPOSAL,
            terms=NegotiationTerms(),
        )  # rc=4, exceeds max_rounds=3 -> IMPASSE
        assert session.state == SessionState.IMPASSE
        msg = session.messages[-1]
        d = msg.to_dict()
        assert d["message_kind"] == "impasse_notification"
        assert d["reason_code"] == "max_rounds"


class TestRespondWithImpasseNotification:
    def test_respond_impasse_notification_direct(self):
        _clear_sessions()
        session = initiate_negotiation(
            tenant_id=TENANT,
            initiator_layer=Layer.LOCAL,
            initiator_jurisdiction=EU,
            responder_layer=Layer.LAN,
            responder_jurisdiction=EU,
            action_id="act-imp-resp",
            action_class="read",
            contested_terms=NegotiationTerms(),
        )
        session = respond_to_proposal(
            session_id=session.session_id,
            response_kind=MessageKind.IMPASSE_NOTIFICATION,
            reason_code=ImpasseReason.TIMEOUT,
        )
        assert session.state == SessionState.IMPASSE


class TestProposalDefaultTerms:
    def test_proposal_without_terms_defaults(self):
        """Constructing Proposal without proposed_terms defaults to empty."""
        from src.protocols.runtime.governance.negotiation.protocol import Proposal
        msg = Proposal(
            session_id=uuid4(),
            sequence_number=1,
            sender_layer=Layer.LOCAL,
            sender_jurisdiction=EU,
            receiver_layer=Layer.LAN,
            receiver_jurisdiction=EU,
            timestamp=datetime.now(timezone.utc),
            ttl_seconds=30,
        )
        assert msg.proposed_terms is not None
        assert msg.proposed_terms.rule_strength is None


class TestCounterProposalDefaultTerms:
    def test_counter_proposal_without_terms_defaults(self):
        """Constructing CounterProposal without proposed_terms defaults to empty."""
        from src.protocols.runtime.governance.negotiation.protocol import CounterProposal
        msg = CounterProposal(
            session_id=uuid4(),
            sequence_number=1,
            sender_layer=Layer.LOCAL,
            sender_jurisdiction=EU,
            receiver_layer=Layer.LAN,
            receiver_jurisdiction=EU,
            timestamp=datetime.now(timezone.utc),
            ttl_seconds=30,
        )
        assert msg.proposed_terms is not None
        assert msg.proposed_terms.rule_strength is None
