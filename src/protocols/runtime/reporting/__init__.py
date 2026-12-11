"""
Scheduled Compliance Reporting — WQ-UNI-222
===========================================
Governed artifact — do not modify without architectural review.

Public exports:
  ReportType, ReportCadence, ReportDeliveryConfig, ReportMetadata
  TenantReportScope, RedactionMetadata, DeliveryMechanism, CadenceType
  CompliancePostureScheduledReport, ViolationSummaryScheduledReport
  ExceptionActivityScheduledReport, OwnershipCoverageScheduledReport
  ScheduledReportSubscription
  ReportScheduler, ReportAggregator, RedactionPipeline
  DeliveryDispatcher, ReportEventEmitter
  load_scheduled_report_registry, save_scheduled_report_registry
"""

from src.protocols.runtime.reporting.schemas import (
    ReportType,
    CadenceType,
    ReportCadence,
    ReportDeliveryConfig,
    DeliveryMechanism,
    ReportMetadata,
    TenantReportScope,
    RedactionMetadata,
    TopViolation,
    RuleViolation,
    DataIntegrity,
    CompliancePostureScheduledReport,
    ViolationDetail,
    RepeatViolation,
    ViolationSummaryScheduledReport,
    FlaggedViolation,
    RepeatAuthorizer,
    ExceptionActivityScheduledReport,
    OwnedControl,
    UnmanagedControl,
    ExceptionCoverage,
    OwnershipCoverageScheduledReport,
    ScheduledReportSubscription,
)
from src.protocols.runtime.reporting.scheduler import (
    ReportScheduler,
    load_scheduled_report_registry,
    save_scheduled_report_registry,
    RegistryLoadError,
    SchedulerError,
)
from src.protocols.runtime.reporting.aggregator import ReportAggregator
from src.protocols.runtime.reporting.redaction_pipeline import RedactionPipeline
from src.protocols.runtime.reporting.delivery_dispatcher import (
    DeliveryDispatcher,
    DeliveryError,
    ApiPullStorageError,
)
from src.protocols.runtime.reporting.event_emitter import (
    ReportEventEmitter,
    ExecutiveSummaryEventEmitter,
)
from src.protocols.runtime.reporting.cadence import should_fire_now, get_window
from src.protocols.runtime.reporting.executive_summary import (
    ExecutiveSummaryReport,
    TopViolation as ExecutiveTopViolation,
    ExecutiveSummaryGenerator,
    ExecutiveSummaryHTMLRenderer,
    ExecutiveSummaryPDFRenderer,
    ExecutiveSummaryError,
    ExecutiveSummaryGenerationError,
    ExecutiveSummaryNoDataError,
    ExecutiveSummaryRedactionError,
    ExecutiveSummaryRenderError,
    ExecutiveSummaryDeliveryError,
    compute_content_hash,
)
from src.protocols.runtime.reporting.executive_summary_scheduler import (
    ExecutiveSummaryScheduler,
    ExecutiveSummarySubscription,
    load_executive_summary_registry,
)

# Phase 2 — FRIA report builder
from src.protocols.runtime.reporting.fria_report_builder import (
    FriaReportBuilder,
    FriaReportConfig,
)

# Phase 3A — SOC 2 Section III report builder
from src.protocols.runtime.reporting.section3_report_generator import (
    Section3ReportBuilder,
    Section3ReportConfig,
)

# Phase 3C — VPAT/ACR report builder
from src.protocols.runtime.reporting.acr_report_generator import (
    AcrReportBuilder,
    AcrReportConfig,
)

# Phase 1 — Shared chrome and bucket template architecture
from src.protocols.runtime.reporting.shared_chrome import (
    ChromePalette,
    ChromeTypography,
    ChromeConfig,
    CoverSheet,
    ReportMetadata as ChromeReportMetadata,
    ReportSection,
    SharedChromeRenderer,
    ChromeGenerationResult,
)
from src.protocols.runtime.reporting.bucket_registry import (
    Bucket1Matrix,
    Bucket2Assessment,
    Bucket3FixedFormat,
    AssessmentSection,
    AssessmentQuestion,
    FixedSection,
    BucketRegistry,
    default_registry,
)

__all__ = [
    # Enums
    "ReportType",
    "CadenceType",
    "DeliveryMechanism",
    # Schemas
    "ReportCadence",
    "ReportDeliveryConfig",
    "ReportMetadata",
    "TenantReportScope",
    "RedactionMetadata",
    "TopViolation",
    "RuleViolation",
    "DataIntegrity",
    "CompliancePostureScheduledReport",
    "ViolationDetail",
    "RepeatViolation",
    "ViolationSummaryScheduledReport",
    "FlaggedViolation",
    "RepeatAuthorizer",
    "ExceptionActivityScheduledReport",
    "OwnedControl",
    "UnmanagedControl",
    "ExceptionCoverage",
    "OwnershipCoverageScheduledReport",
    "ScheduledReportSubscription",
    # Core
    "ReportScheduler",
    "ReportAggregator",
    "RedactionPipeline",
    "DeliveryDispatcher",
    "ReportEventEmitter",
    "ExecutiveSummaryEventEmitter",
    # Registry
    "load_scheduled_report_registry",
    "save_scheduled_report_registry",
    # Helpers
    "should_fire_now",
    "get_window",
    # Errors
    "SchedulerError",
    "RegistryLoadError",
    "DeliveryError",
    "ApiPullStorageError",
    # WQ-UNI-224 Executive Summary
    "ExecutiveSummaryReport",
    "ExecutiveTopViolation",
    "ExecutiveSummaryGenerator",
    "ExecutiveSummaryHTMLRenderer",
    "ExecutiveSummaryPDFRenderer",
    "ExecutiveSummaryError",
    "ExecutiveSummaryGenerationError",
    "ExecutiveSummaryNoDataError",
    "ExecutiveSummaryRedactionError",
    "ExecutiveSummaryRenderError",
    "ExecutiveSummaryDeliveryError",
    "compute_content_hash",
    "ExecutiveSummaryScheduler",
    "ExecutiveSummarySubscription",
    "load_executive_summary_registry",
    # Phase 1 — Shared chrome + bucket templates
    "ChromePalette",
    "ChromeTypography",
    "ChromeConfig",
    "CoverSheet",
    "ChromeReportMetadata",
    "ReportSection",
    "SharedChromeRenderer",
    "ChromeGenerationResult",
    "Bucket1Matrix",
    "Bucket2Assessment",
    "Bucket3FixedFormat",
    "AssessmentSection",
    "AssessmentQuestion",
    "FixedSection",
    "BucketRegistry",
    "default_registry",
    # Phase 2 — FRIA report builder
    "FriaReportBuilder",
    "FriaReportConfig",
    # Phase 3A — SOC 2 Section III
    "Section3ReportBuilder",
    "Section3ReportConfig",
    # Phase 3C — VPAT/ACR
    "AcrReportBuilder",
    "AcrReportConfig",
]
