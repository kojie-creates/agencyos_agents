# Message Bus UI Service
# This service provides a web interface for testing agent-to-agent communication through RabbitMQ
FROM python:3.11-slim

# Install dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy all application files
COPY *.py .
COPY *.html .

# Make the Python script executable
RUN chmod +x *.py

# Expose port
EXPOSE 5000

# Run the Flask app
CMD ["python", "run_message_bus_ui.py"]