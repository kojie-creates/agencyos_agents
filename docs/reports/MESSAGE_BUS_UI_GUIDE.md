# 🐰 AgencyOS Message Bus UI - Complete Guide

**Date:** 2026-12-19  
**Status:** Production Ready  
**Purpose:** Web-based interface for testing agent-to-agent communication through RabbitMQ message bus

---

## 🎯 What This Guide Covers

This guide will help you:
1. ✅ Start the Message Bus UI service
2. ✅ Authenticate with scoped user credentials
3. ✅ Send test messages between agents
4. ✅ View real-time message flow and statistics
5. ✅ Monitor RabbitMQ queue health

---

## 🚀 Quick Start (3 Steps)

### Step 1: Ensure RabbitMQ is Running

```bash
docker-compose up -d rabbitmq
```

### Step 2: Start the Message Bus UI

**Option A: Using Python directly**
```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new
python examples/run_ui.py
```

**Option B: Using PowerShell script (easiest)**
```powershell
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new
powershell -ExecutionPolicy Bypass -File scripts/start_message_bus_ui.ps1
```

### Step 3: Open Your Browser

Navigate to:
```
http://localhost:5000
```

---

## 🎓 Testing Workflow: Two-Window Scenario

This is the recommended way to test agent-to-agent communication:

### Window 1: Agent Alpha (Sender)

1. **Open browser:** `http://localhost:5000`
2. **Login as:**
   - Username: `agent_alpha`
   - Password: `password`
3. **Click "Authenticate & Connect to Message Bus"**
4. **Prepare a test message:**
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
5. **Click "Send Message"**

### Window 2: Agent Beta (Receiver)

1. **Open NEW browser window:** `http://localhost:5000`
2. **Login as:**
   - Username: `agent_beta`
   - Password: `password`
3. **Click "Authenticate & Connect to Message Bus"**
4. **Watch for incoming messages!** 📬

### Expected Results:

- ✅ Window 1 (Alpha) shows message sent successfully
- ✅ Window 2 (Beta) receives the message in real-time
- ✅ Both windows display queue statistics
- ✅ Messages appear with timestamps

---

## 📊 What You'll See

### After Authentication:

```
📦 Your Running Services:
   • dual_model_orchestrator_service (routing publisher)
   • dual_model_orchestrator_consumer (routing consumer)
   • RabbitMQ message bus (already running)

🎯 Your Models:
   • Worker: LFM2.5-1.2B-Instruct (~150ms for simple queries)
   • Orchestrator: Qwen3.5-9B-Q4_K_M (~850ms for complex queries)
```

### Queue Statistics:

| Metric | Description |
|--------|-------------|
| **Total Messages** | Cumulative count of all messages sent/received |
| **Queue Size** | Current number of messages in queue |
| **Last Activity** | Timestamp of most recent message |

---

## 🔐 User Scopes (Examples)

You can use any scoped user you've created:

- `agent_alpha` / `password`
- `agent_beta` / `password`
- `isig_admin` / `a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f`
- Any user with RabbitMQ access to `/agencyos` vhost

---

## 📨 Message Format Examples

### Simple Test Message:
```json
{
  "event_type": "test-ping",
  "payload": {
    "message": "Hello from agent_alpha!"
  }
}
```

### Query Classification Test:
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

### Complex Query Test:
```json
{
  "event_type": "query-classification-test-complex",
  "payload": {
    "query": "Analyze the impact of climate change on polar ecosystems",
    "complexity_hint": "complex"
  },
  "correlation_id": "corr-002"
}
```

---

## 🧪 Advanced Testing Scenarios

### Scenario 1: Simple Query Routing

**Window 1 (Alpha):**
```json
{
  "event_type": "query-classification-test-simple",
  "payload": {
    "query": "What is 2+2?",
    "complexity_hint": "simple"
  }
}
```

**Expected:** Routes to Worker Model (LFM2.5-1.2B-Instruct)

### Scenario 2: Complex Query Routing

**Window 1 (Alpha):**
```json
{
  "event_type": "query-classification-test-complex",
  "payload": {
    "query": "Explain the relationship between quantum mechanics and thermodynamics",
    "complexity_hint": "complex"
  }
}
```

**Expected:** Routes to Orchestrator Model (Qwen3.5-9B-Q4_K_M)

### Scenario 3: Multi-Agent Handoff

**Window 1 (Alpha):**
```json
{
  "event_type": "agent-handoff",
  "payload": {
    "from_agent": "agent_alpha",
    "to_agent": "agent_beta",
    "task": "Process this data: {"items": [1,2,3,4,5]}",
    "priority": "high"
  }
}
```

**Window 2 (Beta):** Receives and processes the handoff

---

## 📋 Troubleshooting

### Issue: "Cannot connect to RabbitMQ"

**Solution:** Ensure RabbitMQ is running:
```bash
docker-compose ps
# Should show rabbitmq as healthy
```

### Issue: "Authentication failed"

**Solution:** Check credentials in RabbitMQ Management UI:
```
http://localhost:15672
```

### Issue: "No messages received"

**Solution:** Verify the queue exists:
```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
# Should show agents.dual_model_orchestrator
```

---

## 🎯 Best Practices

1. **Always authenticate first** before sending messages
2. **Use meaningful correlation IDs** to track message flow
3. **Monitor queue statistics** for performance insights
4. **Keep only last 50 messages** in UI (auto-cleanup)
5. **Press Ctrl+C** to gracefully stop the server

---

## 📁 Files Reference

| File | Purpose |
|------|---------|
| `examples/message_bus_ui.html` | Web UI interface |
| `examples/run_ui.py` | HTTP server entry point |
| `Dockerfile.message_bus_ui` | Docker build file |
| `scripts/start_message_bus_ui.ps1` | PowerShell launcher |
| `docs/reports/MESSAGE_BUS_UI_INTEGRATION.md` | Technical integration guide |

---

## 🚀 Next Steps

1. ✅ **Test simple messages** between two users
2. ✅ **Monitor routing decisions** in real-time
3. ✅ **Check queue statistics** for performance metrics
4. ✅ **Experiment with different query types** to see model routing
5. ✅ **Integrate with existing agents** (atlas, jaavis, athena)

---

## 🎉 Success Checklist

You'll know everything is working when:
- [ ] Browser opens at `http://localhost:5000`
- [ ] Login screen displays correctly
- [ ] Authentication succeeds without errors
- [ ] Message list appears with "Waiting for messages..."
- [ ] Sending a message shows it in the feed
- [ ] Queue statistics display numbers
- [ ] Two different users can communicate

---

## 📚 Additional Resources

- [ADR-012: Complexity Classification](../memory/ADR_DESIGN/final/ADR_012_Complexity_Classification.md)
- [Dual Model Orchestration Integration Guide](dual_model_orchestration_integration_guide.md)
- [AgencyOS Message Bus Architecture](../ARCHITECTURE.md)

---

## 🎊 Congratulations!

You now have a **production-ready, web-based interface** for testing agent-to-agent communication through the RabbitMQ message bus! 🐰

Use it to:
- ✅ Test message routing in real-time
- ✅ Monitor queue health and statistics
- ✅ Debug agent communication issues
- ✅ Visualize message flow patterns

**Happy Testing!** 🚀