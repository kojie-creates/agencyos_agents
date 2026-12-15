"""Dynamic-framework → gate tier bridge (WQ-ARCH-06).

Bridges stored DynamicFramework articles into the gate's tier-resolution path.
The dynamic-framework STORE already exists; this module is the loader + the
registry-resolver SEAM callback so a dynamic article's severity resolves to a
CriticalityTier the gate consumes via get_tier.

Mapping (PS-confirmed, full T1/T2/T3 range):
    severity "high"   -> CriticalityTier.T1   (non-exceptionable hard-block)
    severity "medium" -> CriticalityTier.T2
    severity "low"    -> CriticalityTier.T3
    unrecognized      -> CriticalityTier.T2   (safe default — never dropped)

control_id derivation (deterministic, auditable):
    DYN:{framework_id}:{article_ref}

Independence (REQ-ARCH06-005): the registry/gate never import the store. This
module loads from the store and *registers itself* as the registry's dynamic
resolver (callback discipline, mirror WQ-ARCH-01/02).
"""
from __future__ import annotations

from typing import Optional

from src.protocols.runtime.compliance.dynamic_frameworks.factory import get_framework_store
from src.protocols.runtime.compliance.dynamic_frameworks.interfaces import DynamicArticle
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    register_dynamic_resolver,
)

# Default tier for an unrecognized severity string. Never drop silently.
_DEFAULT_TIER: CriticalityTier = CriticalityTier.T2

_SEVERITY_TO_TIER: dict[str, CriticalityTier] = {
    "high": CriticalityTier.T1,
    "medium": CriticalityTier.T2,
    "low": CriticalityTier.T3,
}

# control_id namespace prefix for dynamic-origin controls (auditability).
DYNAMIC_CONTROL_PREFIX = "DYN"


def derive_control_id(framework_id: str, article_ref: str) -> str:
    """Return the deterministic control_id for a dynamic article."""
    return f"{DYNAMIC_CONTROL_PREFIX}:{framework_id}:{article_ref}"


def severity_to_tier(severity: str) -> CriticalityTier:
    """Map a free-text severity string to a CriticalityTier.

    high->T1, medium->T2, low->T3; anything else -> safe default (T2).
    Comparison is case-insensitive and whitespace-trimmed.
    """
    key = (severity or "").strip().lower()
    return _SEVERITY_TO_TIER.get(key, _DEFAULT_TIER)


def severity_to_tier_capped(severity: str, *, t1_approved: bool) -> CriticalityTier:
    """Map severity to a tier, CAPPING an un-approved "high" to T2 (WQ-ARCH-08).

    Resolve-time defense in depth: a "high"-severity article that was NOT minted
    by an elevated-scope caller (``t1_approved`` False) cannot become a T1
    non-exceptionable hard-block. It is capped to T2 (exception-eligible) until
    re-approved. medium/low are unaffected by the flag.
    """
    tier = severity_to_tier(severity)
    if tier is CriticalityTier.T1 and not t1_approved:
        return CriticalityTier.T2
    return tier


def article_to_tier_entry(article: DynamicArticle) -> tuple[str, CriticalityTier, bool]:
    """Map a DynamicArticle to a resolvable (control_id, tier, exception_eligible).

    A "high"-severity article without the ``t1_approved`` authority marker is
    capped to T2 (WQ-ARCH-08). exception_eligible is derived from the resolved
    tier: T1 -> False, else True (consistent with the static registry).
    """
    control_id = derive_control_id(article.framework_id, article.article_ref)
    tier = severity_to_tier_capped(article.severity, t1_approved=article.t1_approved)
    exception_eligible = tier is not CriticalityTier.T1
    return control_id, tier, exception_eligible


def build_tier_index(org_id: Optional[str] = None) -> dict[str, CriticalityTier]:
    """Walk the store frameworks -> articles, building control_id -> tier.

    Loads from get_framework_store(org_id) -> list_frameworks -> get_articles.
    """
    store = get_framework_store(org_id)
    index: dict[str, CriticalityTier] = {}
    for framework in store.list_frameworks(org_id):
        for article in store.get_articles(org_id, framework.framework_id):
            control_id, tier, _ = article_to_tier_entry(article)
            index[control_id] = tier
    return index


def make_resolver(org_id: Optional[str] = None):
    """Return a resolver callable that resolves a control_id to its tier.

    The returned callable matches the registry's DynamicTierResolver contract:
    Callable[[str], Optional[CriticalityTier]] — returns the tier on a hit, or
    None on a miss (so get_tier falls through to KeyError, fail-closed).

    The store is walked on each call so newly-created dynamic articles are
    visible without re-registration.
    """
    def _resolver(control_id: str) -> Optional[CriticalityTier]:
        if not control_id.startswith(f"{DYNAMIC_CONTROL_PREFIX}:"):
            return None
        index = build_tier_index(org_id)
        return index.get(control_id)

    return _resolver


def install_dynamic_resolver(org_id: Optional[str] = None) -> None:
    """Register the dynamic resolver with the criticality registry seam."""
    register_dynamic_resolver(make_resolver(org_id))
