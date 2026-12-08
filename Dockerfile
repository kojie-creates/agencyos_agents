# ============================================================================
# AGENCYOS COMPLIANCE ENGINE - Production Dockerfile (Simplified Version)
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
  aiofiles>=0.8.0

RUN pip install --no-cache-dir supabase>=2.0.0

# ============================================================================
# NOW CREATE NON-ROOT USER (after packages are installed)
# ============================================================================
# RUN useradd --create-home --shell /bin/bash agent && chown -R agent:agent /src

# ============================================================================
# SET OWNERSHIP OF SITE-PACKAGES TO AGENT USER (critical for permissions!)
# ============================================================================
# USER root  # Temporarily switch back to root
# RUN chmod -R u+w /usr/local/lib/python3.11/site-packages \
#   && chown -R agent:agent /src

# Switch back to non-root user for runtime security
# USER agent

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
# HEALTH CHECK (optional)
# ============================================================================
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" 2>/dev/null || exit(1)

# ============================================================================
# ENTRY POINT COMMAND (CRITICAL: Use relative path for cross-platform compatibility!)
# ============================================================================
# CMD ["python", "-u", "src/services/compliance_engine/runner_service.py"]
CMD ["python", "main.py"]
