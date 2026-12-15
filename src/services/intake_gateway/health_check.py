#!/usr/bin/env python3
"""Intake Gateway Health Check - Simple connectivity probe."""

import os
import socket


def check_health():
    """Check if RabbitMQ is available for intake gateway."""
    try:
        host = os.getenv("RABBITMQ_HOST", "localhost")
        port = int(os.getenv("RABBITMQ_PORT", 5672))
        
        sock = socket.create_connection((host, port), timeout=3)
        sock.close()
        return {"status": "healthy", "service": "intake_gateway"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


if __name__ == "__main__":
    import json
    print(json.dumps(check_health()))
