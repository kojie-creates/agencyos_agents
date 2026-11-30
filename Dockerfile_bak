# Dockerfile for AgencyOS
# This container sets up the environment to run the core Agent Operating System logic.

# 1. Use a stable Python base image
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Define working directory inside the container
WORKDIR /agencyos_agents

# 2. Install dependencies
# Copy only requirements first to leverage Docker layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 3. Copy the rest of the application code
# We copy all source services and modules
COPY . /agencyos_agents

# Optional: Expose any ports if a web server component were added (e.g., FastAPI/Flask)
# Since this appears to be an internal script-based agent system, we might not need to expose anything,
# but it's good practice if future network components are added.

# 4. Define the default command or entrypoint
# We set the CMD to run the main application file, which presumably orchestrates all services.
CMD ["python", "C:/Users/felix/Desktop/workspace/agencyos_agents/main.py"]
