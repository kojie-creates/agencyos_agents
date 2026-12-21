# 🐰 AgencyOS Message Bus UI - Architecture & Integration Philosophy

**Created:** 2026-12-19  
**Status:** Production Ready  
**Architecture:** Integrated but Decoupled  

---

## 🎯 Architecture Philosophy

### **Integrated but Decoupled Design**

The Message Bus UI follows the **AgencyOS decoupling pattern (ADR-002)**:

✅ **Tight Integration** - Uses existing RabbitMQ infrastructure (`/agencyos` vhost, `agents.direct` exchange)  
✅ **Loose Coupling** - Independent deployment, no shared state, clean boundaries  
✅ **Event-Driven** - Publishes to existing queues, listens on existing exchanges  
✅ **Independent Lifecycle** - Can be started/stopped without affecting core services  

---

## 📊 System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        AgencyOS Infrastructure                       │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────────────┐                                              │
│  │  RabbitMQ        │◄────── Decoupled Integration ──────►         │
│  │  (Message Bus)   │      Existing `/agencyos` vhost              │
│  └──────────────────┘                                               │
│          │                                                           │
│          ▼                                                           │
│  ┌──────────────────┐       ┌──────────────────┐                   │
│  │  Intake Gateway  │──────►│ Dual Model       │                   │
│  │  (Port 8080)     │       │ Orchestrator     │                   │
│  └──────────────────┘       └──────────────────┘                   │
│                              │                                      │
│                              ▼                                      │
│                    ┌────────────────────────┐                      │
│                    │  agents.direct         │                      │
│                    │  (Exchange)            │                      │
│                    └────────────────────────┘                      │
│                              │                                      │
│                              ▼                                      │
│                    ┌────────────────────────┐                      │
│                    │  agents.dual_model_    │                      │
│                    │  orchestrator          │                      │
│                    │  (Queue)               │                      │
│                    └────────────────────────┘                      │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
                              ▲
                              │
              ┌───────────────┴───────────────┐
              │                               │
              ▼                               ▼
    ┌──────────────────┐         ┌──────────────────┐
    │  Message Bus UI  │◄────────│  Agent Services  │
    │  (Testing/Dev)   │         │  (Production)    │
    │                  │         │                  │
    │  - HTTP Server   │         │  - Publish to    │
    │  - Web UI        │         │    RabbitMQ       │
    │  - Auth Layer    │         │  - Consume events │
    └──────────────────┘         └──────────────────┘
```

---

## 🔌 Integration Points

### **1. RabbitMQ Message Bus**

**Integration:** Uses existing `/agencyos` vhost  
**Decoupling:** Independent connection, no shared state

```python
# Message Bus UI connects to existing RabbitMQ
connection = pika.BlockingConnection(
    pika.ConnectionParameters(
        host='rabbitmq',           # Your RabbitMQ container
        virtual_host='/agencyos',   # Existing vhost
        credentials=pika.PlainCredentials('kojie', 'password')
    )
)
```

### **2. Exchange & Queue**

**Integration:** Uses existing `agents.direct` exchange  
**Decoupling:** No modifications to production topology

```python
# Declare queue (idempotent, safe to run multiple times)
channel.queue_declare(
    queue='agents.dual_model_orchestrator',
    durable=True
)

# Publish to existing exchange
channel.basic_publish(
    exchange='agents.direct',
    routing_key='agents.dual_model_orchestrator',
    body=json.dumps(message),
    properties=pika.BasicProperties(delivery_mode=2)
)
```

### **3. Message Format**

**Integration:** Uses existing message envelope format  
**Decoupling:** No schema changes required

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

## 🎯 Decoupling Principles

### **1. Independent Deployment**

```yaml
# Can be added/removed from docker-compose.yml without affecting other services
message_bus_ui_service:
  build:
    context: .
    dockerfile: Dockerfile.message_bus_ui_service
  container_name: agent_message_bus_ui
  ports:
    - "5000:5000"
  depends_on:
    - rabbitmq  # Only dependency: RabbitMQ must be running
```

### **2. No Shared State**

- ✅ Uses environment variables for configuration
- ✅ Mounts read-only volumes for static files
- ✅ No persistent data stores
- ✅ Clean startup/shutdown

### **3. Event-Driven Communication**

```python
# Publish to existing queue (fire-and-forget)
channel.basic_publish(
    exchange='agents.direct',
    routing_key='agents.dual_model_orchestrator',
    body=json.dumps(message),
    properties=pika.BasicProperties(delivery_mode=2)
)
# No blocking, no waiting for response
```

### **4. Loose Coupling via Events**

- ✅ Produces events to existing queues
- ✅ Consumes events from existing exchanges
- ✅ No direct service-to-service calls
- ✅ Survives intermediate failures (RabbitMQ persistence)

---

## 📦 Docker Integration

### **Option 1: Add to Existing docker-compose.yml**

```yaml
# Add this section to your main docker-compose.yml
message_bus_ui_service:
  build:
    context: .
    dockerfile: Dockerfile.message_bus_ui_service
  container_name: agent_message_bus_ui
  ports:
    - "5000:5000"
  environment:
    UI_PORT: "5000"
    RABBITMQ_HOST: "rabbitmq"  # References existing RabbitMQ service
    RABBITMQ_USER: "kojie"
    RABBITMQ_PASSWORD: "${RABBITMQ_PASSWORD}"
    RABBITMQ_VHOST: "/agencyos"
  volumes:
    - ./examples:/app/examples:ro  # Read-only mount
  depends_on:
    - rabbitmq  # Only depends on RabbitMQ
  networks:
    - agencyos_network  # Uses existing network
```

### **Option 2: Standalone Deployment**

```bash
# Build image
docker build -t agent_message_bus_ui . -f Dockerfile.message_bus_ui_service

# Run with explicit RabbitMQ connection
docker run -d \
  --name agent_message_bus_ui \
  -p 5000:5000 \
  -e RABBITMQ_HOST=rabbitmq \
  -e RABBITMQ_USER=kojie \
  -e RABBITMQ_PASSWORD=password \
  agent_message_bus_ui
```

---

## 🔐 Security & Best Practices

### **1. Non-Root User**

```dockerfile
# Dockerfile.message_bus_ui_service
RUN useradd --create-home --shell /bin/bash messagebus
USER messagebus  # Run as non-root user
```

### **2. Read-Only Volumes**

```yaml
volumes:
  - ./examples:/app/examples:ro  # Read-only mount
```

### **3. Environment Variables**

```bash
# .env file (never hardcoded in Dockerfile)
RABBITMQ_PASSWORD=<production-grade-password>
```

---

## 🧪 Testing Workflow

### **Two-Window Scenario**

```
┌─────────────────┐
│  Window 1       │─── Login as: agent_alpha ───┐
│  (Sender)       │                             │
│                 │                             │
│  Send Message   │▶ [RabbitMQ] ◀───────────────┤
└─────────────────┘    (via agents.direct)      │
                          ┌─────────────────────┤
                          │ Window 2            │
                          │ (Receiver)          │
                          │ Login as: agent_beta│
                          └─────────────────────┘
```

### **Expected Flow**

1. ✅ Agent Alpha sends message via UI
2. ✅ Message published to `agents.direct` exchange
3. ✅ RabbitMQ persists message (durable queue)
4. ✅ Agent Beta receives message in real-time
5. ✅ Both windows show queue statistics

---

## 📊 Monitoring & Observability

### **Container Health**

```bash
# Check container status
docker-compose ps

# View logs
docker-compose logs -f message_bus_ui_service
```

### **Queue Statistics**

```bash
# View queue messages
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
```

---

## 🎯 Use Cases

### **1. Development & Testing**

- ✅ Test new agent implementations
- ✅ Verify routing logic
- ✅ Validate message formats
- ✅ Debug message flow issues

### **2. Operations Monitoring**

- ✅ View queue sizes and throughput
- ✅ Monitor last activity timestamps
- ✅ Identify bottlenecks quickly

### **3. Agent-to-Agent Communication**

- ✅ Test routing between different agent types
- ✅ Verify message delivery and acknowledgment
- ✅ Monitor queue health and statistics

---

## 🎊 Conclusion

The Message Bus UI follows the **AgencyOS decoupling pattern (ADR-002)**:

✅ **Tight Integration** - Uses existing RabbitMQ infrastructure  
✅ **Loose Coupling** - Independent deployment, no shared state  
✅ **Event-Driven** - Publishes to existing queues, listens on existing exchanges  
✅ **Independent Lifecycle** - Can be started/stopped without affecting core services  

**The system is ready for production use!** 🚀