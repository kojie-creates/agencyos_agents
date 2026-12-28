#!/usr/bin/env python3
"""
Health Aggregator Service - Lightweight Container Health Monitor
=================================================================

Exposes a single endpoint to query health status of all containers.
Uses Docker Engine API for lightweight container inspection.
No authentication required (internal service).
"""

from datetime import datetime
from flask import Flask, jsonify

# Simple HTTP server (no Flask auth)
app = Flask(__name__)

# Target containers - matches docker-compose.yml service names
TARGET_SERVICES = {
    "rabbitmq_broker": "rabbitmq_broker (AMQP 5672| UI 15672)",
    "docker_database": "docker_database (Postgres 16 : internal 5432)",
    "binary_orchestrators_service": "binary_orchestrators_service (Dual-model routing)",
    "runner_service": "runner_service (Orchestration :8082)",
    "trace_consumer": "trace_consumer (Audit trail :8083)",
    "knowledge_linker": "knowledge_linker (Knowledge :8084)",
    "intake_gateway": "intake_gateway (Ingress :8080)",
    "authorization_engine": "auth_engine (Auths and approvals :8087)",
    "state_service": "state_service (State RPC :8086)",
    "health_aggregator": "health_aggregator (Container health :8089)",
    "health_monitor": "health_monitor (Polls /health, logs : heartbeep)",
    "prometheus": "prometheus (monitoring service, Metrics :9091)",
    "grafana": "grafana monitoring ui (Dashboards :3000)",
}

# Port mappings from docker-compose.yml
PORT_MAPPINGS = {
    "prometheus": 9091,
    "grafana": 3000,
    "intake_gateway": 8080,
    "runner_service": 8082,
    "trace_consumer": 8083,
    "knowledge_linker": 8084,
    "state_service": 8086,
    "authorization_engine": 8087,
}


@app.route("/health")
def health():
    """
    Health check endpoint - returns service status.
    Public endpoint (no authentication).
    """
    return jsonify(
        {
            "status": "healthy",
            "service": "health_aggregator",
            "timestamp": datetime.now().isoformat(),
        }
    )


@app.route("/api/v1/services/health")
def get_service_health():
    """
    Get health status of all containers via Docker Engine API.
    Returns consolidated health status for dashboard.

    GET /api/v1/services/health

    Response:
    {
        "timestamp": "2024-01-15T10:30:00",
        "services": {
            "rabbitmq": {
                "container_name": "agencyos-rabbitmq_v2",
                "status": "running",
                "healthcheck_status": "healthy",
                "port": 5672,
                "management_port": 15672
            },
            ...
        }
    }
    """
    try:
        import docker
        from docker import from_env as create_docker_client

        client = create_docker_client()

        # Build health status for all services
        service_health = {}
        running_count = 0
        healthy_count = 0

        for service_name, container_name in TARGET_SERVICES.items():
            try:
                container = client.containers.get(container_name)

                # Check if container is running
                is_running = container.status == "running"
                if is_running:
                    running_count += 1

                # Get health status from docker healthcheck
                state = container.attrs.get("State", {})
                health_info = state.get("Health", {})

                if health_info:
                    # Container has a health check configured
                    health_status = health_info.get("Status", "unhealthy")
                    next_check = health_info.get("NextLogTime", None)
                    failures = len(health_info.get("FailingSticks", []))
                    successful = len(health_info.get("Log", []))

                else:
                    # No health check configured - treat as healthy if running
                    health_status = "healthy" if is_running else "unhealthy"
                    next_check = None
                    failures = 0
                    successful = 0

                service_health[service_name] = {
                    "container_name": container.name,
                    "status": service_name,
                    "running": is_running,
                    "healthcheck_status": health_status,
                    "next_check": next_check,
                    "failures": failures,
                    "successful_checks": successful,
                    "ports": [],
                }

                # Add port mappings from container spec
                for mapping in container.attrs["NetworkSettings"]["Ports"].keys():
                    parsed = mapping.split("/")
                    port_num = (
                        int(parsed[1].split("-")[0])
                        if len(parsed) > 1
                        else int(parsed[0])
                    )
                    service_health[service_name]["ports"].append(
                        {
                            "container_port": (
                                parsed[0] if len(parsed) > 1 else str(port_num)
                            ),
                            "host_port": parsed[-1],
                            "protocol": (
                                "/" + mapping.split("/").pop()
                                if "/" in mapping
                                else "tcp"
                            ),
                        }
                    )

                # Track healthy services (for overall status)
                if health_status == "healthy" and is_running:
                    healthy_count += 1

            except docker.errors.NotFound:
                service_health[service_name] = {
                    "container_name": container_name,
                    "status": service_name,
                    "running": False,
                    "healthcheck_status": "not_found",
                    "next_check": None,
                    "failures": 0,
                    "successful_checks": 0,
                    "ports": [],
                    "error": f"Container {container_name} not found",
                }
            except Exception as e:
                service_health[service_name] = {
                    "container_name": container_name,
                    "status": service_name,
                    "running": False,
                    "healthcheck_status": "unhealthy",
                    "next_check": None,
                    "failures": 0,
                    "successful_checks": 0,
                    "error": str(e),
                }

        # Calculate overall health status
        total_services = len(TARGET_SERVICES) + len(
            [s for s in ["prometheus", "grafana"]]
        )  # +2 for monitoring services

        if healthy_count == total_services:
            overall_status = "healthy"
        elif healthy_count >= total_services * 0.7:  # At least 70% healthy
            overall_status = "degraded"
        else:
            overall_status = "unhealthy"

        return jsonify(
            {
                "timestamp": datetime.now().isoformat(),
                "overall_status": overall_status,
                "total_services": total_services,
                "running_count": running_count,
                "healthy_count": healthy_count,
                "services": service_health,
            }
        )

    except docker.errors.DockerException as e:
        # Docker daemon not available or other Docker API error
        return (
            jsonify(
                {
                    "status": "error",
                    "message": f"Docker API unavailable: {str(e)}",
                    "services": {},
                }
            ),
            503,
        )

    except ImportError:
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Docker Python SDK not installed",
                    "services": {},
                }
            ),
            503,
        )


@app.route("/api/v1/services")
def list_services():

    try:
        import docker

        client = docker.from_env()

        services_list = []
        running_count = 0

        all_containers = client.containers.list()

        for container in all_containers:
            service_name = None
            for name, container_name in TARGET_SERVICES.items():
                if container.name == container_name:
                    service_name = name
                    break

            if service_name or not any(
                s["name"]
                == container.name.split("_")[-1].replace("v2", "").replace("_", "-")
                for s in services_list
            ):
                pass  # Simple matching

            if container.running:
                running_count += 1

                services_list.append(
                    {
                        "name": service_name or container.short_id[:8],
                        "running": True,
                        "image": (
                            container.image.tags[0]
                            if container.image.tags
                            else container.image.id[:12]
                        ),
                        "status": container.status,
                    }
                )

        return jsonify(
            {
                "timestamp": datetime.now().isoformat(),
                "total_count": len(services_list),
                "running_count": running_count,
                "services": services_list,
            }
        )

    except Exception as e:
        return (
            jsonify(
                {"status": "error", "message": f"Docker API unavailable: {str(e)}"}
            ),
            503,
        )


if __name__ == "__main__":
    print("=" * 60)
    print("🔍 AgencyOS Health Aggregator Service")
    print("=" * 60)

    # Start Flask app
    app.run(host="0.0.0.0", port=8089, threaded=True)
