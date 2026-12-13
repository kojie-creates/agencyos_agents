#!/bin/bash
# RabbitMQ Topology Setup Script (ADR-016 Compliant)
# This script can be run inside the RabbitMQ container

set -e

echo "[TOPOLOGY] Starting RabbitMQ topology setup..."

# Install pika if not present
pip3 install pika --quiet 2>/dev/null || pip install pika --quiet 2>/dev/null

# Run the Python topology setup script
python3 src/setup_topology.py topology_setup

echo "[TOPOLOGY] Setup completed successfully!"
