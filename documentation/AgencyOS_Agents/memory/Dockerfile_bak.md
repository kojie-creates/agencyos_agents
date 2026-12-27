# Dockerfile for AgencyOS Compliance Engine System

#

# Architecture: Everything under src/, with main entry points at root level

# Working Directory: /agencyos_agents/src (for service modules under src/)

# Root Level Files: main.py, compliance_validator_service.py, evidence_store_service.py

FROM python:3.11-slim

# Set environment variables for best practices

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Set working directory inside container (for service modules under src/)

WORKDIR /agencyos_agents/src

# 2. Install dependencies first (leverage layer caching)

COPY ./src/services/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# 3. Copy application code into proper locations

# Copy all Python source code to /src/ directory

COPY src/ ./src/

# Copy root-level service entry points to parent directory (/agencyos_agents/)

# These are standalone executables that don't belong in src/services/

COPY main.py ../../
COPY compliance_validator_service.py ../../
COPY evidence_store_service.py ../../

# 4. Define default command

# Use relative path from working directory perspective (main.py is at /agencyos_agents/)

# When container starts, PYTHONPATH=src makes everything importable

CMD ["python", "../../main.py"]
