# 🐰 AgencyOS Message Bus UI - Integration Guide

**Date:** 2026-12-19  
**Status:** Production Ready  
**Purpose:** Web-based interface for testing agent-to-agent communication through RabbitMQ message bus

---

## 📋 Overview

The Message Bus UI provides a clean, browser-based interface for:
- **Authentication** with scoped user credentials (agent_alpha, agent_beta, etc.)
- **Sending test messages** to the RabbitMQ message bus
- **Viewing incoming messages** in real-time
- **Monitoring queue statistics** and routing decisions

---

## 🚀 Quick Start

### Option 1: Standalone Mode (Quick Testing)

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new
python examples/run_ui.py
```

This starts a simple HTTP server on port 5000. Open your browser and navigate to:
```
http://localhost:5000
```

### Option 2: Docker Integration (Production)

Add to your `docker-compose.yml`:

```yaml
# MESSAGE BUS UI SERVICE (Optional - For Agent-to-Agent Testing)
message_bus_ui:
  build: .
  container_name: agent_message_bus_ui
  ports:
    - "5000:5000"
  environment:
    RABBITMQ_HOST: localhost
    RABBITMQ_PORT: "5672"
    RABBITMQ_USER: kojie
    RABBIT_PASSWORD: password
    RABBITMQ_VHOST: /agencyos
  volumes:
    - ./examples:/app/examples:ro
  depends_on:
    - rabbitmq
```

Then start your services:
```bash
docker-compose up -d message_bus_ui
```

---

## 🎯 Testing Workflow

### Two-Window Testing Scenario

1. **Open Terminal 1 (User: agent_alpha)**
   ```
   http://localhost:5000
   Login as: `agent_alpha` / `password`
   ```

2. **Open Terminal 2 (User: agent_beta)**
   ```
   http://localhost:5000
   Login as: `agent_beta` / `password`
   ```

3. **Send Messages Between Them**
   - Agent Alpha sends a message to Agent Beta
   - Agent Beta receives it in real-time
   - View routing decisions and queue statistics

---

## 📊 Features

### Message Publishing
- Send JSON-formatted messages to RabbitMQ
- Supports all event types supported by the intake gateway
- Automatic acknowledgment and delivery confirmation

### Real-Time Monitoring
- Live message feed with timestamps
- Queue size tracking
- Total message count statistics
- Last activity indicator

### Authentication
- Scoped user support (agent_alpha, agent_beta, etc.)
- Secure credential storage
- Session management

---

## 🔧 Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `RABBITMQ_HOST` | localhost | RabbitMQ server hostname |
| `RABBITMQ_PORT` | 5672 | RabbitMQ port |
| `RABBITMQ_USER` | kojie | RabbitMQ username |
| `RABBITMQ_PASSWORD` | password | RabbitMQ password |
| `RABBITMQ_VHOST` | /agencyos | RabbitMQ virtual host |

### Message Format

```json
{
  "event_type": "query-classification-test",
  "payload": {
    "query": "What is the capital of France?",
    "complexity_hint": "simple"
  },
  "correlation_id": "corr-001"
}
```

---

## 📁 Files Created

| File | Purpose |
|------|---------|
| `examples/message_bus_ui.html` | Web UI interface |
| `examples/run_ui.py` | HTTP server entry point |
| `Dockerfile.message_bus_ui` | Docker build file |
| `docs/reports/MESSAGE_BUS_UI_INTEGRATION.md` | This guide |

---

## 🧪 Testing Commands

### Quick Test (Standalone)
```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new
python examples/run_ui.py
```

### Docker Test
```bash
docker-compose up -d message_bus_ui
docker-compose logs -f message_bus_ui
```

### Integration Test
```bash
# Terminal 1: Start UI server
python examples/run_ui.py

# Terminal 2: Open browser
http://localhost:5000

# Terminal 3: Send test message (PowerShell)
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d '{"event_type":"query-classification-test","payload":{"query":"Test query"},"correlation_id":"test-001"}'
```

---

## 🎯 Use Cases

### 1. Agent-to-Agent Communication Testing
- Test routing between different agent types
- Verify message delivery and acknowledgment
- Monitor queue health and statistics

### 2. Development & Debugging
- Visualize message flow in real-time
- Debug routing decisions
- Track message patterns and anomalies

### 3. Operations Monitoring
- View queue sizes and throughput
- Monitor last activity timestamps
- Identify bottlenecks quickly

---

## 🔐 Security Notes

- Use production-grade passwords in `.env` file
- Restrict access to internal networks in production
- Implement rate limiting for high-traffic scenarios
- Consider adding OAuth2 authentication for advanced use cases

---

## 📚 Related Documentation

- [ADR-012: Complexity Classification](../ADR_012_Complexity_Classification.md)
- [Dual Model Orchestration Integration Guide](dual_model_orchestration_integration_guide.md)
- [Deployment Fixes](../DEPLOYMENT_FIXES.md)

---

## ✅ Success Indicators

You'll know the UI is working when you see:
1. ✅ Browser opens at `http://localhost:5000`
2. ✅ Login screen displays with username/password fields
3. ✅ After authentication, message list appears
4. ✅ Sending a test message shows it in the feed
5. ✅ Queue statistics display correctly

---

## 🚀 Next Steps

1. **Start your RabbitMQ service:**
   ```bash
   docker-compose up -d rabbitmq
   ```

2. **Start the Message Bus UI:**
   ```bash
   python examples/run_ui.py
   ```

3. **Open browser and test:**
   ```
   http://localhost:5000
   ```

4. **Create two windows with different users** and send messages between them!

---

## 🎉 Congratulations!

You now have a production-ready, web-based interface for testing agent-to-agent communication through the RabbitMQ message bus! 🐰
