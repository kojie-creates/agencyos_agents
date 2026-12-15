"""
Shadow AI Agent Discovery -- find ungoverned AI agents in customer environments.

Service Boundary: Discovery (WQ-UNI-3505 REQ-3505-001)
Owns the scan lifecycle and result pipeline. Exposes preflight probe,
scanner deploy/status/results, and pilot export. Does NOT own evidence
persistence (runtime/audit/) or compliance classification (runtime/compliance/).

Pairs with Witness registration: finds ungoverned agents and prevents new
ungoverned agents from appearing. This is a different technical category from
enforcement -- discovery is a read-only pass that feeds into the Witness
registration pipeline.

Public API:
    run_scan(environment_id, provider_names=None) -> ScanResult
    format_report(scan_result, environment_name) -> ShadowAgentDiscoveryReport
"""

from .schema import (
    AgentRiskLevel,
    DiscoveredAgent,
    DiscoveredAgentRecord,
    DiscoverySourceLabel,
    RegistrationStatus,
    RiskClassification,
    ScanResult,
    ScanSummary,
    ShadowAgentDiscoveryReport,
    WitnessRegistrationRecommendation,
)
from .scanner import (
    CloudAPIScanner,
    ConfigAuditScanner,
    LogAuditScanner,
    NetworkDiscoveryScanner,
    ScannerEngine,
    ScannerProvider,
)
from .risk_classifier import RiskClassifier
from .witness_bridge import WitnessBridge
from .report_generator import ReportGenerator
from .activation.schema import DiscoveryActivationConfig

# Export fingerprint catalogues
from . import fingerprints

# Export config source resolution
from .config_source import ConfigAuditConfig, ConfigSourceResolver

# Export preflight diagnostics
from .preflight import PreflightReport, ProbeResult, run_preflight

# Export cloud provider implementations
from .cloud_providers.base import CloudProvider, DiscoveryQuotaError
from .cloud_providers.aws import AWSProvider

__all__ = [
    # Schema
    "AgentRiskLevel",
    "DiscoveredAgent",
    "DiscoveredAgentRecord",
    "DiscoverySourceLabel",
    "RegistrationStatus",
    "RiskClassification",
    "ScanResult",
    "ScanSummary",
    "ShadowAgentDiscoveryReport",
    "WitnessRegistrationRecommendation",
    # Scanner
    "ScannerEngine",
    "ScannerProvider",
    "CloudAPIScanner",
    "NetworkDiscoveryScanner",
    "LogAuditScanner",
    "ConfigAuditScanner",
    # Components
    "RiskClassifier",
    "WitnessBridge",
    "ReportGenerator",
    # Fingerprint catalogues
    "fingerprints",
    # Config source
    "ConfigAuditConfig",
    "ConfigSourceResolver",
    # Preflight diagnostics
    "PreflightReport",
    "ProbeResult",
    "run_preflight",
    # Cloud providers
    "CloudProvider",
    "DiscoveryQuotaError",
    "AWSProvider",
]


# ---------------------------------------------------------------------------
# Convenience API
# ---------------------------------------------------------------------------

def run_scan(
    environment_id: str,
    *,
    provider_names: list[str] | None = None,
    config: DiscoveryActivationConfig | None = None,
) -> ScanResult:
    """Run a full discovery scan (convenience wrapper).

    Creates a ScannerEngine with default providers, runs discovery,
    classifies risk, and returns the classified ScanResult.

    Parameters
    ----------
    environment_id : str
        Target environment identifier.
    provider_names : list[str] | None
        Optional filter to run only specific providers by name.

    Returns
    -------
    ScanResult
        Classified scan result with risk assessments.
    """
    engine = ScannerEngine(config=config)
    scan_result = engine.run_scan(environment_id, provider_names=provider_names)
    classifier = RiskClassifier()
    classified = classifier.classify_scan(scan_result)
    return classified


def format_report(
    scan_result: ScanResult,
    environment_name: str = "Unknown Environment",
) -> ShadowAgentDiscoveryReport:
    """Generate a PRISM-format actionable report (convenience wrapper).

    Parameters
    ----------
    scan_result : ScanResult
        Classified scan result.
    environment_name : str
        Human-readable customer environment name.

    Returns
    -------
    ShadowAgentDiscoveryReport
        PRISM-format actionable report.
    """
    generator = ReportGenerator()
    return generator.generate_report(scan_result, environment_name=environment_name)
