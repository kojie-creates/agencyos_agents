#!/usr/bin/env python3
"""
Prometheus Exporter for Flask Services (Phase 4 Monitoring Integration)
Provides proper Prometheus-format metrics alongside health check endpoints.

Install: pip install prometheus-flask-exporter
Usage: Add to your service entry points or run as sidecar container.
"""

from prometheus_flask_exporter import PrometheusMetrics


# Create metrics registry for the service
metrics = PrometheusMetrics(app, 
                            app_name="agencyos_service",
                            group_by="endpoint",
                            excluded_paths=["/health", "/ready"])


# Custom counters and gauges for service metrics
metrics.counters["requests_total"].labels("status_code").inc()


def main():
    """Main entry point for Prometheus exporter."""
    print("[PROMETHEUS-EXPORTER] Health check endpoints are available:")
    print("  - GET /health - Liveness probe")
    print("  - GET /ready - Readiness probe")
    print("  - GET /metrics - Prometheus metrics (standard format)")


if __name__ == "__main__":
    main()
