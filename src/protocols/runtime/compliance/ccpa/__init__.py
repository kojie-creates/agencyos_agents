"""
CCPA Compliance Module -- WQ-UNI-3084.

California Consumer Privacy Act (CCPA) as amended by CPRA.

Covers 6 consumer rights:
  - Right to Know (1798.100/110/115)
  - Right to Delete (1798.105)
  - Right to Opt-Out (1798.120)
  - Right to Correct (1798.106)
  - Right to Limit Use of Sensitive PI (1798.121)
  - Right to Non-Discrimination (1798.125)

Instrument: ccpa-v1
Regulatory basis: California Civil Code 1798.100 - 1798.199.100
"""

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    SensitivePICategory,
    CCPARequest,
    CCPAComplianceRecord,
    CCPAOptOutSignal,
    CCPAAssessmentResult,
    CCPA_FAILURE_TYPES,
)
from src.protocols.runtime.compliance.ccpa.engine import CCPAComplianceEngine
from src.protocols.runtime.compliance.ccpa.right_to_know import check_right_to_know, assess_right_to_know_request
from src.protocols.runtime.compliance.ccpa.right_to_delete import check_right_to_delete, assess_right_to_delete_request
from src.protocols.runtime.compliance.ccpa.right_to_opt_out import check_right_to_opt_out, assess_opt_out_signal
from src.protocols.runtime.compliance.ccpa.right_to_correct import check_right_to_correct, assess_right_to_correct_request
from src.protocols.runtime.compliance.ccpa.right_to_limit_use import check_right_to_limit_use, assess_sensitive_pi_use
from src.protocols.runtime.compliance.ccpa.right_to_non_discrimination import check_non_discrimination
from src.protocols.runtime.compliance.ccpa.regulatory_surface import (
    query_ccpa_regulatory_surface,
    get_applicable_ccpa_frameworks,
    CCPAApplicabilityCheck,
)
from src.protocols.runtime.compliance.ccpa.regulatory_surface import (
    configure_ccpa_control_writer,
)


__all__ = [
    # Schema types
    "CCPARight",
    "CCPAComplianceStatus",
    "CCPAVerificationMethod",
    "SensitivePICategory",
    "CCPARequest",
    "CCPAComplianceRecord",
    "CCPAOptOutSignal",
    "CCPAAssessmentResult",
    "CCPA_FAILURE_TYPES",
    # Engine
    "CCPAComplianceEngine",
    # Right to Know
    "check_right_to_know",
    "assess_right_to_know_request",
    # Right to Delete
    "check_right_to_delete",
    "assess_right_to_delete_request",
    # Right to Opt-Out
    "check_right_to_opt_out",
    "assess_opt_out_signal",
    # Right to Correct
    "check_right_to_correct",
    "assess_right_to_correct_request",
    # Right to Limit Use
    "check_right_to_limit_use",
    "assess_sensitive_pi_use",
    # Right to Non-Discrimination
    "check_non_discrimination",
    # Regulatory Surface
    "query_ccpa_regulatory_surface",
    "get_applicable_ccpa_frameworks",
    "CCPAApplicabilityCheck",
    "configure_ccpa_control_writer",
]
