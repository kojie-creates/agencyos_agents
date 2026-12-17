<<<<<<< HEAD
<<<<<<< HEAD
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
# NOTE: main.py currently fails on import (src.services.compliance_engine is missing).
CMD ["python", "tests\pre-exist\test_harness.py"]
=======
# Dockerfile for AgencyOS
# This container sets up the environment to run the core Agent Operating System logic.

# 1. Use a stable Python base image
=======
# Dockerfile.fixed for AgencyOS agents
>>>>>>> 61f28a9 (updated to fix dockerfile and compose)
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

<<<<<<< HEAD
# Optional: Expose any ports if a web server component were added (e.g., FastAPI/Flask)
# Since this appears to be an internal script-based agent system, we might not need to expose anything,
# but it's good practice if future network components are added.

# 4. Define the default command or entrypoint
# We set the CMD to run the main application file, which presumably orchestrates all services.
CMD ["python", "C:/Users/felix/Desktop/workspace/agencyos_agents/main.py"]
>>>>>>> 3c4a0bf (first commit)
=======
# Relative path inside the container. The old CMD pointed at a Windows host path.
# NOTE: main.py currently fails on import (src.services.compliance_engine is missing).
CMD ["python", "tests\pre-exist\test_harness.py"]
>>>>>>> 61f28a9 (updated to fix dockerfile and compose)
