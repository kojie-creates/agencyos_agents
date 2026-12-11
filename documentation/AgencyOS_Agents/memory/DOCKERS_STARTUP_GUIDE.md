# AgencyOS Docker Startup Guide

This guide covers building and running the AgencyOS Compliance Engine system using Docker Compose.

## Overview

The system consists of three main services:

1. **RabbitMQ** - Message broker (management + data)
2. **Supabase PostgreSQL** - State/memory database (external connection or embedded)
3. **Compliance Engine Services** - Python-based orchestrator and validator

## Quick Start Commands

### Development Environment (`docker-compose-dev.yml`)

```bash
# Build and start all services
docker compose -f docker-compose-dev.yml up --build -d

# View logs
docker compose -f docker-compose-dev.yml logs -f

# Stop services
docker compose -f docker-compose-dev.yml down
```

### Production Environment (`docker-compose.yml`)

```bash
# Build and start with production settings
docker compose -f docker-compose.yml up --build -d

# View logs
docker compose -f docker-compose.yml logs -f
```

## Service Architecture

```
┌─────────────────────────────────────────────┐
│           Compliance Engine                 │
│              (main.py)                      │
│  Orchestrates: MessageBus, Validator,       │
│                  EvidenceStore, StateEntry   │
└─────────────────────────────────────────────┘
                ↕ RabbitMQ Queue
┌─────────────────────────────────────────────┐
│            Compliance Validator             │
│           (validation.py)                   │
│  Independently validates messages           │
└─────────────────────────────────────────────┘
          ↕↕
    ┌───────────────┬──────────────┐
    ▼               ▼              ▼
RabbitMQ    Supabase      External LLM
(15672/5672) (5432)       (LLM_PORT)
```

## Configuration Files

### `.env` - Environment Variables

```bash
# Required: RabbitMQ connection
RABBITMQ_HOST=rabbitmq          # 'rabbitmq' for Docker, external IP for production
RABBITMQ_PORT=5672
RABBITMQ_USER=isig_admin
RABBITMQ_PASSWORD=newpassword123
RABBITMQ_VHOST=/               # Use '/' for dev, custom vhost for prod

# Required: Supabase connection
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key

# Optional: RabbitMQ Docker defaults (used by entrypoint script)
RABBITMQ_DEFAULT_USER=isig_admin
RABBITMQ_DEFAULT_PASS=a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f
```

### `docker-compose-dev.yml` - Development Settings

- **RabbitMQ**: Local instance (ports 5672, 15672 exposed)
- **VHost**: Default `/` for testing
- **Network**: Bridge network with `innerlight_net`

### `docker-compose.yml` - Production Settings

- **RabbitMQ**: External connection (`RABBITMQ_HOST=192.168.x.x`)
- **Supabase**: Embedded PostgreSQL (for testing) or external Supabase
- **VHost**: Custom vhost support (e.g., `/agencyos`)

### `docker-compose.new.yml` - Partial Template

This file is currently a work-in-progress. Use the other two files for now.

## Dockerfile Changes Applied

1. **Cross-Platform CMD**: Changed from `powershell main.py` to `./docker-entrypoint.sh`
2. **Entrypoint Script**: Updated to handle vhost creation and database initialization
3. **Layer Caching**: Dependencies installed before copying application code

## Entry Point Script Features

The `docker-entrypoint.sh` script:

1. Creates RabbitMQ vhost if it doesn't exist
2. Sets user permissions for the vhost
3. Waits for Supabase PostgreSQL to be ready
4. Initializes database tables (one-time setup)
5. Starts `main.py` orchestration logic

## Common Operations

### View Logs by Service

```bash
# All services
docker compose logs -f

# Specific service
docker compose logs -f compliance_engine
docker compose logs -f rabbitmq

# Follow a specific container
docker logs -f agencyos_compliance_engine
```

### Restart Services

```bash
# Restart one service
docker compose restart compliance_engine

# Restart all services
docker compose up -d
```

### Access Management UI

```bash
# Development: http://localhost:15672
# Production: http://RABBITMQ_HOST_PORT:15672
# Credentials from .env (RABBITMQ_DEFAULT_USER/PASS)
```

### Database Queries (Supabase)

Use Supabase CLI or pgAdmin with your connection settings.

## Troubleshooting

### RabbitMQ Connection Issues

```bash
# Check RabbitMQ health
docker compose exec rabbitmq rabbitmq-diagnostics ping

# List virtual hosts
docker compose exec rabbitmq rabbitmqctl list_vhosts

# List users
docker compose exec rabbitmq rabbitmqctl list_users
```

### Supabase Connection Issues

```bash
# Check database connectivity
docker compose exec supabase pg_isready -h localhost -p 5432

# View PostgreSQL logs
docker compose logs supabase | grep "postgresql"
```

### Python Service Crashes

```bash
# View detailed Python logs
docker compose logs compliance_engine --tail=100

# Check application health
curl http://localhost:8080/health  # If health endpoint exists
```

## Building the Image Manually

```bash
# Build with tags
docker build -t agencyos-compliance-engine .

# Run with environment variables
docker run --env-file .env \
    -v $(pwd)/src:/app/src:ro \
    -e RABBITMQ_HOST=rabbitmq \
    -e SUPABASE_URL=your-url \
    agencyos-compliance-engine
```

## Security Considerations

1. **Environment Variables**: Never commit `.env` files to git
2. **RabbitMQ Passwords**: Use strong passwords in production
3. **Supabase Key**: Service role key should only be used in trusted environments
4. **Network Isolation**: RabbitMQ management UI (port 15672) should only be exposed locally

## Next Steps (Future Work)

- [ ] Add health checks for Python services
- [ ] Implement graceful shutdown handlers
- [ ] Add container resource limits (CPU, memory)
- [ ] Configure log aggregation (ELK/EFK stack)
- [ ] Set up monitoring (Prometheus + Grafana)
- [ ] Implement rolling updates strategy

## Support

For issues:
1. Check logs in order: `compliance_engine` → `rabbitmq` → `supabase`
2. Verify environment variables match your infrastructure
3. Ensure RabbitMQ vhost and user permissions are set correctly
4. Confirm Supabase tables exist or will be created on startup
