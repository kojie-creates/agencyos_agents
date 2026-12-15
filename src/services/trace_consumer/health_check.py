#!/usr/bin/env python3
"""Trace Consumer Health Check - Simple connectivity probe."""

import os
import socket


def check_health():
    """Check if RabbitMQ is available for trace consumer."""
    try:
        host = os.getenv("RABBITMQ_HOST", "localhost")
        port = int(os.getenv("RABBITMQ_PORT", 5672))
        
        sock = socket.create_connection((host, port), timeout=3)
        sock.close()
        return {"status": "healthy", "service": "trace_consumer"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


if __name__ == "__main__":
    import json
    print(json.dumps(check_health()))
