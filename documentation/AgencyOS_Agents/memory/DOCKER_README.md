# AgencyOS Docker Setup

## Quick Start Guide

### 1️⃣ **Development Mode** (Recommended for local testing)

```bash
# Build and start all services
docker compose -f docker-compose-dev.yml up --build -d

# View logs
docker compose -f docker-compose-dev.yml logs -f

# Stop services
docker compose -f docker-compose-dev.yml down
```

### 2️⃣ **Production Mode** (External RabbitMQ/Supabase)

```bash
# Build and start with external service connections
docker compose -f docker-compose.prod.yml up --build -d

# View logs
docker compose -f docker-compose.prod.yml logs -f
```

---

## 📋 Compose File Overview

### `docker-compose-dev.yml` - Development Environment
- **RabbitMQ**: Local instance on all interfaces (ports 5672, 15672)
- **Supabase**: Embedded PostgreSQL for development
- **Network**: Bridge network with `innerlight_net`
- **Best for**: Testing and development work

### `docker-compose.yml` - Default Configuration
- Uses settings from `.env` file
- RABBITMQ_HOST defaults to Docker service name (`rabbitmq`)
- SUPABASE_URL uses embedded database
- **Best for**: General use when no compose file specified

### `docker-compose.prod.yml` - Production Environment
- **RabbitMQ**: External connection (192.168.x.x or your host)
- **Supabase**: External Supabase instance
- **Management UI**: Exposed only on localhost (15672)
- **Best for**: Production deployments

---

## 🔧 Environment Variables (.env)

### Required Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `RABBITMQ_HOST` | `rabbitmq` | RabbitMQ hostname (`localhost` for dev, external IP for prod) |
| `RABBITMQ_PORT` | `5672` | RabbitMQ AMQP port |
| `RABBITMQ_USER` | N/A | RabbitMQ username |
| `RABBITMQ_PASSWORD` | N/A | RabbitMQ password |
| `RABBITMQ_VHOST` | `/` | RabbitMQ virtual host |
| `SUPABASE_URL` | N/A | Supabase connection URL |
| `SUPABASE_SERVICE_ROLE_KEY` | N/A | Supabase service role key |

### Optional Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `RABBITMQ_DEFAULT_USER` | `isig_admin` | User for entrypoint script |
| `RABBITMQ_DEFAULT_PASS` | (auto-generated) | Password for Docker user |
| `COMPLIANCE_ENGINE_MODE` | `orchestrator` | Engine mode |
| `COMPLIANCE_VALIDATOR_MODE` | `standalone` | Validator mode |

---

## 🚀 Service Architecture

```
┌───────────────────────────────────────────────┐
│           Compliance Engine                   │
│         (main.py - Orchestrator)              │
│  Dependencies: MessageBus, Validator, State   │
└───────────────────────────────────────────────┘
                ↕ RabbitMQ Queue (compliance_events)
    ┌───────────────────────┬─────────────────────┐
    ▼                       ▼                     ▼
RabbitMQ        Compliance Validator     External LLM
(5672/15672)  (validation.py)          (LLM_PORT)
```

---

## 🔍 Management & Monitoring

### RabbitMQ Management UI

```bash
# Development
http://localhost:15672

# Production
http://localhost:15672

# Credentials from .env
Username: RABBITMQ_DEFAULT_USER
Password: RABBITMQ_DEFAULT_PASS
```

### View Logs by Service

```bash
# All services (follow output)
docker compose logs -f

# Specific service
docker compose logs compliance_engine -f
docker compose logs rabbitmq -f

# Last N lines
docker compose logs --tail=100
```

---

## 🐛 Troubleshooting

### RabbitMQ Connection Issues

```bash
# Check RabbitMQ health
docker compose exec rabbitmq rabbitmq-diagnostics ping

# List virtual hosts
docker compose exec rabbitmq rabbitmqctl list_vhosts

# Reset user permissions
docker compose exec rabbitmq rabbitmqctl set_permissions -p "/" ".*" ".*" ".*"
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
# View detailed Python logs (last 100 lines)
docker compose logs compliance_engine --tail=100

# Check application health endpoint
curl http://localhost:8080/health  # If available
```

---

## 📦 Docker Image Commands

### Build Custom Image

```bash
# Build with custom tag
docker build -t agencyos-compliance-engine:v1.0 .

# Build and tag for production
docker build -t agencyos-compliance-engine:prod .
```

### Manual Container Run

```bash
# Run compliance engine manually
docker run --env-file .env \
    -v $(pwd)/src:/app/src:ro \
    -e RABBITMQ_HOST=rabbitmq \
    -e SUPABASE_URL=https://your-project.supabase.co/ \
    agencyos-compliance-engine:v1.0
```

---

## 🔐 Security Checklist

- [ ] Never commit `.env` files to git
- [ ] Use strong passwords for RabbitMQ and PostgreSQL
- [ ] Restrict Management UI (port 15672) to localhost only
- [ ] Validate Supabase keys are not exposed in public repos
- [ ] Use environment variable injection, not hardcoded values

---

## 📊 Resource Limits (Optional)

Add these to your compose file if you need to limit resources:

```yaml
services:
  compliance_engine:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '0.5'
          memory: 512M
```

---

## 🚢 Rolling Updates

For production deployments with rolling updates:

```yaml
services:
  compliance_engine:
    deploy:
      replicas: 2
      update_config:
        parallelism: 1
        delay: 10s
```

---

## 📖 Additional Resources

- **Architecture**: See `docs/` directory for ADR documents
- **API Contracts**: Check `src/contracts/` for service contracts
- **Service Definitions**: Review `src/services/` for component docs

---

## 🆘 Support

For issues:
1. Check logs in order: `compliance_engine` → `rabbitmq` → `supabase`
2. Verify `.env` file exists and contains required variables
3. Ensure RabbitMQ vhost and user permissions are set correctly
4. Confirm network connectivity to external services (if using prod config)
