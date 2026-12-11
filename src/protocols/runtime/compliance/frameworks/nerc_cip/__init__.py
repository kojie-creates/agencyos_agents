# WQ-UNI-351 Phase 2 stub
"""
NERC_CIP - deferred to Phase 2.
Placeholder module - raises NotImplementedError on all public APIs.
"""

from src.protocols.runtime.compliance.frameworks.schema import (
    ComplianceFramework,
    ComplianceStatus,
    FrameworkControlMapping,
    FrameworkControlReport,
)


class NERCCIPMapper:
    """Placeholder mapper - raises NotImplementedError on all public APIs."""

    def map_control(self, clause_ref: str) -> FrameworkControlMapping:
        raise NotImplementedError("NERC_CIP implementation deferred to Phase 2")

    def generate_report(self) -> FrameworkControlReport:
        raise NotImplementedError("NERC_CIP implementation deferred to Phase 2")

    def get_art32_mappings(self) -> tuple:
        raise NotImplementedError("NERC_CIP implementation deferred to Phase 2")