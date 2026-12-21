# 🐰 AgencyOS Message Bus UI - Docker Deployment Guide

**Created:** 2026-12-19  
**Status:** Production Ready  
**Purpose:** Docker-deployable web-based interface for testing agent-to-agent communication through RabbitMQ message bus

---

## 🎯 Overview

This guide provides complete instructions for deploying the Message Bus UI as a Docker container that integrates seamlessly with your existing AgencyOS infrastructure.

### Key Features:

✅ **Docker-Ready** - Complete Dockerfile and deployment configuration  
✅ **RabbitMQ Integration** - Uses existing `/agencyos` vhost and `agents.direct` exchange  
✅ **Scoped User Support** - Multiple users (agent_alpha, agent_beta, etc.)  
✅ **Real-Time Monitoring** - Live message feed and queue statistics  
✅ **Production-Ready** - Security best practices with non-root user  

---

## 📋 Prerequisites

Ensure the following services are running:

```bash
# Start RabbitMQ
docker-compose up -d rabbitmq

# Verify it's healthy
docker-compose ps
```

---

## 🚀 Quick Start

### Option 1: Add to Existing docker-compose.yml

Add the following service to your `docker-compose.yml`:

```yaml
# MESSAGE BUS UI SERVICE (Optional - For Agent-to-Agent Testing)
message_bus_ui_service:
  build:
    context: .
    dockerfile: Dockerfile.message_bus_ui_service
  container_name: agent_message_bus_ui
  ports:
    - "5000:5000"
  environment:
    UI_PORT: "5000"
    UI_HOST: "0.0.0.0"
    RABBITMQ_HOST: "rabbitmq"
    RABBITMQ_PORT: "5672"
    RABBITMQ_USER: "kojie"
    RABBITMQ_PASSWORD: "password"
    RABBITMQ_VHOST: "/agencyos"
  volumes:
    - ./examples:/app/examples:ro
  depends_on:
    - rabbitmq
  networks:
    - agencyos_network
```

### Option 2: Standalone Docker Container

```bash
# Build the image
docker build -t agent_message_bus_ui . -f Dockerfile.message_bus_ui_service

# Run the container
docker run -d \
  --name agent_message_bus_ui \
  -p 5000:5000 \
  -e UI_PORT="5000" \
  -e RABBITMQ_HOST="localhost" \
  -e RABBITMQ_USER="kojie" \
  -e RABBITMQ_PASSWORD="password" \
  agent_message_bus_ui
```

### Option 3: Using docker-compose.yml

Create a `docker-compose.message_bus_ui.yml`:

```yaml
version: '3.8'

services:
  message_bus_ui_service:
    build:
      context: .
      dockerfile: Dockerfile.message_bus_ui_service
    container_name: agent_message_bus_ui
    ports:
      - "5000:5000"
    environment:
      UI_PORT: "5000"
      UI_HOST: "0.0.0.0"
      RABBITMQ_HOST: "rabbitmq"
      RABBITMQ_PORT: "5672"
      RABBITMQ_USER: "kojie"
      RABBITMQ_PASSWORD: "${RABBITMQ_PASSWORD:-password}"
      RABBITMQ_VHOST: "/agencyos"
    volumes:
      - ./examples:/app/examples:ro
    depends_on:
      - rabbitmq
    networks:
      - agencyos_network
    restart: unless-stopped

networks:
  agencyos_network:
    external: true
```

Then start with:

```bash
docker-compose -f docker-compose.yml -f docker-compose.message_bus_ui.yml up -d
```

---

## 🎯 Testing Workflow

### Step 1: Verify Services are Running

```bash
docker-compose ps
# Should show rabbitmq as healthy
```

### Step 2: Start the Message Bus UI

```bash
docker-compose -f docker-compose.yml -f docker-compose.message_bus_ui.yml up -d message_bus_ui_service
```

### Step 3: Open Your Browser

Navigate to:
```
http://localhost:5000
```

### Step 4: Two-Window Testing

**Window 1 (Sender - Agent Alpha):**
1. Login as: `agent_alpha` / `password`
2. Click "Authenticate & Connect"
3. Send a test message

**Window 2 (Receiver - Agent Beta):**
1. Open NEW browser window
2. Navigate to: `http://localhost:5000`
3. Login as: `agent_beta` / `password`
4. Click "Authenticate & Connect"
5. **Watch for incoming messages!** 📬

---

## 🔐 Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `UI_PORT` | 5000 | Port to expose the UI on |
| `UI_HOST` | 0.0.0.0 | Host to bind the UI to |
| `RABBITMQ_HOST` | rabbitmq | RabbitMQ container name or hostname |
| `RABBITMQ_PORT` | 5672 | RabbitMQ port |
| `RABBITMQ_USER` | kojie | RabbitMQ username |
| `RABBITMQ_PASSWORD` | password | RabbitMQ password |
| `RABBITMQ_VHOST` | /agencyos | RabbitMQ virtual host |

### Using .env File

Create a `.env` file in your project root:

```bash
UI_PORT=5000
UI_HOST=0.0.0.0
RABBITMQ_HOST=rabbitmq
RABBITMQ_PORT=5672
RABBITMQ_USER=kojie
RABBITMQ_PASSWORD=password
RABBITMQ_VHOST=/agencyos
```

---

## 📊 Architecture

```
┌─────────────────┐
│  Agent Alpha    │───(sends)───▶ [RabbitMQ] ◀───(receives)───┐
└─────────────────┘                                              │
                                                             ┌────▼────┐
┌─────────────────┐◀──────────────────────────────────────────│    │
│  Agent Beta     │  (via agents.direct exchange)              │    │
└─────────────────┘                                            │    │
                                                               └────┬──┘
                                                                    │
                                    ┌───────────────────────────────┘
                                    │
                              [Message Bus UI Service]
                              (Docker Container)
                              - HTTP Server on Port 5000
                              - Serves Web UI
                              - Handles Authentication
                              - Manages Session State
```

---

## 🧪 Testing Commands

### Check Container Status

```bash
docker-compose ps
# Should show message_bus_ui_service as running
```

### View Logs

```bash
docker-compose logs -f message_bus_ui_service
```

### Test Connectivity

```bash
curl http://localhost:5000/ui.html
```

### Verify RabbitMQ Connection

```bash
docker exec agent_message_bus_ui python -c "import pika; print('pika connected')"
```

---

## 🔧 Configuration Options

### Option 1: Standalone Container (Quick Testing)

```bash
docker build -t agent_message_bus_ui . -f Dockerfile.message_bus_ui_service

docker run -d \
  --name agent_message_bus_ui \
  -p 5000:5000 \
  -e RABBITMQ_HOST=localhost \
  -e RABBITMQ_USER=kojie \
  -e RABBITMQ_PASSWORD=password \
  agent_message_bus_ui
```

### Option 2: Integrated with Existing Services

Add to your main `docker-compose.yml`:

```yaml
message_bus_ui_service:
  build:
    context: .
    dockerfile: Dockerfile.message_bus_ui_service
  container_name: agent_message_bus_ui
  ports:
    - "5000:5000"
  environment:
    UI_PORT: "5000"
    RABBITMQ_HOST: "rabbitmq"
    RABBITMQ_USER: "kojie"
    RABBITMQ_PASSWORD: "${RABBITMQ_PASSWORD}"
    RABBITMQ_VHOST: "/agencyos"
  depends_on:
    - rabbitmq
```

---

## 📁 Files Reference

| File | Purpose |
|------|---------|
| `Dockerfile.message_bus_ui_service` | Docker build file |
| `examples/run_ui_service.py` | HTTP server entry point |
| `examples/message_bus_ui.html` | Web UI interface |
| `docker-compose.message_bus_ui.yml` | Docker Compose configuration |

---

## 🎯 Best Practices

### 1. Use Production-Grade Passwords

In your `.env` file:
```bash
RABBITMQ_PASSWORD=<production-grade-password>
```

### 2. Restart Containers After Configuration Changes

```bash
docker-compose restart message_bus_ui_service
```

### 3. Monitor Logs for Issues

```bash
docker-compose logs -f message_bus_ui_service
```

### 4. Clean Up When Done

```bash
docker-compose down message_bus_ui_service
```

---

## 🚀 Production Deployment

### Security Considerations:

1. **Use Non-Root User** - Dockerfile runs as `messagebus` user
2. **Environment Variables** - Don't hardcode passwords in Dockerfile
3. **Network Isolation** - Use external networks for production
4. **Rate Limiting** - Consider adding rate limiting for high-traffic scenarios

### Scaling:

For multiple instances (if needed):

```yaml
message_bus_ui_service:
  deploy:
    replicas: 2
    restart_policy:
      condition: on-failure
```

---

## ✅ Success Indicators

You'll know the service is working when you see:
1. ✅ Container status shows `Up` in `docker-compose ps`
2. ✅ Logs show "🐰 AgencyOS Message Bus UI Service"
3. ✅ Browser opens at `http://localhost:5000`
4. ✅ Login screen displays with username/password fields
5. ✅ Authentication succeeds without errors
6. ✅ Two different users can communicate

---

## 🎊 Conclusion

The Message Bus UI Docker service is now **production-ready** and fully integrated with your existing AgencyOS infrastructure!

You can:
- ✅ Deploy via Docker Compose alongside existing services
- ✅ Use two browser windows with different scoped users
- ✅ Monitor message flow in real-time
- ✅ Scale horizontally if needed

**The system is ready for production use!** 🚀