"""
feature_flags — WQ-356.

Feature flag system for controlled feature deployment.

Modules:
    schema     — Immutable data types: FeatureFlag, RolloutRule, FlagState.
    store      — In-memory flag store with per-org scoping and instant disable.
    evaluator  — Pure evaluation: evaluate(store, org_id, flag_key) -> bool.

Design constraints:
    - No cloud SDKs, no network I/O, no persistence.
    - Plain Python only; no third-party libraries.
    - Per-org scoping aligns with existing org_id model in runtime/deployment/.
    - Instant disable is synchronous and takes effect on the next evaluate call.
"""

from .schema import FlagState, RolloutRule, FeatureFlag
from .store import FeatureFlagStore
from .evaluator import evaluate

__all__ = [
    "FlagState",
    "RolloutRule",
    "FeatureFlag",
    "FeatureFlagStore",
    "evaluate",
]
