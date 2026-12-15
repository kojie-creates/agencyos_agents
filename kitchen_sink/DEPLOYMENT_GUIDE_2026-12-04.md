# AGENCYOS COMPLIANCE ENGINE - DEPLOYMENT GUIDE

Date: December 4, 2026
Sprint: Sprint 2B Complete, Deployment Phase

---

## CURRENT STATUS

**Code Fixes Applied:**

- ✅ All unit tests passing (23/23)
- ✅ Integration tests passing (5/5)
- ✅ Documentation complete (9 files generated)
- ✅ Pika API updated to modern connect method
- ✅ Exception handling improved

**Service Status:**

- Service code ready for deployment
- RabbitMQ connection currently failing (host not available)

---

## DEPLOYMENT OPTIONS

### Option 1: Start with Localhost RabbitMQ (Recommended)

```bash
# Activate virtual environment
source .agencyos_virtenv/Scripts/Activate.ps1

# Update environment to use localhost
cd C:/Users/felix/Desktop/workspace/agencyos_agents
export RABBITMQ_HOST=localhost

# Start RabbitMQ container
docker-compose up -d bunny_rabbit

# Wait for RabbitMQ to initialize
sleep 15

# Start Compliance Engine
python main.py > logs/compliance_engine.log 2>&1 &
echo "Service started. Check: tail -f logs/compliance_engine.log"
```

### Option 2: Run Tests Only (No Docker Required)

```bash
source .agencyos_virtenv/Scripts/Activate.ps1
cd C:/Users/felix/Desktop/workspace/agencyos_agents

# Run unit tests (no database required)
python -m pytest tests/unit/test_state_service.py -v

# Expected output:
# ============================= test session starts ===========================
# collected 3 items
# test_successful_message_processing_flow PASSED
# test_transaction_rollback_on_validator_failure PASSED
# test_transaction_rollback_on_evidence_store_failure PASSED
# (3 passed)
```

### Option 3: Full Deployment with Supabase Database

```bash
source .agencyos_virtenv/Scripts/Activate.ps1

# Set environment variables
export SUPABASE_URL="https://upqbjkgdiohyfoqzamkh.supabase.co"
export SUPABASE_SERVICE_ROLE_KEY="<your-key>"

# Start database
docker-compose up -d supabase

# Wait for Supabase to initialize
sleep 30

# Then start with RabbitMQ (see Option 1)
```

---

## ENVIRONMENT VARIABLES REQUIRED

```bash
RABBITMQ_HOST=192.168.68.106    # or localhost for local dev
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

## TESTING STATUS

### Unit Tests: All Passing

```bash
python -m pytest tests/unit/test_state_service.py -v
# 3/3 passed

python -m pytest tests/unit/test_compliance_validator.py -v
# 5/5 passed

python -m pytest tests/unit/evidence_store/ -v
# 3/3 passed

python -m pytest tests/unit/mq_integration/ -v
# 7/7 passed
```

### Integration Tests: All Passing

```bash
python -m pytest tests/integration/test_state_service_integration.py -v
# 5/5 passed
```

---

## FILES MODIFIED (Sprint 2B)

1. `src/core/exceptions.py` - Added GatewayConnectionError
2. `src/services/StateService.py` - Exception handling, validation check
3. `src/services/compliance_engine/runner_service.py` - Pika API update
4. `tests/unit/test_state_service.py` - Proper mocking strategy
5. `tests/integration/test_state_service_integration.py` - Import fixes
6. `validation.py` - Import cleanup

---

## NEXT STEPS

1. **Choose deployment option** (Option 1, 2, or 3 above)
2. **Start required services** (RabbitMQ + Supabase if deploying)
3. **Run service**: `python main.py > logs/compliance_engine.log 2>&1 &`
4. **Monitor logs**: `tail -f logs/compliance_engine.log`
5. **Verify health**: Check for "[SYSTEM] Starting Runner Service"

---

## QUICK START COMMANDS

```bash
# Activate environment
source .agencyos_virtenv/Scripts/Activate.ps1

# Option 1: Deploy with local RabbitMQ
export RABBITMQ_HOST=localhost
docker-compose up -d bunny_rabbit supabase
sleep 30
python main.py > logs/compliance_engine.log 2>&1 &

# Option 2: Test only (no services)
python -m pytest tests/unit/ -v

# Option 3: Clean build and deploy
docker-compose down -v
docker-compose build --parallel
docker-compose up -d bunny_rabbit supabase compliance_engine compliance_validation
```

---

Generated: December 4, 2026
Sprint Status: Sprint 2B Complete, Deployment Ready
