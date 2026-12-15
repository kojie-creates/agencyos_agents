#!/bin/bash
# monitoring-check.sh - Run after deployment to verify service health

echo "=========================================="
echo "AGENCYOS POST-DEPLOYMENT HEALTH CHECK"
echo "=========================================="
echo ""
echo "Timestamp: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo ""

echo "--- Container Status ---"
docker-compose ps --format json | jq -r '.[] | "\(.Service): \(.State)"' 2>/dev/null || echo "Docker Compose check skipped"

echo ""
echo "--- Health Endpoint Checks ---"
for port in 8080 8082 8083 8086; do
  response=$(curl -s http://localhost:$port/health 2>/dev/null) || echo "Port $port: UNREACHABLE"
  if [ $? -eq 0 ]; then
    status=$(echo "$response" | grep -o '"status":"[^"]*"' | cut -d'"' -f4)
    echo "Port $port: ${status:-UNKNOWN}"
  fi
done

echo ""
echo "--- RabbitMQ VHosts ---"
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts --vhost 2>/dev/null || echo "RabbitMQ check skipped"

echo ""
echo "--- RabbitMQ Queues (agencyos) ---"
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos 2>/dev/null | head -15 || echo "Queues check skipped"

echo ""
echo "=========================================="
echo "Health Check Complete"
echo "=========================================="
