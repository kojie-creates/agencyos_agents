"""continuity.drift — facade re-export of the drift family (REQ-3419-001..006).

Namespace strategy: this package exposes the five drift surfaces as
**submodules**, not as a flattened symbol namespace. Source modules
collide on common names (``Severity`` in both ``incentive_guardrail``
and ``context_fidelity``; multiple detector class names in
``drift_sentinel``), so flattening would force ad-hoc renames and
break "re-export, no rename" discipline (WQ-UNI-3429).

Submodule map
-------------
- ``vocabulary``           — runtime.claims.vocab_drift (WQ-UNI-3351)
- ``public_claim``         — runtime.claims.drift_monitor + runtime.claims.store (WQ-UNI-3352)
- ``sentinel``             — runtime.governance.drift_sentinel (WQ-UNI-3365)
- ``metrics_guardrail``    — runtime.governance.incentive_guardrail (WQ-UNI-3371)
- ``context_compression``  — runtime.governance.context_fidelity (WQ-UNI-3373)

Source packages are not modified. This package adds no detector
behavior; it only re-exports symbols.
"""
from __future__ import annotations

from src.protocols.runtime.continuity.drift import (  # noqa: F401
    context_compression,
    metrics_guardrail,
    public_claim,
    sentinel,
    vocabulary,
)

__all__ = [
    "vocabulary",
    "public_claim",
    "sentinel",
    "metrics_guardrail",
    "context_compression",
]
