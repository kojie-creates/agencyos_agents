"""protocols/runtime/state — state management primitives."""

from src.protocols.runtime.state.immutable_event_log import EventRecord, ImmutableEventLog
from src.protocols.runtime.state.governance_state_query import GovernanceStateProjection, GovernanceStateQuery

__all__ = [
    "EventRecord",
    "ImmutableEventLog",
    "GovernanceStateProjection",
    "GovernanceStateQuery",
]
