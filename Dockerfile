# Dockerfile.fixed for AgencyOS agents
FROM python:3.11-slim

# src/ is imported two ways: "src.services..." (main.py) and "services..." (StateService).
# Both roots must be on the path.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/agencyos_agents:/agencyos_agents/src

WORKDIR /agencyos_agents

# Dependencies first for layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code. .dockerignore keeps .env, the virtualenv and git out of the image.
COPY . .

# Relative path inside the container. The old CMD pointed at a Windows host path.
# Fixed: Use absolute Unix paths and appropriate entry points for RPC services
CMD ["python", "src/services/state_service/state_service_rpc.py"]
