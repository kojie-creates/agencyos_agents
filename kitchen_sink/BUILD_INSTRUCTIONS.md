# BUILD INSTRUCTIONS FOR AGENCYOS COMPLIANCE SERVICES

## Issue: Docker Build Timing Out

The pip install step is taking longer than expected. Try these alternatives:

### Option 1: Use Pre-installed Dependencies (Fastest)

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents

# Create a virtual environment and install dependencies directly
python -m venv venv
source venv/bin/activate  # On Windows: .venv\Scripts\Activate.ps1

pip install -r requirements.txt

# Then run your service directly without Docker
python main.py
```

### Option 2: Minimize Docker Image (Faster Build)

Create a new minimized Dockerfile:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Copy and install dependencies first (caching layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only necessary code
COPY src/ ./src/
COPY main.py .
COPY validation.py .
COPY docker-entrypoint.sh .  # Use bash instead of powershell for testing

RUN chmod +x docker-entrypoint.sh

CMD ["bash", "./docker-entrypoint.sh"]
```

### Option 3: Use Local Development Mode (No Docker)

For immediate development and testing without Docker:

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents

# Ensure virtual environment is active
source .agencyos_virtenv/Scripts/Activate.ps1

# Configure environment
cp .env.example .env  # if it exists, or edit existing .env

# Run compliance engine directly
python src/main.py

# Or run validation service directly
python validation.py
```

---

## Environment Configuration (.env file)

Required variables for production deployment:

```bash
RABBITMQ_HOST=192.168.68.106
RABBITMQ_PORT=5672
RABBITMQ_USER=isig_admin
RABBITMQ_PASSWORD=a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f
RABBITMQ_VHOST=ISIG_AgentGateway_v4

SUPABASE_URL=https://upqbjkgdiohyfoqzamkh.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<your_service_role_key>

POSTGRES_HOST=supabase
POSTGRES_DB=Orin
POSTGRES_USER=isig_admin
POSTGRES_PASSWORD=LovingParent2026!
```

---

## Quick Verification After Startup

```bash
# Check if service is running
python -c "import sys; print(sys.version)"

# Test database connection
python -c "from src.core.db_gateway import SupabaseDatabaseGateway; gw = SupabaseDatabaseGateway(); print(f'DB URL: {gw.url}')"

# Test RabbitMQ connection
python -c "import pika, os; conn=pika.BlockingConnection(pika.ConnectionParameters(host='192.168.68.106', credentials=pika.PlainCredentials('isig_admin', 'a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f'))); ch=conn.channel(); ch.queue_declare(queue='compliance_events', durable=True); print('RabbitMQ connected'); conn.close()"
```

---

## Docker Build Optimization Tips

If you must use Docker and builds are slow:

1. **Use multi-stage builds** - Already in current Dockerfile
2. **Pin dependency versions** - requirements.txt has version pins
3. **Use --progress=plain** - Better output visibility
4. **Clear pip cache before build** - Speeds up pip install

Example optimized command:

```bash
docker-compose build --pull --no-cache --parallel compliance_engine compliance_validation rabbitmq supabase
```

---

Generated: 2026-12-04T04:20:00Z
