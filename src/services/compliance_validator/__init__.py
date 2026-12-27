# src/services/__init__.py
# Re-export main service class
# from .ComplianceValidator

from src.services.compliance_validator.ComplianceValidator import ComplianceValidator
# from src.services.compliance_validator.compliance_validator_service import compliance_validator_service

__all__ = ["ComplianceValidator" ]
