#!/usr/bin/env python3
"""
Intake Gateway Service (ADR-016 ADR-002 Compliant) - P1 Authorization Layer Integrated

Centralized message reception, validation, authorization, and routing to downstream consumers.

Per ADR-016: All intake messages flow through this gateway before any processing.
Per ADR-002: Blocking pattern for pika 1.5.x compatibility.

NEW (P1 Authorization Layer):
- Single-Use Token Engine integration for authorization
- Two-Ledger Evidence Store for compliance queries
"""

import os
import sys
import json
import uuid
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope
import pika

# Import P1 Authorization Layer components
from src.auth.token_engine import (
    SingleUseTokenEngine, 
    TokenRequest, 
    Scope, 
    ConsumeResult,
    RevokeResult,
    SingleUseAuthToken,
    ActionMismatchError,
    TokenExpiredError,
    TokenRevokedError
)

from src.auth.two_ledger_evidence_store import (
    TwoLedgerEvidenceStore,
    AuthorityDecision,
    AuditEvent,
    EventStatus
)

# Import Step 2: Human Approval Gate Service
from src.auth.human_approval_gate import (
    HumanApprovalGateService,
    ApprovalStatus,
    AuthorityConfig,
    ApprovalRequest
)


logger = logging.getLogger(__name__)


class IntakeGatewayService:
    """
    Centralized message intake gateway per ADR-016.
    
    All external messages enter here first. Responsibilities:
    1. Accept raw input from clients/integrations
    2. Validate structural requirements
    3. Construct standardized envelopes
    4. Route to appropriate downstream queues based on ADR-016 config
    5. NEW (P1): Authorization via Single-Use Token Engine
    
    Blocking pattern for pika 1.5.x compatibility (ADR-002).
    """

    def __init__(self, rabbitmq_params: Dict[str, Any], exchange_name: str = "agents.direct"):
        """
        Initialize intake gateway service.
        
        Args:
            rabbitmq_params: Connection parameters (host, port, user, password, vhost)
            exchange_name: RabbitMQ exchange to publish to (default: agents.direct)
        """
        self.rabbitmq_params = rabbitmq_params
        self.exchange_name = exchange_name
        self._queue_name = None
        self._connection = None
        self._channel = None
        
        # P1 Authorization Layer components
        self.token_engine = SingleUseTokenEngine()  # In-memory by default
        self.evidence_store = TwoLedgerEvidenceStore(token_engine)
        # Step 2: Human Approval Gate (privileged operations route here)
        self.approval_gate = HumanApprovalGateService()
    
    def _connect(self):
        """Establish RabbitMQ connection with scoped user support."""
        try:
            from pika import ConnectionParameters, BlockingConnection, PlainCredentials
            
            username = self.rabbitmq_params.get("user") or os.getenv("RABBITMQ_USER")
            password = self.rabbitmq_params.get("password") or os.getenv("RABBITMQ_PASSWORD", "")

            if not username:
                username = "admin_1796787645"

            params = ConnectionParameters(
                host=self.rabbitmq_params.get("host", os.getenv("RABBITMQ_HOST", "localhost")),
                port=int(self.rabbitmq_params.get("port", os.getenv("RABBITMQ_PORT", 5672))),
                virtual_host=self.rabbitmq_params.get("vhost", "/"),
                credentials=PlainCredentials(username, password),
                heartbeat=300,
            )

            self._connection = BlockingConnection(params)
            self._channel = self._connection.channel()
            
            # Declare exchange (idempotent)
            self._channel.exchange_declare(
                exchange=self.exchange_name,
                exchange_type="direct",
                durable=True
            )
            
            logger.info(f"[INTAKE-GATEWAY] Connected to RabbitMQ on exchange: {self.exchange_name}")
            return True

        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Connection failed: {e}")
            self._connection = None
            self._channel = None
            raise

    def _disconnect(self):
        """Close RabbitMQ connection."""
        if self._channel is not None:
            try:
                self._channel.close()
            except Exception as e:
                logger.warning(f"[INTAKE-GATEWAY] Error closing channel: {e}")
        
        if self._connection and getattr(self._connection, "is_open", False):
            try:
                self._connection.close()
            except Exception as e:
                logger.warning(f"[INTAKE-GATEWAY] Error closing connection: {e}")

    def _declare_queue(self, queue_name: str):
        """Declare a durable queue with TTL and DLQ bindings (ADR-016)."""
        if self._channel is None:
            self._connect()
        
        try:
            # ADR-016: Queue with TTL (1 hour) and dead-letter routing
            self._channel.queue_declare(
                queue=queue_name,
                durable=True,
                arguments={
                    "x-message-ttl": 3600000,  # 1 hour TTL for message lifecycle
                    "x-dead-letter-exchange": "",
                    "x-dead-letter-routing-key": queue_name + ".dlq",
                }
            )
            
            logger.info(f"[INTAKE-GATEWAY] Declared queue: {queue_name}")
        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Failed to declare queue: {e}")

    def _construct_envelope(self, raw_input: Dict[str, Any]) -> AgencyOSMessageEnvelope:
        """
        Construct standardized message envelope from raw input (ADR-016).
        
        This is the central transformation logic - all external input becomes
        an internal AgencyOSMessageEnvelope with proper metadata.
        """
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        message_id = str(uuid.uuid4())
        correlation_id = str(uuid.uuid4())
        
        validated_data = {
            "envelope_version": "1.0.0",
            "validation_status": "SUCCESS",
            "validated_fields": list(raw_input.keys()),
            "created_at": timestamp,
            "source_context": raw_input.get("source_context", {}),
            "message_type": raw_input.get("message_type", "intake_gateway.default"),
        }

        envelope = AgencyOSMessageEnvelope(
            envelope_version="1.0.0",
            message_id=message_id,
            correlation_id=correlation_id,
            created_at=timestamp,
            from_service="IntakeGateway",
            to_service="agents.direct",  # Central routing exchange
            source_agent_id=None,  # Set by downstream services
            message_content=validated_data,
        )

        return envelope

    def create_authorization_token(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a new single-use authorization token (P1 Authorization Layer).
        
        Endpoint: POST /v1/authorization/token
        
        Args:
            request: Token creation request with actor_id, action_path, scope
            
        Returns:
            Token response with token string and metadata
        """
        logger.info(f"[INTAKE-GATEWAY] Creating authorization token for action: {request.get('action_path')}")
        
        try:
            # Extract request data
            actor_id = request.get("actor_id")
            action_path = request.get("action_path")
            scope_definition = request.get("scope", {})
            
            if not actor_id or not action_path:
                return {
                    "status": "ERROR",
                    "error_code": "MISSING_REQUIRED_FIELDS",
                    "details": "actor_id and action_path are required"
                }
            
            # Create scope object
            scope = Scope(
                action_type=scope_definition.get("action_type", "tool.invoke"),
                resource_pattern=scope_definition.get("resource_pattern"),
                permission_level=scope_definition.get("permission_level", "read")
            )
            
            # Create token request
            token_request = TokenRequest(
                actor_id=actor_id,
                action_path=action_path,
                scope=scope
            )
            
            # Step 2 gate check BEFORE token creation: privileged ops need human approval
            check = self.approval_gate.check_authority_level("IntakeGateway", action_path, scope.to_dict())
            if check.requires_approval:
                risk = self.approval_gate.evaluate_risk_profile(scope.to_dict(), scope.action_type)
                if self.approval_gate.requires_human_approval(check, risk):
                    pending = self.approval_gate.create_pending_approval(
                        str(uuid.uuid4()), actor_id, action_path, scope.to_dict())
                    logger.info(f"[INTAKE-GATEWAY] Privileged action routed to approval workflow: {pending.request_id[:8]}")
                    return {
                        "status": "PENDING_APPROVAL",
                        "request_id": pending.request_id[:8],
                        "risk_score": risk.risk_score,
                        "reason": check.reason,
                        "details": "Action requires human approval before token issuance"
                    }

            # Create single-use token (Mandate 1-4 from P1 specs)
            token = self.token_engine.create_single_use_token(token_request)
            
            logger.info(
                f"[INTAKE-GATEWAY] Created authorization token "
                f"for actor {actor_id}, expires at {token.expires_at.isoformat()}"
            )
            
            return {
                "status": "SUCCESS",
                "token_id": token.token_id[:8],  # Truncated for security in logs
                "token_string": token.token_string,
                "expires_at": token.expires_at.isoformat(),
                "action_hash": token.action_hash[:32] + "...",  # Truncated for logs
                "scope": scope.to_dict()
            }
            
        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Failed to create authorization token: {e}")
            return {
                "status": "ERROR",
                "error_code": "TOKEN_CREATION_FAILED",
                "details": str(e)
            }

    def consume_authorization_token(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and consume an authorization token (P1 Authorization Layer).
        
        Endpoint: POST /v1/authorization/consume
        
        Args:
            request: Token consumption request with token_string and action data
            
        Returns:
            Consume result with status and reason
        """
        logger.info(f"[INTAKE-GATEWAY] Consuming authorization token for action")
        
        try:
            # Extract request data
            token_string = request.get("token_string")
            actor_id = request.get("actor_id")
            action_path = request.get("action_path")
            scope_definition = request.get("scope", {})
            
            if not token_string or not actor_id or not action_path:
                return {
                    "status": "ERROR",
                    "error_code": "MISSING_REQUIRED_FIELDS",
                    "details": "token_string, actor_id, and action_path are required"
                }
            
            # Find matching token by string (in production, use JWT verification)
            found_token = None
            for token in self.token_engine._token_pool.values():
                if f"{token.token_string.split(':')[0]}" == token_string.split(':')[0]:  # Match UUID part
                    found_token = token
                    break
            
            if not found_token:
                return {
                    "status": "ERROR",
                    "error_code": "TOKEN_NOT_FOUND",
                    "details": "Authorization token not found"
                }
            
            # Create action dict for hash comparison
            action_dict = {
                "action_path": action_path,
                "actor_id": actor_id,
                "scope": scope_definition
            }
            
            # Validate and consume (Mandate 3: Single-use)
            result = self.token_engine.validate_and_consume(found_token, action_dict)
            
            if result.status == "CONSUMED":
                logger.info(
                    f"[INTAKE-GATEWAY] Token consumed successfully for action {action_path}"
                )
                return {
                    "status": "AUTHORIZED",
                    "result": result.reason,
                    "token_id": found_token.token_id[:8],
                    "expires_at": found_token.expires_at.isoformat()
                }
            else:
                logger.warning(
                    f"[INTAKE-GATEWAY] Token consumption failed: {result.status} - {result.reason}"
                )
                return {
                    "status": result.status,
                    "error_code": f"TOKEN_{result.status.upper()}",
                    "details": result.reason
                }
                
        except TokenExpiredError as e:
            logger.error(f"[INTAKE-GATEWAY] Token expired: {e}")
            return {
                "status": "ERROR",
                "error_code": "TOKEN_EXPIRED",
                "details": str(e)
            }
            
        except ActionMismatchError as e:
            logger.error(f"[INTAKE-GATEWAY] Action hash mismatch: {e}")
            return {
                "status": "ERROR",
                "error_code": "ACTION_MISMATCH",
                "details": f"Token bound to different action. Expected: {e.expected_hash[:16]}..., Got: {e.actual_hash[:16]}..."
            }
            
        except TokenRevokedError as e:
            logger.error(f"[INTAKE-GATEWAY] Token revoked: {e}")
            return {
                "status": "ERROR",
                "error_code": "TOKEN_REVOKED",
                "details": str(e)
            }
        
        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Failed to consume authorization token: {e}")
            return {
                "status": "ERROR",
                "error_code": "CONSUMPTION_FAILED",
                "details": str(e)
            }

    def revoke_authorization_token(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """
        Revoke an authorization token (P1 Authorization Layer).
        
        Endpoint: POST /v1/authorization/revoke
        
        Args:
            request: Token revocation request with token_string
            
        Returns:
            Revocation result
        """
        logger.info(f"[INTAKE-GATEWAY] Revoking authorization token")
        
        try:
            token_string = request.get("token_string")
            
            if not token_string:
                return {
                    "status": "ERROR",
                    "error_code": "MISSING_REQUIRED_FIELDS",
                    "details": "token_string is required"
                }
            
            # Find and revoke token
            for token in self.token_engine._token_pool.values():
                if f"{token.token_string.split(':')[0]}" == token_string.split(':')[0]:
                    result = self.token_engine.revoke_token(token)
                    logger.info(f"[INTAKE-GATEWAY] Token revoked: {result.token_id[:8]}")
                    return {
                        "status": "SUCCESS",
                        "token_id": token.token_id[:8],
                        "revoked_at": datetime.now(timezone.utc).isoformat(),
                        "reason": result.reason
                    }
            
            return {
                "status": "ERROR",
                "error_code": "TOKEN_NOT_FOUND",
                "details": "Authorization token not found"
            }
            
        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Failed to revoke authorization token: {e}")
            return {
                "status": "ERROR",
                "error_code": "REVOKE_FAILED",
                "details": str(e)
            }

    def record_authority_decision(self, authority_decision: AuthorityDecision) -> str:
        """
        Record an authority decision in the WHY ledger (P1 Authorization Layer).
        
        Args:
            authority_decision: The authority decision to record
            
        Returns:
            The ID of the recorded decision
        """
        return self.evidence_store.record_authority_decision(authority_decision)

    def record_audit_event(self, audit_event: AuditEvent) -> str:
        """
        Record an audit event in the WHAT ledger (P1 Authorization Layer).
        
        Args:
            audit_event: The audit event to record
            
        Returns:
            The ID of the recorded event
        """
        return self.evidence_store.record_audit_event(audit_event)

    def get_authority_audit_chain(self, action_id: str) -> Dict[str, Any]:
        """
        Get combined authority and audit chain for compliance queries (P1 Authorization Layer).
        
        Args:
            action_id: The action ID to look up
            
        Returns:
            Combined authority decision and audit events
        """
        return self.evidence_store.get_authority_audit_chain(action_id)

    def process_request(self, raw_input: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main entry point for Intake Gateway (blocking pattern).
        
        Process flow per ADR-016 + P1 Authorization Layer:
        1. Validate structural input requirements
        2. NEW (P1): Check authorization token if required
        3. Construct AgencyOSMessageEnvelope
        4. Determine routing configuration from ADR-016 registry
        5. Publish to appropriate queue with DLQ support
        
        Args:
            raw_input: Raw external input (e.g., {"raw_input": "...", "source_context": {...}})
            
        Returns:
            Response dict with status, envelope metadata, or error details
        """
        logger.info(f"[INTAKE-GATEWAY] Received request. Message ID: {raw_input}")
        
        # Phase 1: Structural Validation (ADR-016 minimum requirements)
        if "raw_input" not in raw_input or not isinstance(raw_input.get("raw_input"), str):
            error_response = {
                "envelope_version": "1.0.0",
                "status": "REJECTED",
                "error_code": "INPUT_FORMAT_ERROR",
                "details": "Missing or invalid 'raw_input' field",
                "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "from_service": "IntakeGateway",
            }
            logger.warning(f"[INTAKE-GATEWAY] Rejected - missing raw_input: {raw_input}")
            return error_response

        # Phase 2 (NEW P1): Authorization Check via Single-Use Token Engine
        # If raw_input contains authorization fields, process them first
        if "authorization" in raw_input:
            auth_action = raw_input.get("authorization", {})
            auth_endpoint = auth_action.get("endpoint", "create")  # create, consume, or revoke
            
            try:
                if auth_endpoint == "create":
                    response = self.create_authorization_token(auth_action)
                elif auth_endpoint == "consume":
                    response = self.consume_authorization_token(auth_action)
                elif auth_endpoint == "revoke":
                    response = self.revoke_authorization_token(auth_action)
                else:
                    response = {
                        "status": "ERROR",
                        "error_code": "UNKNOWN_ENDPOINT",
                        "details": f"Unknown authorization endpoint: {auth_endpoint}"
                    }
                
                # Record authority decision in WHY ledger (P1)
                if response.get("status") == "SUCCESS" or response.get("status") == "AUTHORIZED":
                    logger.info("[INTAKE-GATEWAY] Recording authority decision in WHY ledger")
                    
                    decision = AuthorityDecision(
                        id=f"auth_{raw_input.get('message_id', str(uuid.uuid4()))}",
                        token_id=auth_action.get("token_id", ""),
                        service_origin="IntakeGateway",
                        action_path=auth_action.get("action_path", ""),
                        scope_definition=auth_action.get("scope", {}),
                        decision_result=response.get("status", "unknown"),
                        reasoning=f"Authorization {response.get('status', 'unknown')} via Single-Use Token Engine",
                        approving_entity_id="system",
                        approving_entity_type="system",
                        approving_entity_name="IntakeGatewayAuthorizationLayer",
                        authority_rule_id="P1-AUTHORIZATION-LAYER",
                        created_at=datetime.now(timezone.utc)
                    )
                    
                    self.evidence_store.record_authority_decision(decision)
                
                return response
                
            except Exception as e:
                logger.error(f"[INTAKE-GATEWAY] Authorization check failed: {e}")
                error_response = {
                    "envelope_version": "1.0.0",
                    "status": "REJECTED",
                    "error_code": "AUTHORIZATION_FAILED",
                    "details": str(e),
                    "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    "from_service": "IntakeGateway",
                }
                return error_response

        # Phase 2: Envelope Construction (ADR-016 transformation)
        envelope = self._construct_envelope(raw_input)
        
        # Convert envelope to dict for serialization
        envelope_dict = {k: v for k, v in envelope.__dict__.items()}
        message_body = json.dumps(envelope_dict).encode("utf-8")

        # Phase 3 & 4: Determine routing and publish (ADR-016 centralized routing)
        message_type = raw_input.get("message_type", "intake_gateway.default")
        
        try:
            from src.services.routing_config import routing_config
            
            routing_config_obj = routing_config.determine_routing_configuration(message_type)
            
            # Declare queue for this message type (idempotent)
            self._declare_queue(routing_config_obj["queue_name"])
            
            # Publish to exchange with ADR-016 routing keys
            self._channel.basic_publish(
                exchange=self.exchange_name,
                routing_key=routing_config_obj["routing_key"],
                body=message_body,
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Persistent - survive restarts
                    correlation_id=envelope_dict.get("correlation_id"),
                    content_type="application/json",
                    message_id=envelope_dict.get("message_id"),
                )
            )
            
            logger.info(
                f"[INTAKE-GATEWAY] Published message {envelope_dict['message_id']} "
                f"to queue: {routing_config_obj['queue_name']}, routing_key: {routing_config_obj['routing_key']}"
            )

        except Exception as e:
            logger.error(f"[INTAKE-GATEWAY] Failed to publish message: {e}")
            error_response = {
                "envelope_version": envelope_dict.get("envelope_version", "1.0.0"),
                "status": "REJECTED",
                "error_code": "ROUTING_ERROR",
                "details": str(e),
                "created_at": envelope_dict.get("created_at"),
                "from_service": "IntakeGateway",
            }
            return error_response
        
        success_response = {
            "envelope_version": envelope_dict.get("envelope_version", "1.0.0"),
            "status": "ACCEPTED",
            "message_id": envelope_dict.get("message_id"),
            "correlation_id": envelope_dict.get("correlation_id"),
            "from_service": "IntakeGateway",
        }
        
        return success_response


if __name__ == "__main__":
    """Test script for Intake Gateway Service with P1 Authorization Layer."""
    
    from pika import ConnectionParameters
    
    # Initialize service with connection params
    gateway = IntakeGatewayService({
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", 5672)),
        "user": os.getenv("RABBITMQ_USER", "admin_1796787645"),
        "password": os.getenv("RABBITMQ_PASSWORD", ""),
        "vhost": os.getenv("RABBITMQ_VHOST", "/"),
    })
    
    # Test 1: Create authorization token
    print("=" * 80)
    print("Test 1: Create Authorization Token (P1)")
    print("=" * 80)
    
    test_request = {
        "authorization": {
            "endpoint": "create",
            "actor_id": "pi.gemma@example.com",
            "action_path": "/api/v1/tools/invoke/customer-data",
            "scope": {
                "action_type": "tool.invoke",
                "resource_pattern": "*.customer.*",
                "permission_level": "write"
            }
        }
    }
    
    response = gateway.process_request(test_request)
    print(json.dumps(response, indent=2))
    
    # Test 2: Consume authorization token
    print("\n" + "=" * 80)
    print("Test 2: Consume Authorization Token (P1)")
    print("=" * 80)
    
    consume_request = {
        "authorization": {
            "endpoint": "consume",
            "token_string": response.get("token_string"),
            "actor_id": "pi.gemma@example.com",
            "action_path": "/api/v1/tools/invoke/customer-data",
            "scope": {
                "action_type": "tool.invoke",
                "resource_pattern": "*.customer.*"
            }
        }
    }
    
    response = gateway.process_request(consume_request)
    print(json.dumps(response, indent=2))
    
    # Test 3: Try to consume again (should fail - single-use)
    print("\n" + "=" * 80)
    print("Test 3: Attempt to reuse consumed token (should fail)")
    print("=" * 80)
    
    response = gateway.process_request(consume_request)
    print(json.dumps(response, indent=2))
