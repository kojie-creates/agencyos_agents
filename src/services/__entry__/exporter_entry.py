#!/usr/bin/env python3
"""
Prometheus Exporter for Agent Runner Service.

Runs prometheus-flask-exporter to expose runner_service metrics.
"""

import os


# Set environment variables before importing the module
os.environ['PYTHONPATH'] = '/opt/prometheus_flask_exporter_env/lib/python3.11/site-packages'
os.environ['FLASK_PROMETHEUS_PORT'] = '80'
os.environ['METRICS_EXPORTER_PORT'] = os.environ.get('METRICS_EXPORTER_PORT', '8091')


def main():
    """Run prometheus-flask-exporter."""
    target_port = int(os.environ.get('METRICS_EXPORTER_PORT', 8091))
    exporter_host = os.environ.get('FLASK_APP_HOST', 'localhost')
    
    print("Starting Prometheus Flask Exporter...")
    print(f"  Target port: {target_port}")
    print(f"  Host: {exporter_host}")
    print("  Listening on port 80")
    print()
    
    # Import and run prometheus-flask-exporter directly
    from prometheus_flask_exporter import main as pfe_main
    
    pfe_main.main(
        port=80,
        metrics_app_ports=[f'http://{exporter_host}:{target_port}']
    )


if __name__ == "__main__":
    main()
