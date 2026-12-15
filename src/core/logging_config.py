#!/usr/bin/env python3
"""
Structured Logging Configuration
Per ADR-018: Audit Trail & Observability Standards

This module provides:
- Structured JSON logging for all services
- Correlation ID propagation across service boundaries
- Trace ID generation and tracking
- Log level configuration per environment
"""

import os
import sys
import json
import logging
import uuid
from datetime import datetime
from typing import Dict, Any, Optional


class CorrelatedFormatter(logging.Formatter):
    """JSON formatter that adds correlation IDs to all log records."""
    
    def __init__(self, log_level=logging.INFO):
        super().__init__()
        self.log_level = log_level
    
    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON with correlation ID."""
        
        # Get or generate correlation ID
        corr_id = getattr(record, 'correlation_id', None)
        
        if not corr_id:
            corr_id = getattr(record, 'trace_id', None)
            
            if not corr_id:
                corr_id = str(uuid.uuid4())
        
        # Get trace span info if available
        span_info = getattr(record, 'span_info', None)
        
        # Build structured log entry
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": corr_id,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        # Add span info if present
        if span_info:
            log_entry["span_info"] = span_info
        
        # Add exception info if present
        if record.exc_info:
            exc_type, exc_value, exc_tb = record.exc_info
            log_entry["exception"] = {
                "type": exc_type.__name__ if exc_type else None,
                "message": str(exc_value) if exc_value else None
            }
        
        # Add extra fields
        for key, value in vars(record).items():
            if key not in ("msg", "args", "exc_info", "exc_text", "msecs", "created", "filename"):
                log_entry[key] = value
        
        return json.dumps(log_entry)


def get_logger(name: str, correlation_id: Optional[str] = None) -> logging.Logger:
    """Get a configured logger with correlation ID support."""
    
    logger = logging.getLogger(name)
    
    # Set level from environment
    log_level_str = os.getenv("LOG_LEVEL", "INFO").upper()
    log_levels = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }
    logger.setLevel(log_levels.get(log_level_str, logging.INFO))
    
    # Add handler if not already added
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = CorrelatedFormatter()
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        
        # Set propagate to False to avoid duplicate logs
        logger.propagate = False
    
    return logger


def create_span_info(operation: str, operation_id: Optional[str] = None) -> Dict[str, Any]:
    """Create span info for distributed tracing."""
    
    if not operation_id:
        operation_id = str(uuid.uuid4())[:16]  # Short ID for correlation
    
    return {
        "operation": operation,
        "operation_id": operation_id,
        "start_time": datetime.utcnow().isoformat() + "Z"
    }


def add_span_info(logger: logging.Logger, operation: str) -> Dict[str, Any]:
    """Add span info to current log record."""
    
    span_info = create_span_info(operation)
    
    # Add as extra field that will be included in next log
    for handler in logger.handlers:
        if hasattr(handler, 'setExtra'):
            handler.setExtra('span_info', span_info)
    
    return span_info


def extract_correlation_id_from_headers(headers: Dict[str, str]) -> Optional[str]:
    """Extract correlation ID from HTTP headers."""
    
    # Common header names (case-insensitive check)
    header_names = [k.lower() for k in headers.keys()]
    
    for name in ["x-correlation-id", "x-request-id", "request-id", "traceparent"]:
        if any(n == name.lower() for n in header_names):
            value = headers[name]
            return value
    
    return None


# ============================================================
# Pre-configured Loggers
# ============================================================

logger_runner = get_logger("runner_service")
logger_trace_consumer = get_logger("trace_consumer")
logger_intake_gateway = get_logger("intake_gateway")
logger_knowledge_linker = get_logger("knowledge_linker")
logger_message_bus = get_logger("message_bus_client")


if __name__ == "__main__":
    # Test the logging configuration
    logger = get_logger("test_module")
    
    logger.info("Structured log message with correlation ID")
    logger.warning("A warning message")
    logger.error("An error message")
    
    span_info = add_span_info(logger, "process_message")
    print(f"Span info created: {span_info}")
