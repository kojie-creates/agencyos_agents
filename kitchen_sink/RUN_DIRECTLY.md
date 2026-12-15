# RUNNING SERVICES DIRECTLY (WITHOUT DOCKER)

Since Docker builds are timing out, here's how to run the services directly using your existing local Python environment.

## Option 1: Run Compliance Engine Directly

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents

# Ensure virtual environment is active
. .agencyos_virtenv/Scripts/Activate.ps1

# Verify dependencies are installed
pip list | grep -E "(pika|supabase)"

# Run compliance engine directly
python main.py
```

## Option 2: Run Validation Service Directly

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents

# Ensure virtual environment is active
. .agencyos_virtenv/Scripts/Activate.ps1

# Run validation service directly
python validation.py
```

## Option 3: Start RabbitMQ and Supabase in Background

For testing with real services:

```bash
# Start RabbitMQ container (if available)
docker run -d --name bunny_rabbit \
  -p 5672:5672 -p 15672:15672 \
  -e RABBITMQ_DEFAULT_USER=isig_admin \
  -e RABBITMQ_DEFAULT_PASS=a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f \
  rabbitmq:3-management

# Wait for RabbitMQ to initialize (60 seconds)
sleep 60

# Start Supabase database container
docker run -d --name agencyos_agents_supabase \
  -e POSTGRES_DB=Orin \
  -e POSTGRES_USER=isig_admin \
  -e POSTGRES_PASSWORD=LovingParent2026! \
  postgres:14-alpine

# Now run your service directly as shown above
```

## Environment Variables Setup

Create or update .env file with correct values:

```bash
RABBITMQ_HOST=192.168.68.106
RABBITMQ_PORT=5672
RABBITMQ_USER=isig_admin
RABBITMQ_PASSWORD=a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f
RABBITMQ_VHOST=ISIG_AgentGateway_v4

SUPABASE_URL=https://upqbjkgdiohyfoqzamkh.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<your_key>
```

## Quick Test

After starting services, test the connection:

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents
. .agencyos_virtenv/Scripts/Activate.ps1

python -c "from src.core.db_gateway import SupabaseDatabaseGateway; gw = SupabaseDatabaseGateway(); print(f'Connected to {gw.url}')"
```

---

This approach avoids Docker build delays while still using your fixed code with all dependencies installed.
