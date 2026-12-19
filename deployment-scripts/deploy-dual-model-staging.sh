#!/bin/bash
# Deploy Dual-Model Orchestration to Staging Environment
# Date: 2026-12-19
# Author: Felix

set -e  # Exit on error

echo "=========================================="
echo "Dual-Model Orchestration - Staging Deployment"
echo "=========================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored messages
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if docker is installed
if ! command -v docker &> /dev/null; then
    print_error "Docker is not installed. Please install Docker first."
    exit 1
fi

print_info "Checking Docker installation..."
docker --version

# Check if docker-compose is installed
if ! command -v docker-compose &> /dev/null; then
    print_error "Docker Compose is not installed. Please install Docker Compose first."
    exit 1
fi

print_info "Checking Docker Compose installation..."
docker-compose --version

# Navigate to project directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$SCRIPT_DIR/.."
cd "$PROJECT_DIR"

print_info "Project directory: $PROJECT_DIR"

# Create .env.staging if it doesn't exist
if [ ! -f ".env.staging" ]; then
    print_info "Creating .env.staging from .env.example..."
    cp .env.example .env.staging
    print_warning "Please edit .env.staging with staging-specific configuration before proceeding."
else
    print_info "Using existing .env.staging"
fi

# Build Docker images for dual-model services
print_info "Building dual-model orchestrator service image..."
docker-compose -f docker-compose.yml --build-arg STAGING=true build dual_model_orchestrator_service

print_info "Building dual-model orchestrator consumer image..."
docker-compose -f docker-compose.yml --build-arg STAGING=true build dual_model_orchestrator_consumer

# Stop existing dual-model services if running
print_info "Stopping existing dual-model services (if any)..."
docker-compose -f docker-compose.yml down dual_model_orchestrator_service dual_model_orchestrator_consumer 2>/dev/null || true

# Start dual-model services in staging
print_info "Starting dual-model orchestrator services in staging..."
docker-compose -f docker-compose.yml up -d dual_model_orchestrator_service dual_model_orchestrator_consumer

# Wait for services to be healthy
print_info "Waiting for services to become healthy..."
sleep 10

# Check service health
print_info "Checking service health..."
docker-compose -f docker-compose.yml ps

echo ""
echo "=========================================="
echo "Staging Deployment Complete!"
echo "=========================================="
echo ""
echo "Next Steps:"
echo "1. Verify services are running: docker-compose ps"
echo "2. Check logs: docker-compose logs dual_model_orchestrator_service"
echo "3. Monitor routing decisions in evidence storage"
echo "4. Adjust thresholds if needed"
echo ""

# Show routing statistics endpoint (if available)
print_info "To view routing statistics:"
echo "  docker-compose logs -f dual_model_orchestrator_service | grep STATISTICS"
echo ""
