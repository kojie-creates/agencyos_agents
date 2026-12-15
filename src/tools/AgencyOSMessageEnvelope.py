# ==================================================
# 002_define_message_envelope.py
# MANDATE: Establishes the canonical contract for all inter-service communication (AgencyOS MessageEnvelope v1.0).
# This file defines the single source of truth for field names, resolving conflicts from ADR-003, -005, and -006.

from dataclasses import dataclass, field
from typing import Any, Optional

# --- CORE ENVELOPE STRUCTURE ---


@dataclass(frozen=True)
class AgencyOSMessageEnvelope:
    envelope_version: str = "1.0.0"  # MUST be versioned for future schema changes.
    message_id: str = (
        "MSG-000123456"  # Unique ID of this specific message instance (UUID v4).
    )
    correlation_id: str = (
        "AGENTOS_CHECKIN_20240516_A9B3C7D1E"  # The UUID tracking the entire business transaction flow across multiple service calls.
    )
    # This is the primary traceability key.
    ticket_id: Optional[str] = (
        None  # References an external system ticket number (e.g., JIRA, ServiceNow).
    )
    from_service: str = (
        "AgentRunnerService"  # Standardized field for the originating service/agent ID (Replaces 'source', 'source_agent_id').
    )
    to_service: str = (
        "Owner/HumanArchitect"  # The explicit target contract point or service name.
    )
    created_at: str = (
        "2024-05-16T14:30:00Z"  # ISO-8601 timestamp of message creation (UTC).
    )
    source_agent_id: Optional[str] = (
        None  # Optional CoE/Gemma tracking field for agent-to-agent communication tracing
    )
    message_content: dict[str, Any] = field(
        default_factory=lambda: {
            "summary": "System status check and operational update.",
            "payload": {
                "system_status": "Operational (Development/Contract Phase)",
                "current_focus": "Finalizing core contract definitions (ADR-007, SQL Schema, Message Envelope)",
                "report": [],
                "next_action_required": "None.",
                "confidence_score": 1.0,
            },
        }
    )  # Structured payload data from the sender.


@dataclass(frozen=True)
class AgencyOSPayload:
    """
    The standardized container for domain-specific data carried by the envelope.
    This must be generic enough to support all domains (e.g., 'user_data', 'asset_details').
    """

    # The primary data object passed between services.
    payload_data: dict[str, Any]


@dataclass(frozen=True)
class MessageEnvelope:
    """
    A complete message instance combining the metadata and the payload structure.
    This is what is written to the 'interaction_log'.
    """

    envelope: AgencyOSMessageEnvelope
    payload: AgencyOSPayload


# ==================================================

# Usage Example (Conceptual):
# 1. A service generates a message instance:
# envelope = AgencyOSMessageEnvelope(
#     envelope_version="1.0.0",
#     message_id="..."
#     # ... other mandatory fields
# )
# payload = AgencyOSPayload({"user": {...}, "intent": "UPDATE_STATE"})
# final_msg = MessageEnvelope(envelope=envelope, payload=payload)
