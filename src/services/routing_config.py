#!/usr/bin/env python
"""
RabbitMQ Routing Configuration Pattern (ADR-016)
Centralizes and enforces the mapping between message types
and their physical transport configuration.

Per ADR-016: Centralizes routing key determination from ad-hoc code logic
to a centralized, declarative mechanism.
"""

import os
from typing import Dict, Any


class RoutingConfigService:
    """
    Centralized routing configuration service per ADR-016.
    
    Determines routing configuration based on message type,
    respecting environment variables for production overrides.
    """
    
    # Default routing configurations per message type
    DEFAULT_ROUTING_CONFIG = {
        "compliance.audits": {
            "exchange": "agencyos_exchange",
            "queue_name": "compliance_events",
            "routing_key": "compliance.audits",
        },
        "agents.ping": {
            "exchange": "agencyos_exchange",
            "queue_name": "agents.atlas_ttl",
            "routing_key": "agents.direct",
        },
        "intake_gateway.default": {
            "exchange": "",  # Empty exchange for direct binding
            "queue_name": "intake_gateway.default",
            "routing_key": "intake_gateway.default",
        },
        "alerts.user_action": {
            "exchange": "agencyos_exchange",
            "queue_name": "alert_events",
            "routing_key": "alerts.user_action",
        },
        "trace.events": {
            "exchange": "",  # Empty exchange for direct binding
            "queue_name": "trace_events_queue",
            "routing_key": "trace.events",
        },
    }
    
    def __init__(self):
        """Initialize routing config service with environment-based defaults."""
        self._env_exchange = os.getenv("RABBITMQ_EXCHANGE", "agencyos_exchange")
        self._env_queue_prefix = os.getenv("RABBITMQ_QUEUE_PREFIX", "")
        self._env_routing_prefix = os.getenv("RABBITMQ_ROUTING_KEY_PREFIX", "")
    
    def determine_routing_configuration(self, message_type: str) -> Dict[str, str]:
        """
        Determine routing configuration based on message type.
        
        Per ADR-016: Accepts a high-level string identifier and returns
        structured dictionary with exchange, queue_name, and routing_key.
        
        Args:
            message_type: Type of message (e.g., "compliance.audits", "agents.ping")
            
        Returns:
            Dictionary with exchange, queue_name, routing_key
            
        Raises:
            ValueError: If message type is not recognized and no default found
        """
        # Check if environment variable overrides the message type directly
        env_queue = os.getenv("RABBITMQ_QUEUE")
        
        # Try exact match in default configurations first
        config = self.DEFAULT_ROUTING_CONFIG.get(message_type)
        
        if config:
            return {
                "exchange": config["exchange"] or self._env_exchange,
                "queue_name": env_queue or config["queue_name"],
                "routing_key": (self._env_routing_prefix + config["routing_key"]) 
                              if self._env_routing_prefix else config["routing_key"],
            }
        
        # Fallback: use message type as routing key with appropriate defaults
        queue_name = env_queue or f"intake_gateway.{message_type}"
        
        return {
            "exchange": self._env_exchange,
            "queue_name": queue_name,
            "routing_key": (self._env_routing_prefix + message_type) 
                          if self._env_routing_prefix else message_type,
        }
    
    def get_all_configurations(self) -> Dict[str, Dict[str, str]]:
        """
        Return all registered routing configurations.
        
        Returns:
            Dictionary mapping message_type to their configuration dicts
        """
        return self.DEFAULT_ROUTING_CONFIG.copy()


# Singleton instance for global access
routing_config = RoutingConfigService()
