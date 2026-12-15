#!/bin/bash
# ==================================================
# AgencyOS Docker Build & Test Script
# ==================================================

set -e  # Exit on error

echo "=========================================="
echo "AgencyOS Docker Build & Test Suite"
echo "=========================================="
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

print_status() {
    echo -e "${GREEN}[OK]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to check Docker is available
check_docker() {
    if ! command -v docker &> /dev/null; then
        print_error "Docker is not installed. Please install Docker first."
        exit 1
    fi
    
    if ! docker info &> /dev/null; then
        print_error "Docker daemon is not running. Please start Docker first."
        exit 1
    fi
    
    print_status "Docker is ready"
}

# Function to check .env file exists
check_env_file() {
    if [ ! -f ".env" ]; then
        print_warning ".env file not found. Copy .env.example to .env first:"
        echo "  cp .env.example .env"
        exit 1
    fi
    print_status ".env file found"
}

# Function to validate docker-compose files
validate_compose() {
    echo ""
    echo "Validating Docker Compose files..."
    
    for compose_file in docker-compose.yml docker-compose-dev.yml docker-compose.prod.yml; do
        if [ -f "$compose_file" ]; then
            print_status "Found: $compose_file"
        else
            print_error "Missing: $compose_file"
            exit 1
        fi
    done
    
    # Validate YAML syntax
    for compose_file in docker-compose.yml docker-compose-dev.yml docker-compose.prod.yml; do
        if [ -f "$compose_file" ]; then
            echo ""
            print_status "Validating YAML syntax in $compose_file..."
            if command -v python3 &> /dev/null; then
                python3 -c "import yaml; yaml.safe_load(open('$compose_file'))" 2>/dev/null
            else
                print_warning "Python not available for YAML validation, skipping..."
            fi
        fi
    done
}

# Function to build the image
build_image() {
    local TAG="${1:-test}"
    
    echo ""
    echo "Building Docker image..."
    print_status "Building agencyos-compliance-engine:$TAG"
    
    docker build -t "agencyos-compliance-engine:$TAG" \
        --progress=plain \
        . || {
        print_error "Build failed!"
        exit 1
    }
    
    print_status "Image built successfully: agencyos-compliance-engine:$TAG"
}

# Function to test Docker Compose syntax
test_compose_syntax() {
    local COMPOSE_FILE="${1:-docker-compose-dev.yml}"
    
    echo ""
    echo "Testing Docker Compose syntax for $COMPOSE_FILE..."
    docker compose -f "$COMPOSE_FILE" config || {
        print_error "Compose syntax error in $COMPOSE_FILE"
        exit 1
    }
    print_status "Syntax validated successfully"
}

# Function to show startup commands
show_startup_commands() {
    echo ""
    echo "=========================================="
    echo "Quick Start Commands:"
    echo "=========================================="
    echo ""
    echo "# Development (local RabbitMQ, embedded Postgres)"
    echo "docker compose -f docker-compose-dev.yml up --build -d"
    echo ""
    echo "# Production (external RabbitMQ/Supabase)"
    echo "docker compose -f docker-compose.prod.yml up --build -d"
    echo ""
    echo "# View logs (follow output)"
    echo "docker compose logs -f"
    echo ""
    echo "# Stop all services"
    echo "docker compose down"
    echo ""
    echo "# Access RabbitMQ Management UI"
    echo "http://localhost:15672"
    echo "User: $(grep 'RABBITMQ_DEFAULT_USER' .env 2>/dev/null || echo 'isig_admin')"
    echo "Pass: $(grep 'RABBITMQ_DEFAULT_PASS' .env 2>/dev/null | cut -d= -f2)"
}

# Main execution
main() {
    check_docker
    check_env_file
    
    # Check if specific build command was provided
    if [ "${1}" = "--build" ] || [ "${1}" = "-b" ]; then
        local TAG="${2:-latest}"
        build_image "$TAG"
    fi
    
    # If no specific action, just validate and show commands
    test_compose_syntax "docker-compose-dev.yml"
    
    show_startup_commands
}

main "$@"
