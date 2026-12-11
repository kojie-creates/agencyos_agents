# ============================================================================
# AGENCYOS COMPLIANCE ENGINE - Production Dockerfile (with Health Endpoints)
# Location: C:/Users/felix/Desktop/workspace/agencyos_agents/Dockerfile
# ============================================================================

FROM python:3.11-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
  PYTHONUNBUFFERED=1 \
  PIP_NO_CACHE_DIR=1 \
  PIP_DISABLE_PIP_VERSION_CHECK=1 \
  PYTHONPATH=/src:/

WORKDIR /

# ============================================================================
# INSTALL SYSTEM DEPENDENCIES AS ROOT FIRST (before creating user)
# ============================================================================
RUN apt-get update && apt-get install -y --no-install-recommends \
  libpq-dev build-essential gcc git curl \
  && rm -rf /var/lib/apt/lists/*

# ============================================================================
# INSTALL PYTHON DEPENDENCIES AS ROOT FIRST (before creating user)
# ============================================================================
COPY requirements.txt .

RUN pip install --no-cache-dir \
  "pika>=1.3.0" \
  asyncpg>=0.29.0 \
  python-dotenv>=1.0.0 \
  requests>=2.31.0 \
  aiofiles>=0.8.0 \
  supabase>=2.0.0 \
  flask==3.0.0

# ============================================================================
# COPY APPLICATION CODE (maintain layer caching)
# ============================================================================
COPY src/ ./src/

# ============================================================================
# ENVIRONMENT VARIABLES (set defaults directly in Dockerfile)
# Note: .env file mounted from host via volumes in docker-compose.yml
# ============================================================================
ENV RABBITMQ_HOST=localhost \
  RABBITMQ_PORT=5672 \
  RABBITMQ_USER=isig_admin \
  RABBITMQ_VHOST=/  \
  VAULT_STAGING_DIR=temp_vault_staging

# ============================================================================
# REST HEALTH ENDPOINTS (Port 8080)
# Enables liveness/readiness probes and external monitoring
# ============================================================================
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" 2>/dev/null || exit(1)

# ============================================================================
# ENTRY POINT COMMAND
# Uses health endpoints and ADR-compliant message processing
# ============================================================================
CMD ["python", "src/services/runner_service_entry.py"]
