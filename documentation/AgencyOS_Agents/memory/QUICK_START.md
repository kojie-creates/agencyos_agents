# 🚀 AgencyOS Docker - Quick Start Guide

## Step 1: Copy Environment File (Required)
```bash
cp .env.example .env
```

Edit `.env` and update these values if needed:
- `RABBITMQ_HOST`: Change to your RabbitMQ IP if not using Docker RabbitMQ
- `SUPABASE_URL`: Your Supabase project URL
- `SUPABASE_SERVICE_ROLE_KEY`: Your Supabase service role key

## Step 2: Build & Start Services (Choose One)

### 🟢 Option A: Development (Easiest)
```bash
docker compose -f docker-compose-dev.yml up --build -d
```

### 🔵 Option B: Production (External Services)
```bash
docker compose -f docker-compose.prod.yml up --build -d
```

## Step 3: Check Status
```bash
# See all containers
docker compose ps

# View logs (follow output)
docker compose logs -f
```

## Step 4: Access RabbitMQ Management UI
```
http://localhost:15672
User: isig_admin
Pass: a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f
```

## Step 5: Stop Services (When Done)
```bash
docker compose down
```

---

## 🔧 Common Commands

| Command | Purpose |
|---------|---------|
| `docker compose logs -f` | View all service logs |
| `docker compose ps` | Check container status |
| `docker compose restart compliance_engine` | Restart one service |
| `docker compose up -d` | Restart all services |
| `docker compose exec rabbitmq rabbitmqctl list_queues` | Check RabbitMQ queues |

---

## 📚 Need Help?

- **Architecture Guide**: `DOCKERS_STARTUP_GUIDE.md`
- **Complete Docs**: `DOCKER_README.md`
- **Troubleshooting**: See the logs output above

---

## ✅ All Ready! Your Docker Startup is Complete.
