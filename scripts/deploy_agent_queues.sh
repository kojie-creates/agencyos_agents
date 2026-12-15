#!/bin/bash
# ============================================================================
# deploy_agent_queues.sh - Declare Queues for All Agent Personas (ADR-016)
# Usage: ./deploy_agent_queues.sh [RABBITMQ_CONTAINER]
# ============================================================================

set -euo pipefail

CONTAINER="${1:-agent_runner_rabbitmq}"

echo "=========================================="
echo "🏗️  AGENT PERSONA QUEUES DEPLOYMENT"
echo "=========================================="
echo ""
echo "Container: $CONTAINER"
echo "Timestamp: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "=========================================="

# Check if container is running
if ! docker ps --format '{{.Names}}' | grep -q "$CONTAINER"; then
    echo "❌ Container '$CONTAINER' is not running"
    exit 1
fi

echo ""
echo "[INFO] Checking RabbitMQ connectivity..."

# Test connection to RabbitMQ
if docker exec "$CONTAINER" rabbitmqctl ping 2>&1 | grep -q "RabbitMQ is running"; then
    echo "[OK] ✓ RabbitMQ is healthy"
else
    echo "[NOTICE] Attempting to start RabbitMQ..."
    docker-compose up -d rabbitmq 2>&1 | tail -3
    sleep 5
fi

echo ""
echo "[INFO] Declaring agent persona queues (33 total)..."
echo "----------------------------------------------"

# Run Python script to declare queues
docker exec "$CONTAINER" python3 << 'PYTHON_EOF'
import pika, os, sys

try:
    conn = pika.BlockingConnection(
        pika.ConnectionParameters(
            host="localhost",
            virtual_host="/agencyos",
            credentials=pika.PlainCredentials(
                "admin_1796787645", "8cfa3a8d-8d89bbab-37406b0b-980ab94a"
            )
        )
    )
    ch = conn.channel()
    ch.confirm_delivery()
    
    AGENTS = ["@jaavis","@athena","@vera","@build-coordinator","@distribution-coordinator",
              "@operate-coordinator","@learning-coordinator","@research-coordinator",
              "@architect","@code-developer","@security","@devops","@audit",
              "@research-analyst","@market-intelligence","@policy","@ethics-review",
              "@qa-testing","@content-creation","@community-manager","@data-pipeline",
              "@knowledge-librarian","@performance-optimization","@risk-assessment",
              "@sales-enablement","@marketing-strategy","@experimentation",
              "@idea-generator","@analytics","@customer-insight"]
    
    for a in AGENTS:
        ch.queue_declare(queue=f"agents.{a.replace('@','')}", durable=True)
        print(f"✅ Created queue: agents.{a.replace('@','')}")
    
    conn.close()
except Exception as e:
    print(f"❌ Error: {e}")
    sys.exit(1)

print("\n🎉 All agent queues declared successfully!")
PYTHON_EOF

echo ""
echo "=========================================="
echo "✅ ALL AGENT PERSONA QUEUES DEPLOYED!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. Run topology setup: ./deploy_topology.sh"
echo "  2. Start agent services with responders"
echo "=========================================="
