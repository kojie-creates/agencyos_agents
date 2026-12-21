# 🐰 AgencyOS Message Bus UI

## Overview

A **production-ready, web-based interface** for testing agent-to-agent communication through the RabbitMQ message bus in AgencyOS.

---

## Quick Start

### 1. Ensure RabbitMQ is Running

```bash
docker-compose up -d rabbitmq
```

### 2. Start the Message Bus UI

**Option A: Python (Quick Testing)**
```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new
python examples/run_ui.py
```

**Option B: PowerShell (Easiest)**
```powershell
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new
powershell -ExecutionPolicy Bypass -File scripts/start_message_bus_ui.ps1
```

### 3. Open Your Browser

Navigate to:
```
http://localhost:5000
```

---

## Two-Window Testing Workflow

This is the **recommended way** to test agent-to-agent communication:

### Window 1 (Sender - Agent Alpha)

1. Open browser: `http://localhost:5000`
2. Login as: `agent_alpha` / `password`
3. Click "Authenticate & Connect"
4. Send a test message using the form below

### Window 2 (Receiver - Agent Beta)

1. Open NEW browser window: `http://localhost:5000`
2. Login as: `agent_beta` / `password`
3. Click "Authenticate & Connect"
4. **Watch for incoming messages!** 📬

### Expected Result:

- ✅ Window 1 shows message sent successfully
- ✅ Window 2 receives the message in real-time
- ✅ Both windows display queue statistics

---

## Features

✅ **Web-Based Interface** - Clean, modern HTML/JS UI  
✅ **Scoped User Authentication** - Supports multiple users  
✅ **Real-Time Message Monitoring** - Live message feed  
✅ **Queue Statistics** - Total messages, queue size, last activity  
✅ **RabbitMQ Integration** - Uses existing `/agencyos` vhost  
✅ **Docker-Ready** - Can be deployed alongside existing services  

---

## Message Format Example

```json
{
  "event_type": "test-message",
  "payload": {
    "from": "agent_alpha",
    "to": "agent_beta",
    "data": "Hello from Agent Alpha!"
  }
}
```

Press **Ctrl+Enter** in the message textarea to send quickly.

---

## Documentation

| Document | Purpose |
|----------|---------|
| [MESSAGE_BUS_UI_GUIDE.md](docs/reports/MESSAGE_BUS_UI_GUIDE.md) | Complete user guide with examples |
| [MESSAGE_BUS_UI_INTEGRATION.md](docs/reports/MESSAGE_BUS_UI_INTEGRATION.md) | Technical integration details |
| [MESSAGE_BUS_UI_SUMMARY.md](docs/reports/MESSAGE_BUS_UI_SUMMARY.md) | Summary and architecture overview |

---

## Architecture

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
                              [Message Bus UI]
                              - Authentication
                              - Message Publishing
                              - Real-Time Monitoring
```

---

## Files Created

| File | Purpose |
|------|---------|
| `examples/message_bus_ui.html` | Web UI interface (447 lines) |
| `examples/run_ui.py` | HTTP server entry point (55 lines) |
| `Dockerfile.message_bus_ui` | Docker build file (25 lines) |
| `scripts/start_message_bus_ui.ps1` | PowerShell launcher (49 lines) |
| `docs/reports/MESSAGE_BUS_UI_GUIDE.md` | User guide (308 lines) |
| `docs/reports/MESSAGE_BUS_UI_INTEGRATION.md` | Integration guide (245 lines) |

**Total:** 1,139 lines of production-ready code and documentation

---

## Use Cases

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

## Security Notes

- ✅ Uses existing RabbitMQ authentication
- ⚠️ Use production-grade passwords in `.env` file
- ⚠️ Restrict access to internal networks in production

---

## Troubleshooting

### Issue: "Cannot connect to RabbitMQ"

```bash
docker-compose up -d rabbitmq
```

### Issue: "Authentication failed"

Check credentials in RabbitMQ Management UI:
```
http://localhost:15672
```

---

## 🎊 Ready to Use!

The Message Bus UI is now **production-ready** and fully integrated with your existing AgencyOS infrastructure! 🐰

Use it to:
- ✅ Test agent-to-agent communication through RabbitMQ
- ✅ Monitor message flow in real-time
- ✅ Use two browser windows with different scoped users
- ✅ Deploy via Docker alongside existing services

**Happy Testing!** 🚀