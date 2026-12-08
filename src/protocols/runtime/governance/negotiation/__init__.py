"""Negotiation Protocol (WQ-UNI-3383).

Node 5 in the Sovereignty Stack recursive cycle: the pre-action
multi-jurisdiction protocol that coordinates consequence across
boundaries before an AI action executes.
"""

from .terms import (
    RuleStrength,
    ConsentLevel,
    EvidenceRequirement,
    Handling,
    Permission,
    LiabilityAllocation,
    RevocationTerms,
    DurationKind,
    DurationSpec,
    NegotiationTerms,
    resolve_terms,
    Impasse,
)
from .protocol import (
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
)
from .receipt import (
    NegotiationReceipt,
    query_negotiations,
)

__all__ = [
    # terms
    "RuleStrength",
    "ConsentLevel",
    "EvidenceRequirement",
    "Handling",
    "Permission",
    "LiabilityAllocation",
    "RevocationTerms",
    "DurationKind",
    "DurationSpec",
    "NegotiationTerms",
    "resolve_terms",
    "Impasse",
    # protocol
    "SessionState",
    "MessageKind",
    "NegotiationOutcome",
    "ImpasseReason",
    "NegotiationMessage",
    "Proposal",
    "CounterProposal",
    "Acceptance",
    "Rejection",
    "Withdrawal",
    "ImpasseNotification",
    "NegotiationSession",
    "is_valid_transition",
    "initiate_negotiation",
    "respond_to_proposal",
    "InvalidTransition",
    "SessionExpired",
    "ActiveSessionExists",
    "CrossTenantDenied",
    # receipt
    "NegotiationReceipt",
    "query_negotiations",
]
