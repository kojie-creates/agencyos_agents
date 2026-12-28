# ============================================================================
# Generic Dockerfile for AgencyOS Services (runner_service, intake_gateway, etc.)
# Location: src/services/Dockerfile   (build context: repo root)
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
COPY src/services/requirements.txt ./requirements.txt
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
COPY src/services/ ./src/services/
# Shared packages imported by services (src.auth via src/services/__init__.py, src.core for db/logging)
COPY src/auth/ ./src/auth/
COPY src/core/ ./src/core/
COPY src/services/entry_point/ ./src/services/entry_point/
COPY src/services/health/ ./src/services/health/
COPY src/services/intake_gateway/ ./src/services/intake_gateway/

COPY src/services/message_bus_client/ ./src/services/message_bus_client/
COPY src/services/message_bus_service/ ./src/services/message_bus_service/
# Copy service-specific entry points for health check endpoints (Phase 3 Hardening)
# COPY src/services/entry_point/authorization_engine_entry.py ./authorization_engine_entry.py
# COPY src/services/entry_point/dual_model_orchestrator_entry.py ./dual_model_orchestrator_entry.py
# COPY src/services/entry_point/exporter_entry.py ./exporter_entry.py
# COPY src/services/entry_point/health_aggregator_entry.py ./health_aggregator_entry.py
# COPY src/services/entry_point/intake_gateway_entry.py ./intake_gateway_entry.py
# COPY src/services/entry_point/knowledge_linker_entry.py ./knowledge_linker_entry.py
# COPY src/services/entry_point/runner_service_entry.py ./runner_service_entry.py
# COPY src/services/entry_point/state_service_rpc_entry.py ./state_service_rpc_entry.py
# COPY src/services/entry_point/trace_consumer_entry.py ./trace_consumer_entry.py
# COPY src/services/entry_point/message_bus_client_entry.py ./message_bus_client_entry.py

# Copy trace_consumer module for trace_consumer_entry.py (which imports from it)
COPY src/services/trace_consumer/ ./src/services/trace_consumer/

# ============================================================================
# EXPOSE PORT (if service needs external access)
# Services expose HTTP health endpoints on port 8080 (Phase 3 Hardening)
# ============================================================================
EXPOSE 8080

# Note: No default CMD - each service must specify its own entry point in docker-compose.yml
# This prevents the generic intake_gateway_entry.py from being used for all services
CMD ["python", "runner_service_entry.py"]
