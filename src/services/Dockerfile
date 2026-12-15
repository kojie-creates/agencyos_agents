# ============================================================================
# Generic Dockerfile for AgencyOS Services (runner_service, intake_gateway, etc.)
# Location: C:/Users/felix/Desktop/workspace/agencyos_agents/src/services/Dockerfile
# ============================================================================

FROM python:3.11-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/agencyos_agents/src/services:/agencyos_agents/src:/agencyos_agents:$PWD

WORKDIR /agencyos_agents

# ============================================================================
# INSTALL SYSTEM DEPENDENCIES
# ============================================================================
RUN apt-get update && apt-get install -y --no-install-recommends \
  libpq-dev build-essential gcc git curl \
  && rm -rf /var/lib/apt/lists/*

# ============================================================================
# INSTALL PYTHON DEPENDENCIES
# ============================================================================
COPY requirements.txt .
RUN pip install --no-cache-dir \
  "pika>=1.3.0" \
  asyncpg>=0.29.0 \
  python-dotenv>=1.0.0 \
  requests>=2.31.0 \
  aiofiles>=0.8.0 \
  supabase>=2.0.0 \
  flask==3.0.0 \
  prometheus-flask-exporter>=0.17.1

# ============================================================================
# COPY APPLICATION CODE (maintain layer caching)
# ============================================================================
COPY . ./src/services/

# Copy service-specific entry points for health check endpoints (Phase 3 Hardening)
COPY intake_gateway_entry.py ./intake_gateway_entry.py
COPY knowledge_linker_entry.py ./knowledge_linker_entry.py
COPY state_service_rpc_entry.py ./state_service_rpc_entry.py
COPY trace_consumer_entry.py ./trace_consumer_entry.py
COPY runner_service_entry.py ./runner_service_entry.py
COPY message_bus_client_entry.py ./message_bus_client_entry.py

# Copy trace_consumer module for trace_consumer_entry.py (which imports from it)
COPY trace_consumer/ ./src/services/trace_consumer/

# ============================================================================
# EXPOSE PORT (if service needs external access)
# Services expose HTTP health endpoints on port 8080 (Phase 3 Hardening)
# ============================================================================
EXPOSE 8080

# Note: No default CMD - each service must specify its own entry point in docker-compose.yml
# This prevents the generic intake_gateway_entry.py from being used for all services
