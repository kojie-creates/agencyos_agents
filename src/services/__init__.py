# src/services/__init__.py

# Package-level exports for direct imports from tests
# Note: These submodules have optional dependencies handled individually

from .authorization_engine_entry import AuthorizationEngineService as AuthEngine  # noqa: F401
from .compliance_validator import ComplianceValidator  # noqa: F401
from .evidence_store import EvidenceStore  # noqa: F401
from .message_bus_client import MessageBusClient  # noqa: F401

# Optional - available if prometheus_flask_exporter is installed (Phase 3)
try:
    # Re-export from intake_gateway directory submodules using relative imports
    from .intake_gateway.intake_gateway_entry import IntakeGatewayService as IntakeGSvc  # noqa: F401
    from .intake_gateway.intake_gateway_auth import AuthenticationMiddleware  # noqa: F401
    
    __all__ = [
        "IntakeGatewayService", 
        "AuthenticationMiddleware", 
        "AuthorizationEngineService", 
        "ComplianceValidator", 
        "EvidenceStore", 
        "MessageBusClient"
    ]
except ImportError as e:
    import logging
    logger = logging.getLogger(__name__)
    logger.error(f"Failed to import intake gateway services: {e}")
    
    __all__ = [
        "AuthorizationEngineService", 
        "ComplianceValidator", 
        "EvidenceStore", 
        "MessageBusClient"
    ]
