# 🐰 RabbitMQ Configuration - COMPLETE

## ✅ Vhost Configuration

```bash
$ rabbitmqctl list_vhosts
name
agencyos
```

- **Vhost Name**: `agencyos` (no leading slash)
- **Status**: ✅ Created and active
- **Access**: All configured users have full permissions

---

## 👥 Users in 'agencyos' Vhost

| User | Tags | Permissions | Role |
|------|------|-------------|-------|
| `pi.gemma` | [] | .* .* .* | Full access |
| `hobo.omni` | [] | .* .* .* | Full access |
| `bio.qwen-bit` | [] | .* .* .* | Full access |
| `bio.qwen-byte` | [] | .* .* .* | Full access |
| `isig_admin` | [administrator] | .* .* .* | Administrator |

### Passwords (from .env file)
- **pi.gemma**: `PI_GEMMA_PASSWORD`
- **hobo.omni**: `HOBO_OMNI_PASSWORD`
- **bio.qwen-bit**: `BIO_QWEN_BIT_PASSWORD`
- **bio.qwen-byte**: `BIO_QWEN_BYTE_PASSWORD`

---

## 🔐 Permissions Matrix

All users have full permissions on vhost `agencyos`:

| User | Configure | Write | Read |
|------|-----------|-------|------|
| pi.gemma | ✅ .* | ✅ .* | ✅ .* |
| hobo.omni | ✅ .* | ✅ .* | ✅ .* |
| bio.qwen-bit | ✅ .* | ✅ .* | ✅ .* |
| bio.qwen-byte | ✅ .* | ✅ .* | ✅ .* |
| isig_admin (admin) | ✅ .* | ✅ .* | ✅ .* |

---

## 📦 Running Infrastructure Services

| Service | Port | Status | Purpose |
|---------|------|--------|---------|
| **RabbitMQ** | 5672, 15672 | ✅ Healthy | Message broker with `agencyos` vhost |
| **Supabase/PostgreSQL** | 5432 | ✅ Healthy | Database for transactions |
| **Intake Gateway** | 8080 | ✅ Running | Event intake service |
| **Knowledge Linker** | 8084 | ✅ Running | Knowledge base linking |
| **State Service RPC** | 8086 | ✅ Running | RPC interface |
| **Prometheus** | 9090 | ✅ Running | Metrics collection |
| **Grafana** | 3000 | ✅ Running | Monitoring dashboard |

---

## 🖥️ Access Points

### RabbitMQ Management UI
- **URL**: http://localhost:15672
- **Username**: `isig_admin`
- **Password**: From `.env` file

### Application Services
- **Intake Gateway**: http://localhost:8080
- **Knowledge Linker**: http://localhost:8084
- **State Service RPC**: http://localhost:8086
- **UI Server**: http://localhost:8090

---

## 📝 How These Services Connect

The following services now have proper authentication to connect:

1. **message_bus_client** - Uses `agencyos` vhost + authenticated user
2. **runner_service** - Uses `agencyos` vhost + authenticated user
3. **trace_consumer** - Uses `agencyos` vhost + authenticated user

All services are configured to use:
- Vhost: `agencyos` (not `/agencyos`)
- User: One of the scoped users above
- Password: From `.env` file

---

## ✅ Verification Commands

```bash
# List vhosts
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts

# List users in agencyos vhost
docker exec agent_runner_rabbitmq rabbitmqctl list_users -p agencyos

# List permissions
docker exec agent_runner_rabbitmq rabbitmqctl list_permissions -p agencyos

# List queues (will be created by services on startup)
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
```

---

**Configuration Date**: 2026-12-17  
**Status**: ✅ Complete and operational  
**Vhost**: `agencyos` with full user permissions  
