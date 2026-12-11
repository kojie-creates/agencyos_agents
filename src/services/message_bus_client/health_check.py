#!/usr/bin/env python3
"""Message Bus Client Health Check - RabbitMQ connectivity probe."""

import os
import socket


def check_health():
    """Check if RabbitMQ is available for message bus client."""
    try:
        host = os.getenv("RABBITMQ_HOST", "localhost")
        port = int(os.getenv("RABBITMQ_PORT", 5672))
        
        sock = socket.create_connection((host, port), timeout=3)
        sock.close()
        
        return {
            "status": "healthy", 
            "service": "message_bus_client",
            "rabbitmq_host": host,
            "rabbitmq_port": port
        }
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


if __name__ == "__main__":
    import json
    print(json.dumps(check_health()))
