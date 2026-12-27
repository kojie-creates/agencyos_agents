# ==================================================
# src/core/exceptions.py
# MANDATE: Defines standard, high-level exceptions used across AgencyOS core services.
# This provides a standardized failure contract for predictable error handling (Try...Catch).
# ==================================================

from typing import List, Dict, Optional
class AgencyOSCoreError(Exception):
    """Base class for all custom AgencyOS system exceptions."""
    pass


class ComplianceValidationError(AgencyOSCoreError):
    """Raised when an incoming message fails to pass the mandatory governance checks (ADR-003)."""
    def __init__(self, violations: List[Dict], source: str = "validator", rule_id: str = None, message: str = "Compliance violation detected."):
        # Store violations directly on the exception object for easy access by calling code.
        self.violations = violations
        self.source = source
        self.rule_id = rule_id
        super().__init__(f"{message} Violations found for {len(violations)} rules.")


class StateMachineError(AgencyOSCoreError):
    """Raised when a state transition fails due to internal logic, data inconsistency, or contract failure (ADR-009)."""
    def __init__(self, reason: str, details: Optional[Dict] = None, message: str = "State transition failed."):
        # Store context and reasons on the exception object.
        self.reason = reason
        self.details = details if details is not None else {}
        super().__init__(f"{message} Reason: {reason}")


class GatewayConnectionError(AgencyOSCoreError):
    """Raised when there is a failure connecting to an external service gateway (DB, message broker)."""
    def __init__(self, reason: str = "Gateway connection failed", details: Optional[Dict] = None):
        self.reason = reason
        self.details = details if details is not None else {}
        super().__init__(reason)
