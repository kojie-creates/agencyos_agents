#!/bin/bash
# Deploy Dual-Model Orchestration to Production Environment
echo "Dual-Model Orchestration - Production Deployment"

set -e

print_info() { echo "[INFO] $1"; }
print_success() { echo "[SUCCESS] $1"; }
print_error() { echo "[ERROR] $1"; exit 1; }

# Pre-deployment checks
print_info "Running pre-deployment checks..."

if ! command -v docker &> /dev/null; then
    print_error "Docker is not installed."
fi

print_success "Docker is installed"

# Navigate to project directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$SCRIPT_DIR/.."
cd "$PROJECT_DIR"

# Check if .env.production exists
if [ ! -f ".env.production" ]; then
    print_error "Production environment file (.env.production) not found."
fi

print_success "Using .env.production"

# Build Docker images
print_info "Building dual-model orchestrator service image..."
docker-compose -f docker-compose.yml build dual_model_orchestrator_service

print_info "Building dual-model orchestrator consumer image..."
docker-compose -f docker-compose.yml build dual_model_orchestrator_consumer

# Stop existing services
print_info "Stopping existing dual-model services (if any)..."
docker-compose -f docker-compose.yml down dual_model_orchestrator_service dual_model_orchestrator_consumer 2>/dev/null || true

# Start dual-model services in production
print_info "Starting dual-model orchestrator services in production..."
docker-compose -f docker-compose.yml up -d dual_model_orchestrator_service dual_model_orchestrator_consumer

# Wait for services to be healthy
print_info "Waiting for services to become healthy..."
sleep 15

# Check service health
print_info "Checking service health..."
docker-compose -f docker-compose.yml ps

echo ""
echo "=========================================="
echo "Production Deployment Complete!"
echo "=========================================="
echo ""
echo "Next Steps:"
echo "1. Verify services are running: docker-compose ps"
echo "2. Check logs: docker-compose logs dual_model_orchestrator_service"
echo "3. Monitor routing decisions in evidence storage"
echo "4. Review ADR-012 for architecture decisions"
