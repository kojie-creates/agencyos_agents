"""
InnerLight Onboarding Module.

Provides onboarding, gate, training, and workflow management components
for controlled system admission and user progression.
"""

from __future__ import annotations

__all__ = [
    "AccessTier",
    "TierEntitlement",
    "TierAccessEngine",
    "EscalationSeverity",
    "EscalationTrigger",
    "HumanEscalationEngine",
    "GapSeverity",
    "GapCluster",
    "GapClusteringEngine",
    "SessionSnapshot",
    "EVFSessionPersistenceEngine",
    "SessionPersistenceStore",
    "EscalationEvent",
    "SupportEscalationEngine",
    "SupportUsageRecord",
    "SupportUsageTracker",
    "SupportUsageStore",
    "UsageThreshold",
    "UsageThresholdResult",
    "ThresholdViolationKind",
]

from runtime.onboarding.tier_access import (
    AccessTier,
    TierEntitlement,
    TierAccessEngine,
)

from runtime.onboarding.escalation_trigger import (
    EscalationSeverity,
    EscalationTrigger,
    HumanEscalationEngine,
)

from runtime.onboarding.gap_clustering import (
    GapClusteringEngine,
    GapCluster,
    GapSeverity,
)

from runtime.onboarding.session_persistence import (
    EVFSessionPersistenceEngine,
    SessionPersistenceStore,
    SessionSnapshot,
)

from runtime.onboarding.support_escalation import (
    EscalationEvent,
    SupportEscalationEngine,
)

from runtime.onboarding.support_usage import (
    SupportUsageRecord,
    SupportUsageTracker,
    SupportUsageStore,
    UsageThreshold,
    UsageThresholdResult,
    ThresholdViolationKind,
)
