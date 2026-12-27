# ============================================================================
# Message Bus Client Service Dockerfile
# Location: C:/Users/felix/Desktop/workspace/agencyos_agents/src/services/message_bus_client/Dockerfile
# ============================================================================

FROM python:3.11-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
  PYTHONUNBUFFERED=1 \
  PIP_NO_CACHE_DIR=1 \
  PIP_DISABLE_PIP_VERSION_CHECK=1 \
  PYTHONPATH=/agencyos_agents:/agencyos_agents/src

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
COPY ./src/services/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir \
  "pika>=1.3.0" \
  asyncpg>=0.29.0 \
  python-dotenv>=1.0.0 \
  requests>=2.31.0 \
  aiofiles>=0.8.0 \
  supabase>=2.0.0 \
  flask==3.0.0

# ============================================================================
# COPY APPLICATION CODE (message_bus_client_entry.py)
# ============================================================================
COPY message_bus_client_entry.py ./message_bus_client_entry.py

# ============================================================================
# EXPOSE PORT (if service needs external access)
# ============================================================================
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" 2>/dev/null || exit(1)

# ============================================================================
# ENTRY POINT COMMAND
# Message bus client service entry point
# ============================================================================
CMD ["python", "-u", "message_bus_client_entry.py"]
