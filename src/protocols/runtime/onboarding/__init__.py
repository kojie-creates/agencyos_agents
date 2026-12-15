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

from src.protocols.runtime.onboarding.tier_access import (
    AccessTier,
    TierEntitlement,
    TierAccessEngine,
)

from src.protocols.runtime.onboarding.escalation_trigger import (
    EscalationSeverity,
    EscalationTrigger,
    HumanEscalationEngine,
)

from src.protocols.runtime.onboarding.gap_clustering import (
    GapClusteringEngine,
    GapCluster,
    GapSeverity,
)

from src.protocols.runtime.onboarding.session_persistence import (
    EVFSessionPersistenceEngine,
    SessionPersistenceStore,
    SessionSnapshot,
)

from src.protocols.runtime.onboarding.support_escalation import (
    EscalationEvent,
    SupportEscalationEngine,
)

from src.protocols.runtime.onboarding.support_usage import (
    SupportUsageRecord,
    SupportUsageTracker,
    SupportUsageStore,
    UsageThreshold,
    UsageThresholdResult,
    ThresholdViolationKind,
)
