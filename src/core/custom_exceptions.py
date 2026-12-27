# ==================================================
# src/core/custom_exceptions.py
# MANDATE: Defines all custom, domain-specific exceptions used across the AgentOS Kernel.
# These allow services to differentiate between *infrastructure failure* (retryable) 
# and *governance violation* (fatal/non-retryable).
# ==================================================

from typing import List, Dict

class GatewayException(Exception):
    """Base class for all database gateway errors."""
    pass

class GatewayConnectionError(GatewayException):
    """Raised when the physical connection to the database fails 
    (e.g., network timeout, incorrect credentials, service unavailable). Retryable."""
    def __init__(self, message: str, original_error: Exception = None):
        super().__init__(message)
        self.original_error = original_error

class DatabaseGatewayError(GatewayException):
    """Raised when a database operation fails due to schema issues or permission problems."""
    pass

class TransactionBoundaryError(DatabaseGatewayError):
    """Raised when begin(), commit(), or rollback fail."""
    pass

class ComplianceValidationError(Exception):
    """
    CUSTOM BUSINESS EXCEPTION: Raised by the Validator. 
    This signals a policy violation, which is NOT a technical bug but a governance failure.
    Must be caught specifically to prevent transaction abortion.
    """
    def __init__(self, violations: List[Dict], source: str = "validator", rule_id: str = None):
        super().__init__("One or more mandatory compliance rules were violated.")
        self.violations = violations
        self.source = source
        self.rule_id = rule_id

# Note: We rely on the existing StateMachineError and other service exceptions 
# (defined elsewhere) to maintain the full hierarchy.