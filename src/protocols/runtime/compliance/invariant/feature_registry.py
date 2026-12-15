"""
WQ-UNI-217 — Feature Registry
=============================
Registry entries for OBEXGATE features that require minimum tier levels.

Per WQ-UNI-217 architect design note §5.2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .tier_enforcement import FeatureFlag, SubscriptionLevel


# ---------------------------------------------------------------------------
# FeatureRegistryEntry — §5.2 of architect design
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FeatureRegistryEntry:
    """
    Registry entry declaring a feature's tier requirements per WQ-UNI-217 §5.2.

    Fields:
        feature_id:      unique feature identifier
        required_level:  minimum subscription level required
        required_flags:  additional required feature flags (may be empty)
        description:     human-readable description
    """
    feature_id: str
    required_level: SubscriptionLevel
    required_flags: tuple[FeatureFlag, ...] = field(default_factory=tuple)
    description: str = ""


# ---------------------------------------------------------------------------
# FeatureRegistry — registry mapping and lookup
# ---------------------------------------------------------------------------

class FeatureRegistry:
    """
    Registry mapping feature_id -> FeatureRegistryEntry with tier requirements.

    This is the single source of truth for feature tier requirements.
    Used by admission_tier_gate to evaluate tier access per WQ-UNI-217 §5.3.
    """

    def __init__(self) -> None:
        self._entries: dict[str, FeatureRegistryEntry] = {}

    def register(self, entry: FeatureRegistryEntry) -> None:
        """Register a feature with its tier requirements."""
        self._entries[entry.feature_id] = entry

    def get(self, feature_id: str) -> Optional[FeatureRegistryEntry]:
        """Get a feature's registry entry, or None if not registered."""
        return self._entries.get(feature_id)

    def get_required_level(self, feature_id: str) -> SubscriptionLevel:
        """
        Get the required subscription level for a feature.

        Returns SubscriptionLevel.ENTERPRISE as a conservative default for
        unknown features (fail-closed).
        """
        entry = self._entries.get(feature_id)
        if entry is None:
            # Unknown feature — default to highest tier (fail-closed)
            return SubscriptionLevel.ENTERPRISE
        return entry.required_level

    def get_required_flags(self, feature_id: str) -> tuple[FeatureFlag, ...]:
        """Get the required feature flags for a feature."""
        entry = self._entries.get(feature_id)
        if entry is None:
            return tuple()
        return entry.required_flags

    def is_registered(self, feature_id: str) -> bool:
        """Check if a feature is registered."""
        return feature_id in self._entries

    def all_features(self) -> list[str]:
        """Return list of all registered feature IDs."""
        return list(self._entries.keys())

    def as_dict(self) -> dict[str, FeatureRegistryEntry]:
        """Return the registry as a plain dict (for evaluate_tier_access)."""
        return dict(self._entries)


# ---------------------------------------------------------------------------
# Default feature registry instance (singleton for runtime use)
# ---------------------------------------------------------------------------

_default_registry: Optional[FeatureRegistry] = None


def get_default_registry() -> FeatureRegistry:
    """Get the singleton default feature registry."""
    global _default_registry
    if _default_registry is None:
        _default_registry = _create_default_registry()
    return _default_registry


def _create_default_registry() -> FeatureRegistry:
    """
    Create the default feature registry with OBEXGATE feature entries.

    Registers the example features from WQ-UNI-217 §5.2:
        - advanced_analytics: PROFESSIONAL tier
        - audit_export: ENTERPRISE tier
    """
    registry = FeatureRegistry()

    # Advanced analytics dashboard — PROFESSIONAL and above
    registry.register(FeatureRegistryEntry(
        feature_id="advanced_analytics",
        required_level=SubscriptionLevel.PROFESSIONAL,
        required_flags=(FeatureFlag.ADVANCED_ANALYTICS,),
        description="Advanced analytics dashboard for PROFESSIONAL and above",
    ))

    # Full audit export — ENTERPRISE only
    registry.register(FeatureRegistryEntry(
        feature_id="audit_export",
        required_level=SubscriptionLevel.ENTERPRISE,
        required_flags=(FeatureFlag.AUDIT_EXPORT,),
        description="Full audit export for ENTERPRISE only",
    ))

    # Custom branding — PROFESSIONAL and above
    registry.register(FeatureRegistryEntry(
        feature_id="custom_branding",
        required_level=SubscriptionLevel.PROFESSIONAL,
        required_flags=(FeatureFlag.CUSTOM_BRANDING,),
        description="Custom branding for PROFESSIONAL and above",
    ))

    # API access — STARTER and above
    registry.register(FeatureRegistryEntry(
        feature_id="api_access",
        required_level=SubscriptionLevel.STARTER,
        required_flags=(FeatureFlag.API_ACCESS,),
        description="API access for STARTER and above",
    ))

    # Priority support — PROFESSIONAL and above
    registry.register(FeatureRegistryEntry(
        feature_id="priority_support",
        required_level=SubscriptionLevel.PROFESSIONAL,
        required_flags=(FeatureFlag.PRIORITY_SUPPORT,),
        description="Priority support for PROFESSIONAL and above",
    ))

    # Unlimited projects — ENTERPRISE only
    registry.register(FeatureRegistryEntry(
        feature_id="unlimited_projects",
        required_level=SubscriptionLevel.ENTERPRISE,
        required_flags=(FeatureFlag.UNLIMITED_PROJECTS,),
        description="Unlimited projects for ENTERPRISE only",
    ))

    # Team management — PROFESSIONAL and above
    registry.register(FeatureRegistryEntry(
        feature_id="team_management",
        required_level=SubscriptionLevel.PROFESSIONAL,
        required_flags=(FeatureFlag.TEAM_MANAGEMENT,),
        description="Team management for PROFESSIONAL and above",
    ))

    # LGPD toolkit — STARTER and above
    registry.register(FeatureRegistryEntry(
        feature_id="lgpd_toolkit",
        required_level=SubscriptionLevel.STARTER,
        required_flags=(FeatureFlag.LGPD_TOOLKIT,),
        description="LGPD compliance toolkit for STARTER and above",
    ))

    # EU AI Act compliance — ENTERPRISE only
    registry.register(FeatureRegistryEntry(
        feature_id="eu_ai_act_compliance",
        required_level=SubscriptionLevel.ENTERPRISE,
        required_flags=(FeatureFlag.EU_AI_ACT_COMPLIANCE,),
        description="EU AI Act compliance tools for ENTERPRISE only",
    ))

    # Multi-tenant isolation — ENTERPRISE only
    registry.register(FeatureRegistryEntry(
        feature_id="multi_tenant_isolation",
        required_level=SubscriptionLevel.ENTERPRISE,
        required_flags=(FeatureFlag.MULTI_TENANT_ISOLATION,),
        description="Multi-tenant isolation for ENTERPRISE only",
    ))

    return registry