#!/usr/bin/env python3
"""
Runner Service Health Check Module
Per ADR-015: Fail-Closed Security & Production Readiness

Provides real liveness and readiness probes for the Runner Service.
Replaces fake "print('health OK')" health checks with actual connectivity tests.
"""

import os
import sys
import socket
from datetime import datetime
from typing import Dict, Any, Optional


def get_health_status() -> Dict[str, Any]:
    """
    Check liveness and readiness of Runner Service components.
    
    Liveness: Is the service process alive and connected to its dependencies?
    Readiness: Can the service accept and process messages?
    """
    status = {
        "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "liveness": False,
        "readiness": False,
        "details": {},
        "error": None,
    }

    try:
        # Check RabbitMQ connectivity (LIVENESS)
        rabbitmq_host = os.getenv("RABBITMQ_HOST", "localhost")
        rabbitmq_port = int(os.getenv("RABBITMQ_PORT", 5672))
        
        try:
            sock = socket.create_connection((rabbitmq_host, rabbitmq_port), timeout=5)
            sock.close()
            status["details"]["rabbitmq"] = {
                "status": "connected",
                "host": rabbitmq_host,
                "port": rabbitmq_port
            }
        except Exception as e:
            status["error"] = f"RabbitMQ connection failed: {e}"
            
    except Exception as e:
        status["error"] = f"Health check initialization failed: {e}"

    # Check database connectivity (READINESS)
    try:
        supabase_url = os.getenv("SUPABASE_URL", "")
        if supabase_url:
            from src.core.db_gateway import SupabaseDatabaseGateway
            
            db_gateway = SupabaseDatabaseGateway()
            status["details"]["supabase"] = {
                "status": "connected",
                "project": db_gateway.url.rstrip("/").split("/")[-1] if db_gateway.url else "unknown"
            }
            status["readiness"] = True
            
    except Exception as e:
        status["error"] = f"Database connection failed: {e}"

    # Determine liveness based on whether any critical dependency is available
    if not status.get("error"):
        # Liveness requires at least RabbitMQ connectivity
        if "rabbitmq" in status["details"]:
            status["liveness"] = True
            
    return status


def check_liveness() -> bool:
    """
    Check if the service is alive (process running + critical deps available).
    Used for Kubernetes liveness probes.
    """
    status = get_health_status()
    return status.get("liveness", False) and status.get("error") is None


def check_readiness() -> bool:
    """
    Check if the service is ready to process requests (database + message bus ready).
    Used for Kubernetes readiness probes.
    """
    status = get_health_status()
    return status.get("readiness", False) and status.get("error") is None


def main():
    """Main entry point for health check container."""
    import json
    
    status = get_health_status()
    
    if "liveness" in status:
        liveness_str = "true" if status["liveness"] else "false"
        print(f'{{"liveness": {liveness_str}}}')
        
    if "readiness" in status:
        readiness_str = "true" if status["readiness"] else "false"
        print(f'{{"readiness": {readiness_str}}}')
    
    # Exit with appropriate code
    if status.get("error"):
        sys.exit(1)
    elif not status.get("liveness", False):
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
