# WQ-UNI-351 Phase 2 stub
"""
NIST CSF - deferred to Phase 2.
Placeholder module - raises NotImplementedError on all public APIs.
"""

from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class NISTCSFMapper:
    """Placeholder mapper - raises NotImplementedError on all public APIs."""

    def map_control(self, clause_ref: str) -> FrameworkControlMapping:
        raise NotImplementedError("NIST_CSF implementation deferred to Phase 2")

    def generate_report(self) -> FrameworkControlReport:
        raise NotImplementedError("NIST_CSF implementation deferred to Phase 2")

    def get_art32_mappings(self) -> tuple:
        raise NotImplementedError("NIST_CSF implementation deferred to Phase 2")
