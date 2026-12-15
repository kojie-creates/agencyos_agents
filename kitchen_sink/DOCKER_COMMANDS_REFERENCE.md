# DOCKER COMMANDS REFERENCE FOR AGENCYOS COMPLIANCE SERVICES

## Environment Setup (Required Before Docker Calls)

```bash
export PATH="/c/Users/felix/Desktop/workspace/agencyos_agents/.agencyos_virtenv/Scripts:$PATH"
cd "C:/Users/felix/Desktop/workspace/agencyos_agents"
# Then run docker commands below
```

---

## Available Docker Commands

### Core Commands

| Command               | Description              | Example                             |
| --------------------- | ------------------------ | ----------------------------------- | -------------- |
| `docker images`       | List local images        | `docker images                      | grep agencyos` |
| `docker ps`           | List running containers  | `docker ps -a`                      |
| `docker stop <name>`  | Stop container           | `docker stop bunny_rabbit`          |
| `docker rm <name>`    | Remove stopped container | `docker rm bunny_rabbit`            |
| `docker pull <image>` | Pull image from registry | `docker pull rabbitmq:3-management` |

---

## Docker Compose Commands (Primary Usage)

### Build Commands

| Command                           | Description                | Example                                             |
| --------------------------------- | -------------------------- | --------------------------------------------------- |
| `docker-compose build`            | Build all services         | `docker-compose build --no-cache compliance_engine` |
| `docker-compose build <service>`  | Build specific service     | `docker-compose build --no-cache rabbitmq`          |
| `docker-compose build --parallel` | Build in parallel (faster) | `docker-compose build --parallel`                   |

### Runtime Commands

| Command                          | Description                         | Example                                    |
| -------------------------------- | ----------------------------------- | ------------------------------------------ |
| `docker-compose up -d`           | Start all services in detached mode | `docker-compose up -d`                     |
| `docker-compose up -d <service>` | Start specific service              | `docker-compose up -d compliance_engine`   |
| `docker-compose start`           | Start stopped containers            | `docker-compose start`                     |
| `docker-compose restart`         | Restart services                    | `docker-compose restart compliance_engine` |

### Management Commands

| Command               | Description                        | Example                       |
| --------------------- | ---------------------------------- | ----------------------------- |
| `docker-compose down` | Stop and remove containers/volumes | `docker-compose down -v`      |
| `docker-compose stop` | Stop running containers            | `docker-compose stop`         |
| `docker-compose kill` | Force stop containers              | `docker-compose kill --force` |
| `docker-compose rm`   | Remove stopped containers          | `docker-compose rm --stop`    |

### Monitoring Commands

| Command                        | Description                           | Example                                                |
| ------------------------------ | ------------------------------------- | ------------------------------------------------------ |
| `docker-compose ps`            | Show container status                 | `docker-compose ps`                                    |
| `docker-compose logs [-f]`     | View logs (follow mode)               | `docker-compose logs -f compliance_engine`             |
| `docker-compose logs --tail=N` | Last N log lines                      | `docker-compose logs --tail=100 compliance_validation` |
| `docker-compose ps -a`         | Show all containers including stopped | `docker-compose ps -a`                                 |

### Configuration Commands

| Command                 | Description                     | Example                 |
| ----------------------- | ------------------------------- | ----------------------- |
| `docker-compose config` | Display resolved compose config | `docker-compose config` |
| `docker-compose images` | List images used by services    | `docker-compose images` |
| `docker-compose pull`   | Pull all service images         | `docker-compose pull`   |

### Utility Commands

| Command                                   | Description                  | Example                                                          |
| ----------------------------------------- | ---------------------------- | ---------------------------------------------------------------- |
| `docker-compose exec <service> <command>` | Execute command in container | `docker-compose exec compliance_engine bash`                     |
| `docker-compose run <service> <command>`  | Run one-off command          | `docker-compose run compliance_engine python -c "print('test')"` |
| `docker-compose scale`                    | Scale services to N replicas | `docker-compose scale compliance_engine=2`                       |

---

## Common Workflows

### Full Clean Rebuild and Deploy

```bash
export PATH="/c/Users/felix/Desktop/workspace/agencyos_agents/.agencyos_virtenv/Scripts:$PATH"
cd "C:/Users/felix/Desktop/workspace/agencyos_agents"

# Stop and clean up everything
docker-compose down -v

# Pull fresh images (optional, skips if already present)
docker-compose pull

# Build with cache cleared (slower but clean)
docker-compose build --no-cache --parallel

# Start services
docker-compose up -d

# Wait for startup
sleep 60

# Verify status
docker-compose ps

# View logs
docker-compose logs -f compliance_engine
```

### Service-Specific Rebuild

```bash
export PATH="/c/Users/felix/Desktop/workspace/agencyos_agents/.agencyos_virtenv/Scripts:$PATH"
cd "C:/Users/felix/Desktop/workspace/agencyos_agents"

# Rebuild only compliance_engine
docker-compose build --no-cache compliance_engine

# Restart all services to pick up changes
docker-compose restart

# Verify status
docker-compose ps
```

### Troubleshooting Commands

```bash
# Check container health
docker-compose ps -a

# View recent errors
docker-compose logs --tail=50 compliance_engine

# View full error history
docker-compose logs --tail=ALL compliance_validation | grep -i error

# Execute command in running container
docker-compose exec supabase bash
docker-compose exec compliance_engine python main.py

# Check if RabbitMQ is healthy
docker-compose logs bunny_rabbit | grep -i healthy

# Check database connectivity
docker-compose exec supabase psql -c "SELECT 1 as connected;"
```

### Cache Management

```bash
# Clear all Docker cache (images, volumes)
docker-compose down -v
docker system prune -f --volumes

# Or just remove specific images
docker rmi agencyos_compliance_engine:latest
docker rmi agencyos_compliance_validation:latest
```

---

## Project-Specific Services

### Defined in docker-compose.yml:

1. **rabbitmq** (bunny_rabbit) - RabbitMQ message broker
2. **supabase** (agencyos_agents_supabase) - PostgreSQL database
3. **compliance_engine** (agencyos_compliance_engine) - Main orchestrator service
4. **compliance_validation** (agencyos_compliance_validation) - Validation service

---

## Environment Variables (.env file)

```bash
RABBITMQ_HOST=192.168.68.106
RABBITMQ_PORT=5672
RABBITMQ_USER=isig_admin
RABBITMQ_PASSWORD=a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f
RABBITMQ_VHOST=ISIG_AgentGateway_v4

SUPABASE_URL=https://upqbjkgdiohyfoqzamkh.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<configured>

POSTGRES_HOST=supabase
POSTGRES_DB=Orin
POSTGRES_USER=isig_admin
POSTGRES_PASSWORD=LovingParent2026!
```

---

## Quick Reference Commands

```bash
# Start all services
export PATH="/c/Users/felix/Desktop/workspace/agencyos_agents/.agencyos_virtenv/Scripts:$PATH"
cd "C:/Users/felix/Desktop/workspace/agencyos_agents"
docker-compose up -d

# Check status
docker-compose ps

# View logs
docker-compose logs -f compliance_engine

# Stop all services
docker-compose down

# Rebuild and restart
docker-compose build --no-cache compliance_engine compliance_validation
docker-compose up -d
```

---

Generated: 2026-12-04T05:00:00Z
