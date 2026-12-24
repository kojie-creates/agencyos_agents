# src/services/__init__.py

# Package-level exports for direct imports from tests
# Note: These submodules have optional dependencies handled individually

from .authorization_engine_entry import AuthorizationEngineService as AuthEngine  # noqa: F401
from .compliance_validator import ComplianceValidator  # noqa: F401
from .evidence_store import EvidenceStore  # noqa: F401
from .message_bus_client import MessageBusClient  # noqa: F401

# Optional - available if prometheus_flask_exporter is installed (Phase 3)
try:
    from .intake_gateway_entry import IntakeGatewayService, AuthenticationMiddleware  # noqa: F401
    __all__ = [
        "IntakeGatewayService", 
        "AuthenticationMiddleware", 
        "AuthorizationEngineService", 
        "ComplianceValidator", 
        "EvidenceStore", 
        "MessageBusClient"
    ]
except ImportError:
    __all__ = [
        "AuthorizationEngineService", 
        "ComplianceValidator", 
        "EvidenceStore", 
        "MessageBusClient"
    ]
