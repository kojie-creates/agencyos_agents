# src/services/__init__.py

# Package-level exports for direct imports from services
# Note: These submodules have optional dependencies handled individually

# Optional - available if prometheus_flask_exporter is installed (Phase 3)
try:
    # Re-export from intake_gateway directory submodules using relative imports
    from src.services.intake_gateway import (
        IntakeGatewayService as Ingress_Port8080,
    )  # noqa: F401

    # from .intake_gateway.intake_gateway_auth import AuthenticationMiddleware  # noqa: F401

    __all__ = [
        "Ingress_Port8080",
    ]
except ImportError as e:
    import logging

    logger = logging.getLogger(__name__)
    logger.error(f"Failed to import intake gateway services: {e}")
