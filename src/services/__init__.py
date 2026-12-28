"""Lazy exports for AgencyOS service entry points.

Each name imports its module on first access, so importing this package
does not load pika, Prometheus, or the other service dependencies.
"""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.auth.authorization_engine_auth import (
        AuthorizationEngineAuth as Auth_Port8087,
    )
    from src.services.entry_point.dual_model_orchestrator_entry import (
        DualModelOrchestratorService as Orchestrator_Internal,
    )

    from src.services.entry_point.intake_gateway_entry import (
        IntakeGatewayService as Ingress_Port8080,
    )
    from src.services.entry_point.runner_service_entry import (
        RunnerService as Runner_Port8082,
    )
    from src.services.health.health_check_service import (
        HealthCheckService as HealthMonitor_Internal,
    )
    from src.services.knowledge_linker import KnowledgeLinker as Knowledge_Port8084
    from src.services.state_service import StateService as State_Port8086
    from src.services.trace_consumer.trace_consumer import (
        TraceConsumer as Trace_Port8083,
    )

_EXPORTS: dict[str, tuple[str, str]] = {
    "Ingress_Port8080": (
        "src.services.entry_point.intake_gateway_entry",
        "IntakeGatewayService",  # ingestion gateway (ADR-016)
    ),
    "Runner_Port8082": (
        "src.services.entry_point.runner_service_entry",
        "RunnerService",  # central orchestration point for all agents
    ),
    "Trace_Port8083": (
        "src.services.trace_consumer.trace_consumer",
        "TraceConsumer",  # audit trail for every agent action
    ),
    "Knowledge_Port8084": (
        "src.services.knowledge_linker",
        "KnowledgeLinker",  # knowledge retrieval and graph operations
    ),
    "State_Port8086": (
        "src.services.state_service",
        "StateService",  # transactional state contract (ADR-009)
    ),
    "Auth_Port8087": (
        "src.auth.authorization_engine_auth",
        "AuthorizationEngineAuth",  # token, approval, PDP (ADR-020)
    ),
    "Health_Port8089": (
        "src.services.entry_point.health_aggregator_entry",
        "HealthAggregator",  # container health view for the dashboard
    ),
    "Orchestrator_Internal": (
        "src.services.entry_point.dual_model_orchestrator_entry",
        "DualModelOrchestratorService",  # complexity routing (ADR-012)
    ),
    "HealthMonitor_Internal": (
        "src.services.health.health_check_service",
        "HealthCheckService",  # polls service health
    ),
}

__all__ = [
    "Ingress_Port8080",
    "Runner_Port8082",
    "Trace_Port8083",
    "Knowledge_Port8084",
    "State_Port8086",
    "Auth_Port8087",
    "Orchestrator_Internal",
    "HealthMonitor_Internal",
]


def __getattr__(name: str) -> Any:
    try:
        module_path, attr = _EXPORTS[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    return getattr(import_module(module_path), attr)
