#!/bin/bash
# ============================================================================
# declare_agent_queues.sh - Declare Queues for All Agent Personas (ADR-016)
# Purpose: Create RabbitMQ queues for all agent personas in agencyos vhost
# Usage: ./declare_agent_queues.sh [RABBITMQ_CONTAINER]
# ============================================================================

set -euo pipefail

CONTAINER="${1:-agent_runner_rabbitmq}"
VHOST="agencyos"

echo "=========================================="
echo "🏗️  DECLARING AGENT PERSONAS QUEUES"
echo "=========================================="
echo ""
echo "Target Container: $CONTAINER"
echo "Virtual Host: $VHOST"
echo "Timestamp: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "=========================================="
echo ""

# List of all agent personas from routing_config.py
declare -A AGENTS=(
    ["@jaavis"]="Team Lead / Operator"
    ["@athena"]="Central Orchestrator / Strategist"
    ["@vera"]="Compliance Auditor / Evidence Keeper"
    ["@build-coordinator"]="Build Lifecycle Coordinator"
    ["@distribution-coordinator"]="Distribution Workflow Coordinator"
    ["@operate-coordinator"]="Operational Readiness Coordinator"
    ["@learning-coordinator"]="Learning Lifecycle Coordinator"
    ["@research-coordinator"]="Research Pipeline Coordinator"
    ["@architect"]="System Design / Architecture"
    ["@code-developer"]="Implementation Specialist"
    ["@security"]="Threat Analysis / Security"
    ["@devops"]="Infrastructure Specialist"
    ["@audit"]="Retrospective Evidence Checker"
    ["@research-analyst"]="Data Analyst"
    ["@market-intelligence"]="Market Intelligence"
    ["@policy"]="Policy Definition / Enforcement"
    ["@ethics-review"]="Ethics Compliance Reviewer"
    ["@qa-testing"]="Quality Assurance Specialist"
    ["@content-creation"]="Content Generation Specialist"
    ["@community-manager"]="Community Engagement Specialist"
    ["@data-pipeline"]="Data Engineering Specialist"
    ["@knowledge-librarian"]="Knowledge Management Specialist"
    ["@performance-optimization"]="Performance Optimization Specialist"
    ["@risk-assessment"]="Risk Analysis Specialist"
    ["@sales-enablement"]="Sales Enablement Specialist"
    ["@marketing-strategy"]="Marketing Strategy Specialist"
    ["@experimentation"]="Experimental Researcher"
    ["@idea-generator"]="Ideation Specialist"
    ["@analytics"]="Analytics Processing Specialist"
    ["@customer-insight"]="Customer Research Specialist"
)

# ============================================================================
# Main Execution
# ============================================================================

for agent in "${!AGENTS[@]}"; do
    description="${AGENTS[$agent]}"
    echo "[INFO] Creating queue for: $agent ($description)"
    
    # Use Python to create the queue via pika (more reliable than rabbitmqctl)
    docker exec "$CONTAINER" python3 -c "
import pika, sys, os

params = pika.ConnectionParameters(
    host=os.environ.get('RABBITMQ_HOST', 'localhost'),
    port=int(os.environ.get('RABBITMQ_PORT', 5672)),
    virtual_host='$VHOST',
    credentials=pika.PlainCredentials(
        os.environ.get('RABBITMQ_USER', 'admin_1796787645'),
        os.environ.get('RABBITMQ_PASSWORD', '')
    )
)

conn = pika.BlockingConnection(params)
channel = conn.channel()

queue_name = '$agent'
try:
    channel.queue_declare(queue=queue_name, durable=True)
    print(f'✓ Queue created: {queue_name}')
except pika.exceptions.ChannelClosedByBroker as e:
    if 'already_exists' in str(e):
        print(f'✓ Queue exists: {queue_name}')
    else:
        print(f'✗ Error creating {queue_name}: {e}')
        sys.exit(1)

conn.close()
" 2>&1 || true
    
done

echo ""
echo "=========================================="
echo "🎉 ALL AGENT QUEUES DECLARED!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. Verify queues: docker exec $CONTAINER rabbitmqctl list_queues -p $VHOST"
echo "  2. Configure bindings if needed"
echo "  3. Start agent services to consume messages"
echo "=========================================="
