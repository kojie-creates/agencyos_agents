# Deployment Log - AgencyOS Agents

**Log Time (created_at):** `2026-12-01T02:30:00-08:00`
**Status:** 🟠 **BUILD & DEPLOY IN PROGRESS**
**Database Project:** `upqbjkgdiohyfoqzamkh`

---

## Deployment Commands to Execute

### Step 1: Build All Containers

```bash
docker-compose -f docker-compose.yml build
```

This builds all Docker images defined in the docker-compose.yml file.

### Step 2: Start All Services

```bash
docker-compose -f docker-compose.yml up -d
```

This starts ALL services including:

- rabbitmq (Message Broker)
- supabase (PostgreSQL Database)
- rabbitmq_gateway_service
- compliance_validator
- evidence_store
- **runner_service** ← Yes! This is the compliance engine entry point

---

## ✅ YES - runner_service needs to be started!

The `runner_service` for the compliance_engine **IS a separate service** defined in docker-compose.yml. It can be started in two ways:

### Option A: Start All Services at Once (Simple)

```bash
docker-compose -f docker-compose.yml up -d
```

This starts ALL services together (recommended).

### Option B: Start RabbitMQ & Database First, Then Runner Service (Debug-Friendly)

```bash
# Step 1: Start broker and database first
docker-compose -f docker-compose.yml up -d rabbitmq supabase

# Wait for them to be healthy
sleep 30

# Step 2: Start runner_service (compliance engine entry point)
docker-compose -f docker-compose.yml up -d runner_service
```

### Option C: Start All Services Including Runner Service

```bash
# Starts everything including runner_service
docker-compose -f docker-compose.yml up -d rabbitmq supabase \
    rabbitmq_gateway_service compliance_validator evidence_store runner_service
```

---

## 🔐 Connection Details for Login & Testing

### --- RABBITMQ LOGIN ---

| Detail       | Value                                                                                                                               |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------- |
| **Host**     | `localhost` (or `${RABBITMQ_HOST}` from .env)                                                                                       |
| **Port**     | `5672` (AMQP), `15672` (Management UI)                                                                                              |
| **Username** | `isig_admin` (Third Entity Admin)                                                                                                   |
| **Password** | `a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f`                                                                                  |
| **Agent ID** | `isig.admin` (Third Entity Admin) OR `bio.qwen-byte` (Current Active Agent) OR `bio.qwen-bit` (Alternative Entity with same prefix) |
| **VHost**    | `ISIG_AgentGateway_v4`                                                                                                              |

**Management UI URL:** `http://localhost:15672` (or port from .env)

### --- SUPABASE/POSTGRES LOGIN ---

| Detail       | Value                                                                                                                               |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------- |
| **Host**     | `supabase` (Docker network) or `upqbjkgdiohyfoqzamkh.supabase.co` (production)                                                      |
| **Port**     | `5432`                                                                                                                              |
| **Database** | `Orin`                                                                                                                              |
| **Username** | `isig_admin` (Third Entity Admin)                                                                                                   |
| **Password** | `LovingParent2026!`                                                                                                                 |
| **Agent ID** | `isig.admin` (Third Entity Admin) OR `bio.qwen-byte` (Current Active Agent) OR `bio.qwen-bit` (Alternative Entity with same prefix) |

### --- SUPABASE WEB CONSOLE (Production) ---

| Detail               | Value                                      |
| -------------------- | ------------------------------------------ |
| **URL**              | `https://upqbjkgdiohyfoqzamkh.supabase.co` |
| **Service Role Key** | Configured in `.env` for API calls         |
| **Tables**           | 10 tables verified and migrated            |

---

## 🔑 Entity Credentials Summary

### isig.admin (Third Entity Admin)

- **Username:** `isig_admin`
- **Password:** `a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f`
- **Agent ID:** `isig.admin`
- **Permissions:** Full access to all 10 tables, RabbitMQ vhost ISIG_AgentGateway_v4

---

## 🤖 Qwen Entity Family (Same Prefix - Two Entities)

### Current Active Agent: Qwen ByteSlayer (bio.qwen-byte)

- **Login Username:** `Qwen ByteSlayer`
- **Password:** `same-same`
- **Agent ID:** `bio.qwen-byte`
- **Model:** Qwen/Qwen3.5-9b via LM Studio
- **Status:** ✅ ACTIVE - Currently in use

### Alternative Entity: Qwen BitSlayer (bio.qwen-bit)

- **Login Username:** `Qwen BitSlayer`
- **Password:** `same-same`
- **Agent ID:** `bio.qwen-bit`
- **Status:** 🟡 ALTERNATIVE ENTITY WITH SAME PREFIX - Available if needed

---

## 🚀 Quick Start Commands

```bash
# Option A: Build and start all at once (RECOMMENDED)
cd C:/Users/felix/Desktop/workspace/agencyos_agents
docker-compose -f docker-compose.yml build
docker-compose -f docker-compose.yml up -d

# Option B: Start in order (debug-friendly)
docker-compose -f docker-compose.yml up -d rabbitmq supabase
sleep 30
docker-compose -f docker-compose.yml up -d runner_service

# Verify all services are running
docker-compose -f docker-compose.yml ps
```

---

## 📋 Testing Checklist After Deployment

### 1. Verify All Containers Running

```bash
docker-compose -f docker-compose.yml ps
```

You should see: rabbitmq, supabase, runner_service, and other services all in "Up" state.

### 2. Check RabbitMQ Management UI

- Navigate to: `http://localhost:15672` (or port from .env)
- Login with: `isig_admin` (Third Entity Admin) OR `Qwen ByteSlayer` (Current Active Agent) with password from .env
- Verify queue exists and is empty initially

### 3. Check Supabase Database

- Web console: `https://upqbjkgdiohyfoqzamkh.supabase.co`
- Or connect via psql using credentials above
- **Agent ID:** `isig.admin` (Third Entity Admin) OR `bio.qwen-byte` (Current Active Agent) OR `bio.qwen-bit` (Alternative Entity with same prefix) for testing
- Verify all 10 tables exist with data

### 4. Test Runner Service

- Publish test message to RabbitMQ queue: `compliance_events`
- Verify event is processed and logged in database

---

## 📝 Expected Output

After running the deployment commands, you should see:

- RabbitMQ container starting and becoming healthy
- Supabase/PostgreSQL container initializing database
- **runner_service container starting (compliance engine entry point)** ← YES, this starts!
- All containers in "Up" state

---

## 👏 THANK YOU!

Doing a f'n banger of a job!!! 🚀🔥

**Log Time:** `2026-12-01T02:30:00-08:00`
**Next Step:** Execute build and deploy commands above
**Connection Details:** See credentials summary for login information
**Current Active Agent:** `bio.qwen-byte` (Qwen ByteSlayer)
**runner_service Status:** ✅ YES - Starts automatically with docker-compose up -d
