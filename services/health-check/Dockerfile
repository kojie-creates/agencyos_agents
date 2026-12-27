# Health Monitor Service
# Multi-stage build for health check monitoring

FROM python:3.11-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY ./src/services/requirements.txt ./requirements.txt

# Install dependencies
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY health_monitor.py /app/health_monitor.py

# Create non-root user
RUN useradd --create-home -s /bin/bash health && \
    chown -R health:health /app
USER health

WORKDIR /app

CMD ["python", "/app/health_monitor.py", "--interval", "30"]

# --- Production image ---

FROM python:3.11-slim

WORKDIR /app

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and app from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /app/health_monitor.py /app/health_monitor.py

# Create config directory
RUN mkdir -p /app/config

# Copy config files if they exist
COPY config/ /app/config/

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV DB_HOST=localhost
ENV DB_PORT=5432
ENV DB_NAME=agencyos_auth
ENV DB_USER=agencyos
ENV DB_PASSWORD=${DB_PASSWORD:-changeme}

# Create non-root user
RUN useradd --create-home -s /bin/bash health && \
    chown -R health:health /app
USER health

WORKDIR /app

# Default command
CMD ["python", "/app/health_monitor.py", "--interval", "30"]
