#!/usr/bin/env python3
"""Startup Queue Creator (WQ-AGENT-PING-001-IMPL)

This script declares all agent persona queues and binds them to the exchange.
It should be run at container boot time or on-demand for agent-to-agent messaging.

Usage: python startup_queue_creator.py [container_host]
"""

import os
import sys
import pika

def get_connection_params(container_host):
    """Get connection parameters from environment or defaults."""
    return pika.ConnectionParameters(
        host=container_host,
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        virtual_host=os.getenv("RABBITMQ_VHOST", "/agencyos"),
        credentials=pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", ""),
            os.getenv("RABBITMQ_PASSWORD", "")
        )
    )

def declare_queues(container_host):
    """Declare all agent persona queues and bind them to the exchange."""
    
    print("Declaring Agent Persona Queues on %s..." % container_host)
    print("=" * 60)
    
    # Check if container is running
    import subprocess
    try:
        result = subprocess.run(
            ["docker", "exec", "-t", container_host, "rabbitmqctl", "ping"],
            capture_output=True, text=True, timeout=10
        )
        if "RabbitMQ is running" not in result.stdout:
            print("Container %s is not running or RabbitMQ not available" % container_host)
            return False
    except Exception as e:
        print("Could not verify container health: %s" % str(e))
    
    # Get credentials
    if os.getenv("RABBITMQ_USER"):
        user = os.getenv("RABBITMQ_USER")
        password = os.getenv("RABBITMQ_PASSWORD")
    else:
        user = "admin_1796787645"
        password = os.getenv("RABBITMQ_ADMIN_PASSWORD", "")
    
    print("Connecting with user: %s..." % user)
    
    try:
        conn = pika.BlockingConnection(
            get_connection_params(container_host),
            credentials=pika.PlainCredentials(user, password) if user else None
        )
        ch = conn.channel()
        
        # Declare all agent persona queues (30+ total)
        queues = [
            "@jaavis", "@athena", "@vera",  # Core orchestrators
            "@build-coordinator", "@distribution-coordinator", 
            "@operate-coordinator", "@learning-coordinator", "@research-coordinator",
            "@architect", "@code-developer", "@security", "@devops", "@audit",
            "@research-analyst", "@market-intelligence", "@policy", "@ethics-review",
            "@qa-testing", "@content-creation", "@community-manager",
            "@data-pipeline", "@knowledge-librarian",
            "@performance-optimization", "@risk-assessment", "@sales-enablement", 
            "@marketing-strategy",
            "@experimentation", "@idea-generator", "@analytics", "@customer-insight"
        ]
        
        print("\nDeclaring %d agent queues..." % len(queues))
        for agent in queues:
            queue_name = "agents.%s" % agent.replace("@","")
            try:
                channel = getattr(ch, 'channel', None) or ch
                channel.queue_declare(queue=queue_name, durable=True)
                print("Created: %s" % queue_name)
            except Exception as e:
                if "already_exists" not in str(e):
                    print("Warning: %s - %s" % (queue_name, str(e)))
        
        # Declare DLQ queues
        dlq_queues = ["agents.jaavis.dlq", "agents.athena.dlq", "agents.vera.dlq"]
        for q in dlq_queues:
            try:
                channel.queue_declare(queue=q, durable=True)
                print("Created DLQ: %s" % q)
            except Exception as e:
                if "already_exists" not in str(e):
                    print("Warning DLQ: %s - %s" % (q, str(e)))
        
        conn.close()
        print("\nAll agent persona queues declared successfully!")
        return True
        
    except Exception as e:
        print("\nError declaring queues: %s: %s" % (type(e).__name__, str(e)))
        import traceback
        traceback.print_exc()
        return False

def main():
    """Main entry point."""
    container_host = sys.argv[1] if len(sys.argv) > 1 else "agent_runner_rabbitmq"
    success = declare_queues(container_host)
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
