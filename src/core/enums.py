"""
src/core/enums.py - AgencyOS Field Name Enumerations

Defines standardized field names for message processing, validation, and state transitions.
Per ADR-003: All services must use these field names for governance rule checking.
Created: 2026-12-01T14:18:00-08:00
"""

from enum import Enum


class FieldNameEnum(Enum):
    """
    Standardized field names for AgencyOS message processing.
    Ensures consistent access to payload fields across all services.
    
    Usage example in ComplianceValidator.py:
        envelope.from_service  # equivalent to FieldNameEnum.FROM_SERVICE.value
    
    OR use enum for direct access:
        value = FieldNameEnum.FROM_SERVICE  # Enum object itself (can be used as key)
    """
    SOURCE_SERVICE = "source_service"           # Originating service (e.g., "AgentRunnerService")
    FROM_ACTOR_ID = "from_actor_id"              # Agent ID of sender (e.g., "bio.qwen-byte")
    TO_ACTOR_ID = "to_actor_id"                  # Target agent/service ID
    INTENT = "intent"                            # Action intent (e.g., "UPDATE_STATE", "READ_STATE")
    STATE_KEY = "state_key"                      # Key in state machine (e.g., "login_request")
    PAYLOAD = "payload"                          # Generic payload data container
    TIMESTAMP = "timestamp"                      # ISO 8601 timestamp of message creation
    CORRELATION_ID = "correlation_id"            # UUID tracking entire transaction flow
    
    # Compliance validator specific fields (ADR-003)
    SOURCE_ACTOR_ID = "source_actor_id"          # The agent that sent the request
    TARGET_ACTOR_ID = "target_actor_id"          # The target for this operation
    ACTOR_ROLE = "actor_role"                    # Agent role (e.g., "bio.qwen-byte")

