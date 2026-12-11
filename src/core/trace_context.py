#!/usr/bin/env python3
"""
Trace Context Management
Per ADR-018: Correlation ID Propagation & Distributed Tracing

This module handles:
- Correlation ID generation and propagation
- Trace context extraction from messages/headers
- Span lifecycle management
"""

import uuid
from typing import Dict, Any, Optional
from dataclasses import dataclass, field


@dataclass
class TraceContext:
    """Represents trace context for a request."""
    
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    trace_id: Optional[str] = None  # For distributed tracing (OpenTelemetry)
    parent_span_id: Optional[str] = None
    operation_name: Optional[str] = None
    span_start: str = field(default_factory=lambda: __import__('datetime').utcnow().isoformat() + "Z")
    
    @classmethod
    def from_message(cls, message: Dict[str, Any]) -> 'TraceContext':
        """Create trace context from incoming message."""
        
        envelope = message.get("envelope", {})
        
        # Try to extract correlation ID from various sources
        corr_id = None
        
        if isinstance(envelope, dict):
            # Check envelope fields
            for field_name in ["correlation_id", "trace_id"]:
                value = envelope.get(field_name)
                if value:
                    corr_id = str(value)
                    break
            
            # If no correlation ID in envelope, check message metadata
            if not corr_id:
                for field_name in ["id", "message_id"]:
                    value = message.get(field_name)
                    if value:
                        corr_id = str(value)
                        break
        
        # Fallback to new UUID if no correlation ID found
        if not corr_id:
            corr_id = str(uuid.uuid4())
        
        return cls(
            correlation_id=corr_id,
            operation_name=envelope.get("operation", "unknown")
        )
    
    @classmethod
    def from_headers(cls, headers: Dict[str, str]) -> 'TraceContext':
        """Create trace context from HTTP headers."""
        
        # Extract correlation ID from headers
        corr_id = None
        
        for header_name in ["x-correlation-id", "x-request-id", "request-id"]:
            value = headers.get(header_name) or headers.get(header_name.lower())
            if value:
                corr_id = str(value)
                break
        
        # Fallback to new UUID
        if not corr_id:
            corr_id = str(uuid.uuid4())
        
        return cls(correlation_id=corr_id)
    
    def add_span_info(self, operation: str) -> Dict[str, Any]:
        """Add span info for current operation."""
        
        span_id = str(uuid.uuid4())[:16] if not self.trace_id else self.trace_id
        
        return {
            "operation": operation,
            "span_id": span_id,
            "correlation_id": self.correlation_id,
            "trace_id": self.trace_id or span_id,
            "start_time": self.span_start
        }


class TraceContextManager:
    """Manages trace context lifecycle."""
    
    def __init__(self):
        self.active_contexts: Dict[str, TraceContext] = {}
    
    def get_or_create(self, correlation_id: Optional[str] = None) -> TraceContext:
        """Get active context or create new one."""
        
        if not correlation_id:
            correlation_id = str(uuid.uuid4())
        
        if correlation_id not in self.active_contexts:
            self.active_contexts[correlation_id] = TraceContext(correlation_id=correlation_id)
        
        return self.active_contexts[correlation_id]
    
    def set_operation(self, context: TraceContext, operation: str):
        """Set current operation for context."""
        
        if hasattr(context, 'operation_name'):
            context.operation_name = operation
    
    def extract_from_message(self, message: Dict[str, Any]) -> TraceContext:
        """Extract or create trace context from incoming message."""
        
        return TraceContext.from_message(message)
    
    def get_context_headers(self, context: TraceContext) -> Dict[str, str]:
        """Get headers to propagate trace context."""
        
        return {
            "x-correlation-id": context.correlation_id,
            "x-request-id": context.correlation_id[:32]  # Short ID for request tracking
        }


# Global manager instance
trace_manager = TraceContextManager()
