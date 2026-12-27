# src/services/__init__.py

# Package-level exports for direct imports from tests
# Note: These submodules have optional dependencies handled individually

# Optional - available if prometheus_flask_exporter is installed (Phase 3)
try:
    # Re-export from intake_gateway directory submodules using relative imports
    from __entry__.intake_gateway.intake_gateway_entry import IntakeGatewayService as IntakeGSvc  # noqa: F401
    # from .intake_gateway.intake_gateway_auth import AuthenticationMiddleware  # noqa: F401

    __all__ = [
        "IntakeGatewayService",

    ]
except ImportError as e:
    import logging
    logger = logging.getLogger(__name__)
    logger.error(f"Failed to import intake gateway services: {e}")
