"""
runtime/compliance/crypto_compliance_binding.py -- WQ-UNI-076

Cryptographic Compliance Binding Engine.

Binds cryptographic state and usage directly to regulatory requirements
across jurisdictions (PQC, CBOM, HNDL → DORA, NIS2, GDPR, PCI DSS).

Design constraints (inherited from project admissibility rules):
- All outputs are deterministic and reproducible under identical conditions.
- No implicit assumptions; every state is explicitly validated.
- Missing or unverifiable data produces a failure state, not a silent pass.
- Every compliance report carries temporal validity context.
- Schema contracts with upstream modules (hndl_risk, crypto_timeline) are explicit.

Public API
----------
  CryptoComplianceStatus      -- enum: READY, AT_RISK, NON_COMPLIANT, UNKNOWN
  RegulationMapping           -- enum: DORA, NIS2, GDPR, PCI_DSS
  CryptoRegulatoryMapping     -- immutable record of regulation requirement
  CryptoComplianceFinding     -- individual compliance finding
  CryptoComplianceBindingReport -- aggregate report with per-regulation status
  CryptoComplianceBinder      -- main class; report() → CryptoComplianceBindingReport
  CryptoComplianceError       -- raised on unrecoverable compliance error
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from src.protocols.runtime.secrets_management.hndl_risk import HNDLEnforcementReport
from src.protocols.runtime.secrets_management.crypto_timeline import (
    DeprecationEngine,
    AlgorithmPhase,
)


# ---------------------------------------------------------------------------
# Compliance status enum
# ---------------------------------------------------------------------------

class CryptoComplianceStatus(str, Enum):
    """
    Overall cryptographic compliance status per regulation.

    READY        -- All crypto controls meet regulation requirements.
    AT_RISK      -- One or more crypto controls approaching deadline
                    (deprecated but not yet forbidden).
    NON_COMPLIANT -- One or more crypto controls violate regulation
                    (forbidden algorithms in use, HNDL-exposed assets).
    UNKNOWN      -- Compliance cannot be determined (missing data).
    """

    READY = "ready"
    AT_RISK = "at_risk"
    NON_COMPLIANT = "non_compliant"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Regulation mapping enum
# ---------------------------------------------------------------------------

class RegulationMapping(str, Enum):
    """
    Supported regulatory frameworks for crypto compliance binding.
    """

    DORA = "dora"        # Digital Operational Resilience Act (EU)
    NIS2 = "nis2"        # Network and Information Systems Directive 2 (EU)
    GDPR = "gdpr"        # General Data Protection Regulation (EU)
    PCI_DSS = "pci_dss"  # Payment Card Industry Data Security Standard


# ---------------------------------------------------------------------------
# Regulatory requirement mapping
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CryptoRegulatoryMapping:
    """
    Maps a cryptographic control to specific regulatory requirements.

    Fields
    ------
    regulation        : RegulationMapping identifier.
    article_reference : Specific article/section (e.g., "Art. 16(1)").
    requirement_text  : Human-readable requirement summary.
    control_type      : Type of control (encryption, key_management, algorithm_approval).
    mandatory         : True if this is a mandatory (shall) vs. recommended (should) requirement.
    """

    regulation: RegulationMapping
    article_reference: str
    requirement_text: str
    control_type: str
    mandatory: bool


# ---------------------------------------------------------------------------
# Compliance finding
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CryptoComplianceFinding:
    """
    Individual compliance finding for a specific crypto asset or algorithm.

    Fields
    ------
    finding_id        : Unique identifier for this finding.
    asset_id          : Data asset or key identifier (if applicable).
    algorithm_id      : Cryptographic algorithm identifier.
    regulation        : RegulationMapping affected.
    status            : CryptoComplianceStatus for this finding.
    article_reference : Specific regulatory article/section.
    finding_summary   : Human-readable summary of the finding.
    risk_level        : high, medium, low based on mandatory status and exposure.
    evaluated_at      : UTC timestamp of evaluation.
    """

    finding_id: str
    asset_id: Optional[str]
    algorithm_id: str
    regulation: RegulationMapping
    status: CryptoComplianceStatus
    article_reference: str
    finding_summary: str
    risk_level: str  # "high", "medium", "low"
    evaluated_at: datetime

    def __post_init__(self) -> None:
        if self.risk_level not in ("high", "medium", "low"):
            raise ValueError(
                f"CryptoComplianceFinding: risk_level must be 'high', 'medium', or 'low', "
                f"got '{self.risk_level}'"
            )


# ---------------------------------------------------------------------------
# Compliance binding report
# ---------------------------------------------------------------------------

@dataclass
class CryptoComplianceBindingReport:
    """
    Aggregate cryptographic compliance binding report across all regulations.

    Fields
    ------
    reported_at           : UTC timestamp of report generation.
    overall_status        : Worst-case status across all regulations.
    per_regulation_status : Dict[RegulationMapping, CryptoComplianceStatus].
    total_findings        : Total number of findings.
    non_compliant_count   : Count of NON_COMPLIANT findings.
    at_risk_count         : Count of AT_RISK findings.
    hnndl_exposed_count   : Count of HNDL-exposed asset findings.
    forbidden_algo_count  : Count of forbidden algorithm findings.
    deprecated_algo_count : Count of deprecated algorithm findings.
    findings              : List of individual CryptoComplianceFinding records.
    """

    reported_at: datetime
    overall_status: CryptoComplianceStatus
    per_regulation_status: dict[RegulationMapping, CryptoComplianceStatus]
    total_findings: int
    non_compliant_count: int
    at_risk_count: int
    hnndl_exposed_count: int
    forbidden_algo_count: int
    deprecated_algo_count: int
    findings: list[CryptoComplianceFinding] = field(default_factory=list)

    @property
    def is_compliant(self) -> bool:
        """True only when overall_status is READY."""
        return self.overall_status == CryptoComplianceStatus.READY

    def findings_by_regulation(
        self, regulation: RegulationMapping
    ) -> list[CryptoComplianceFinding]:
        """Return findings for a specific regulation."""
        return [f for f in self.findings if f.regulation == regulation]

    def findings_by_risk_level(
        self, risk_level: str
    ) -> list[CryptoComplianceFinding]:
        """Return findings filtered by risk level."""
        return [f for f in self.findings if f.risk_level == risk_level]


# ---------------------------------------------------------------------------
# Compliance error
# ---------------------------------------------------------------------------

class CryptoComplianceError(Exception):
    """Raised when crypto compliance binding encounters an unrecoverable error."""


# ---------------------------------------------------------------------------
# Crypto compliance binder
# ---------------------------------------------------------------------------

class CryptoComplianceBinder:
    """
    Binds cryptographic state and usage to regulatory requirements.

    Aggregates HNDL risk and algorithm deprecation state into per-regulation
    compliance findings with explicit regulatory article mappings.

    Usage::

        from src.protocols.runtime.secrets_management.hndl_risk import HNDLRiskScanner, HNDLEnforcementReport
        from src.protocols.runtime.secrets_management.crypto_timeline import DeprecationEngine
        from src.protocols.runtime.compliance.crypto_compliance_binding import (
            CryptoComplianceBinder,
            RegulationMapping,
        )

        binder = CryptoComplianceBinder(
            hndl_report=hndl_report,
            deprecation_engine=deprecation_engine,
            regulations=[RegulationMapping.DORA, RegulationMapping.NIS2],
        )
        report = binder.report(now=datetime.now(timezone.utc))
    """

    # Regulatory requirement mappings (class-level constants)
    REGULATORY_REQUIREMENTS: dict[RegulationMapping, list[CryptoRegulatoryMapping]] = {
        RegulationMapping.DORA: [
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.DORA,
                article_reference="Art. 16(1)",
                requirement_text="ICT-related risk management measures must ensure "
                                "resilience, continuity and availability of ICT systems.",
                control_type="encryption",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.DORA,
                article_reference="Art. 16(3)",
                requirement_text="ICT tools, protocols and functions must be updated "
                                "to address identified risks and vulnerabilities.",
                control_type="algorithm_approval",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.DORA,
                article_reference="Art. 16(5)",
                requirement_text="Critical ICT systems must implement appropriate "
                                "cryptographic controls and key management.",
                control_type="key_management",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.DORA,
                article_reference="Art. 16(7)",
                requirement_text="ICT risk management must anticipate future threats "
                                "including post-quantum cryptography threats.",
                control_type="algorithm_approval",
                mandatory=True,
            ),
        ],
        RegulationMapping.NIS2: [
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.NIS2,
                article_reference="Art. 21(2)",
                requirement_text="Appropriate and proportionate technical and "
                                "organizational measures for risk management.",
                control_type="encryption",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.NIS2,
                article_reference="Art. 21(4)",
                requirement_text="Measures shall include cryptography and encryption.",
                control_type="encryption",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.NIS2,
                article_reference="Art. 21(5)",
                requirement_text="Incident handling and crisis management measures.",
                control_type="algorithm_approval",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.NIS2,
                article_reference="Art. 21(7)",
                requirement_text="Supply chain security and cryptographic dependencies.",
                control_type="algorithm_approval",
                mandatory=True,
            ),
        ],
        RegulationMapping.GDPR: [
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.GDPR,
                article_reference="Art. 32(1)(a)",
                requirement_text="Pseudonymisation and encryption of personal data.",
                control_type="encryption",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.GDPR,
                article_reference="Art. 32(1)(b)",
                requirement_text="Ability to ensure confidentiality, integrity, "
                                "availability and resilience of processing.",
                control_type="encryption",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.GDPR,
                article_reference="Art. 32(4)",
                requirement_text="Process for regularly testing and evaluating "
                                "effectiveness of technical measures.",
                control_type="algorithm_approval",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.GDPR,
                article_reference="Art. 33",
                requirement_text="Notification of personal data breach to authority.",
                control_type="encryption",
                mandatory=True,
            ),
        ],
        RegulationMapping.PCI_DSS: [
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.PCI_DSS,
                article_reference="Req. 3.4",
                requirement_text="Render PAN unreadable anywhere it is stored.",
                control_type="encryption",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.PCI_DSS,
                article_reference="Req. 3.4.1",
                requirement_text="Strong cryptography must be used to render "
                                "cardholder data unreadable.",
                control_type="encryption",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.PCI_DSS,
                article_reference="Req. 3.6",
                requirement_text="Fully document and implement all key management "
                                "processes and procedures.",
                control_type="key_management",
                mandatory=True,
            ),
            CryptoRegulatoryMapping(
                regulation=RegulationMapping.PCI_DSS,
                article_reference="Req. 3.6.8",
                requirement_text="Retired or replaced keys must be archived securely.",
                control_type="key_management",
                mandatory=True,
            ),
        ],
    }

    def __init__(
        self,
        *,
        hndl_report: HNDLEnforcementReport,
        deprecation_engine: DeprecationEngine,
        regulations: Optional[list[RegulationMapping]] = None,
    ) -> None:
        """
        Initialize the crypto compliance binder.

        Args:
            hndl_report:        Completed HNDLEnforcementReport from HNDLRiskScanner.
            deprecation_engine: DeprecationEngine with algorithm registry populated.
            regulations:        List of regulations to evaluate. Defaults to all
                                supported regulations if None.

        Raises:
            CryptoComplianceError: if required arguments are missing or wrong type.
        """
        if not isinstance(hndl_report, HNDLEnforcementReport):
            raise CryptoComplianceError(
                "CryptoComplianceBinder: hndl_report must be an HNDLEnforcementReport instance"
            )
        if not isinstance(deprecation_engine, DeprecationEngine):
            raise CryptoComplianceError(
                "CryptoComplianceBinder: deprecation_engine must be a DeprecationEngine instance"
            )

        self._hndl_report = hndl_report
        self._deprecation_engine = deprecation_engine
        self._regulations = regulations or list(RegulationMapping)

    def report(
        self,
        *,
        now: Optional[datetime] = None,
    ) -> CryptoComplianceBindingReport:
        """
        Produce a deterministic CryptoComplianceBindingReport.

        Args:
            now: UTC datetime for evaluation. Defaults to datetime.now(timezone.utc).

        Returns:
            CryptoComplianceBindingReport with per-regulation findings.

        Raises:
            CryptoComplianceError: if now is not timezone-aware.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if now.tzinfo is None:
            raise CryptoComplianceError(
                "CryptoComplianceBinder.report: 'now' must be timezone-aware"
            )

        findings: list[CryptoComplianceFinding] = []
        finding_counter = 0

        # Generate findings from HNDL-exposed assets
        for result in self._hndl_report.exposed_assets():
            for regulation in self._regulations:
                finding_counter += 1
                findings.append(
                    CryptoComplianceFinding(
                        finding_id=f"CRYPTO-COMPLIANCE-{finding_counter:04d}",
                        asset_id=result.asset_id,
                        algorithm_id=result.algorithm_id,
                        regulation=regulation,
                        status=CryptoComplianceStatus.NON_COMPLIANT,
                        article_reference=self._get_article_for_hnndl(regulation),
                        finding_summary=(
                            f"HNDL-exposed asset: {result.risk_summary}"
                        ),
                        risk_level="high",
                        evaluated_at=now,
                    )
                )

        # Generate findings from deprecated/forbidden algorithms
        timeline_entries = self._deprecation_engine.timeline_report(now=now)
        for entry in timeline_entries:
            phase = AlgorithmPhase(entry["current_phase"])

            if phase in (AlgorithmPhase.DEPRECATED, AlgorithmPhase.FORBIDDEN):
                for regulation in self._regulations:
                    finding_counter += 1
                    status = (
                        CryptoComplianceStatus.NON_COMPLIANT
                        if phase == AlgorithmPhase.FORBIDDEN
                        else CryptoComplianceStatus.AT_RISK
                    )
                    risk_level = "high" if phase == AlgorithmPhase.FORBIDDEN else "medium"

                    findings.append(
                        CryptoComplianceFinding(
                            finding_id=f"CRYPTO-COMPLIANCE-{finding_counter:04d}",
                            asset_id=None,
                            algorithm_id=entry["algorithm_id"],
                            regulation=regulation,
                            status=status,
                            article_reference=self._get_article_for_deprecation(
                                regulation, phase
                            ),
                            finding_summary=(
                                f"Algorithm {entry['display_name']} is {phase.value}: "
                                f"sunset={entry['sunset_date']}, "
                                f"deadline={entry['hard_deadline']}"
                            ),
                            risk_level=risk_level,
                            evaluated_at=now,
                        )
                    )

        # Calculate per-regulation status
        per_regulation_status: dict[RegulationMapping, CryptoComplianceStatus] = {}
        for regulation in self._regulations:
            reg_findings = [f for f in findings if f.regulation == regulation]
            per_regulation_status[regulation] = self._calculate_regulation_status(
                reg_findings
            )

        # Calculate overall status (worst-case across all regulations)
        overall_status = self._calculate_overall_status(per_regulation_status)

        # Count aggregates
        non_compliant_count = sum(
            1 for f in findings if f.status == CryptoComplianceStatus.NON_COMPLIANT
        )
        at_risk_count = sum(
            1 for f in findings if f.status == CryptoComplianceStatus.AT_RISK
        )
        hnndl_exposed_count = sum(
            1 for f in findings if "HNDL" in f.finding_summary
        )
        forbidden_algo_count = sum(
            1 for f in findings if "FORBIDDEN" in f.finding_summary.upper()
        )
        deprecated_algo_count = sum(
            1 for f in findings if "DEPRECATED" in f.finding_summary.upper()
        )

        return CryptoComplianceBindingReport(
            reported_at=now,
            overall_status=overall_status,
            per_regulation_status=per_regulation_status,
            total_findings=len(findings),
            non_compliant_count=non_compliant_count,
            at_risk_count=at_risk_count,
            hnndl_exposed_count=hnndl_exposed_count,
            forbidden_algo_count=forbidden_algo_count,
            deprecated_algo_count=deprecated_algo_count,
            findings=findings,
        )

    @staticmethod
    def _get_article_for_hnndl(regulation: RegulationMapping) -> str:
        """Return the primary regulatory article for HNDL exposure."""
        mapping = {
            RegulationMapping.DORA: "Art. 16(1)",
            RegulationMapping.NIS2: "Art. 21(2)",
            RegulationMapping.GDPR: "Art. 32(1)(a)",
            RegulationMapping.PCI_DSS: "Req. 3.4",
        }
        return mapping.get(regulation, "Unknown")

    @staticmethod
    def _get_article_for_deprecation(
        regulation: RegulationMapping,
        phase: AlgorithmPhase,
    ) -> str:
        """Return the primary regulatory article for algorithm deprecation."""
        if phase == AlgorithmPhase.FORBIDDEN:
            mapping = {
                RegulationMapping.DORA: "Art. 16(5)",
                RegulationMapping.NIS2: "Art. 21(5)",
                RegulationMapping.GDPR: "Art. 33",
                RegulationMapping.PCI_DSS: "Req. 3.6.8",
            }
        else:  # DEPRECATED
            mapping = {
                RegulationMapping.DORA: "Art. 16(3)",
                RegulationMapping.NIS2: "Art. 21(4)",
                RegulationMapping.GDPR: "Art. 32(1)(b)",
                RegulationMapping.PCI_DSS: "Req. 3.4.1",
            }
        return mapping.get(regulation, "Unknown")

    @staticmethod
    def _calculate_regulation_status(
        findings: list[CryptoComplianceFinding],
    ) -> CryptoComplianceStatus:
        """Calculate overall status for a single regulation."""
        if not findings:
            return CryptoComplianceStatus.READY

        has_non_compliant = any(
            f.status == CryptoComplianceStatus.NON_COMPLIANT for f in findings
        )
        has_at_risk = any(
            f.status == CryptoComplianceStatus.AT_RISK for f in findings
        )

        if has_non_compliant:
            return CryptoComplianceStatus.NON_COMPLIANT
        if has_at_risk:
            return CryptoComplianceStatus.AT_RISK
        return CryptoComplianceStatus.READY

    @staticmethod
    def _calculate_overall_status(
        per_regulation_status: dict[RegulationMapping, CryptoComplianceStatus],
    ) -> CryptoComplianceStatus:
        """Calculate worst-case overall status across all regulations."""
        if not per_regulation_status:
            return CryptoComplianceStatus.UNKNOWN

        status_priority = [
            CryptoComplianceStatus.NON_COMPLIANT,
            CryptoComplianceStatus.AT_RISK,
            CryptoComplianceStatus.READY,
        ]

        for status in status_priority:
            if status in per_regulation_status.values():
                return status

        return CryptoComplianceStatus.UNKNOWN
