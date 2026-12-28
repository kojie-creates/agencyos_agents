#!/usr/bin/env python3
"""
Health Aggregator Service - container health view for the AgencyOS stack.

Reads container state from the Docker Engine API and exposes it over HTTP.
Requires the Docker socket mounted at /var/run/docker.sock.
"""

from datetime import datetime, timezone

import docker
from docker.errors import DockerException, NotFound
from flask import Flask, jsonify

app = Flask(__name__)

# Logical service name -> real container name (from `docker compose ps`)
TARGET_SERVICES = {
    "rabbitmq_broker": "agencyos_rabbitmq_broker",
    "docker_database": "docker_database",
    "binary_orchestrators_service": "binary_orchestrators_service",
    "runner_service": "runner_service",
    "trace_consumer": "trace_consumer",
    "knowledge_linker": "knowledge_linker",
    "intake_gateway": "intake_gateway",
    "authorization_engine": "auth_engine",
    "state_service": "state_service",
    "health_aggregator": "health_aggregator",
    "health_monitor": "health_monitor",
    "prometheus": "prometheus_monitoring_service",
    "grafana": "grafana_monitoring_UI",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ports(attrs: dict) -> list[dict]:
    """Host bindings from NetworkSettings.Ports, e.g. {"5672/tcp": [{"HostPort": "5672"}]}."""
    ports = []
    mapping = attrs.get("NetworkSettings", {}).get("Ports") or {}
    for container_port, bindings in mapping.items():
        port, _, proto = container_port.partition("/")
        for binding in bindings or []:
            ports.append(
                {
                    "container_port": int(port),
                    "host_port": int(binding["HostPort"]),
                    "protocol": proto or "tcp",
                }
            )
    return ports


def _health_of(container) -> dict:
    running = container.status == "running"
    health = container.attrs.get("State", {}).get("Health")
    if health:
        status = health.get("Status", "unhealthy")
        failures = health.get("FailingStreak", 0)
        recent = len(health.get("Log", []))
    else:
        # No healthcheck configured: running counts as healthy
        status = "healthy" if running else "unhealthy"
        failures = 0
        recent = 0
    return {
        "container_name": container.name,
        "running": running,
        "healthcheck_status": status,
        "failures": failures,
        "recent_checks": recent,
        "ports": _ports(container.attrs),
    }


def _docker_unavailable(message: str):
    return (
        jsonify(
            {
                "status": "error",
                "message": f"Docker API unavailable: {message}",
                "services": {},
            }
        ),
        503,
    )


@app.route("/health")
def health():
    """Liveness probe for this service. Public, no authentication."""
    return jsonify(
        {"status": "healthy", "service": "health_aggregator", "timestamp": _now()}
    )


@app.route("/api/v1/services/health")
def get_service_health():
    try:
        client = docker.from_env()
    except DockerException as e:
        return _docker_unavailable(str(e))

    services = {}
    for name, container_name in TARGET_SERVICES.items():
        try:
            services[name] = _health_of(client.containers.get(container_name))
        except NotFound:
            services[name] = {
                "container_name": container_name,
                "running": False,
                "healthcheck_status": "not_found",
                "failures": 0,
                "recent_checks": 0,
                "ports": [],
                "error": f"Container {container_name} not found",
            }
        except DockerException as e:
            services[name] = {
                "container_name": container_name,
                "running": False,
                "healthcheck_status": "unhealthy",
                "failures": 0,
                "recent_checks": 0,
                "ports": [],
                "error": str(e),
            }

    total = len(TARGET_SERVICES)
    running_count = sum(1 for s in services.values() if s["running"])
    healthy_count = sum(
        1
        for s in services.values()
        if s["running"] and s["healthcheck_status"] == "healthy"
    )
    if healthy_count == total:
        overall = "healthy"
    elif healthy_count >= total * 0.7:
        overall = "degraded"
    else:
        overall = "unhealthy"

    return jsonify(
        {
            "timestamp": _now(),
            "overall_status": overall,
            "total_services": total,
            "running_count": running_count,
            "healthy_count": healthy_count,
            "services": services,
        }
    )


@app.route("/api/v1/services")
def list_services():
    try:
        client = docker.from_env()
    except DockerException as e:
        return _docker_unavailable(str(e))

    services_list = []
    for c in client.containers.list():
        if c.status != "running":
            continue
        name = next(
            (n for n, cn in TARGET_SERVICES.items() if cn == c.name), c.short_id[:8]
        )
        tags = c.image.tags
        services_list.append(
            {
                "name": name,
                "running": True,
                "image": tags[0] if tags else c.image.id[:12],
                "status": c.status,
            }
        )

    return jsonify(
        {
            "timestamp": _now(),
            "total_count": len(services_list),
            "running_count": len(services_list),
            "services": services_list,
        }
    )


if __name__ == "__main__":
    print("=" * 60)
    print("AgencyOS Health Aggregator Service")
    print("=" * 60)
    app.run(host="0.0.0.0", port=8089, threaded=True)
