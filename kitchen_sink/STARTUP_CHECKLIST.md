# AgencyOS - Docker Startup Checklist

## ✅ Prerequisites Verified

- [x] Python 3.11+ installed
- [x] All dependencies installed (`pip install -r requirements.txt`)
- [x] RabbitMQ server running on byteslayer machine (192.168.68.106:5672)
- [x] Supabase PostgreSQL configured and accessible
- [x] Environment variables properly set in `.env`

## 📋 Docker Startup Commands

### Option 1: Start with RabbitMQ on Byteslayer Machine (Recommended)

```bash
docker-compose -f docker-compose.yml --profile byteslayer up -d
```

This will:

1. Start RabbitMQ on byteslayer machine (192.168.68.106)
2. Wait for Supabase PostgreSQL to be ready
3. Initialize governance_rules and rule_violations tables
4. Start the Compliance Engine orchestrator

### Option 2: Standalone Test (RabbitMQ on byteslayer, Supabase via network)

```bash
# Ensure RabbitMQ credentials in .env match byteslayer server
docker-compose -f docker-compose.yml --profile bitslayer up -d
```

## 🔧 Environment Configuration (`.env`)

Current configuration:

- **RabbitMQ Host:** `192.168.68.106` (byteslayer machine)
- **RabbitMQ User:** `Qwen ByteSlayer`
- **RabbitMQ Password:** `same-same`
- **RabbitMQ VHost:** `ISIG_AgentGateway_v4`
- **Supabase URL:** `https://upqbjkgdiohyfoqzamkh.supabase.co`
- **Supabase Service Role Key:** (configured)

## 🚀 Quick Start

```bash
# Step 1: Build and start all services
docker-compose -f docker-compose.yml --profile byteslayer build
docker-compose -f docker-compose.yml --profile byteslayer up -d

# Step 2: Check service status
docker-compose -f docker-compose.yml --profile byteslayer ps

# Step 3: View logs (tail)
docker-compose -f docker-compose.yml --profile byteslayer logs -f

# Step 4: Access RabbitMQ Management UI
# Open browser: http://localhost:15672/
# Login: Qwen ByteSlayer / same-same
```

## 📊 Health Checks

After startup, verify services are running:

```bash
# Check RabbitMQ status (in Docker)
docker-compose -f docker-compose.yml --profile byteslayer logs rabbitmq | grep "RabbitMQ"

# Check Supabase connection
python connectivity_test.py

# View main orchestrator logs
docker-compose -f docker-compose.yml --profile byteslayer logs compliance_engine
```

## 🔍 Troubleshooting

### RabbitMQ Connection Errors

- Ensure byteslayer machine is accessible from your network
- Check firewall rules for port 5672
- Verify credentials match between `.env` and Docker

### Supabase Table Creation Errors

- Tables are created automatically on first access
- Run `python create_tables.py` to manually initialize tables

### Service Discovery Issues

- RabbitMQ inside Docker will use hostname: `rabbitmq`
- External services connect to: `192.168.68.106`

## 📝 Notes

- The Compliance Engine follows ADR-002 (Agent Runner) and ADR-009 (StateService RPC Contract)
- All services are orchestrated by the ServiceOrchestrator in `main.py`
- The system uses Supabase for persistent state storage
- RabbitMQ handles asynchronous message processing

## 🎯 Success Indicators

Expected startup log messages:

```
[OK] Supabase Status: CONNECTED
[OK] RabbitMQ Status: CONNECTED
[OK] governance_rules table initialized
[OK] rule_violations table initialized
[ORCHESTRATOR] Starting Runner Service
```

If all indicators are green, the system is ready to process compliance messages!
