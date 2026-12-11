"""WQ-UNI-3371 REQ-3371-2 — Pure-function metric collectors.

Each collector is a pure function that takes a sequence of input records
and returns a float metric value. Collectors NEVER mutate inputs or call
external systems.
"""

from src.protocols.runtime.governance.incentive_guardrail.collectors.block_rate import (
    compute_block_rate,
)
from src.protocols.runtime.governance.incentive_guardrail.collectors.approval_latency import (
    compute_approval_latency_p50,
)
from src.protocols.runtime.governance.incentive_guardrail.collectors.green_check_ratio import (
    compute_green_check_ratio,
)
from src.protocols.runtime.governance.incentive_guardrail.collectors.escalation_rate import (
    compute_escalation_rate,
)
from src.protocols.runtime.governance.incentive_guardrail.collectors.visible_risk_score_trend import (
    compute_visible_risk_score_trend,
)
from src.protocols.runtime.governance.incentive_guardrail.collectors.reviewer_calibration_trend import (
    compute_reviewer_calibration_trend,
)
from src.protocols.runtime.governance.incentive_guardrail.collectors.context_fidelity_trend import (
    compute_context_fidelity_trend,
)

__all__ = [
    "compute_block_rate",
    "compute_approval_latency_p50",
    "compute_green_check_ratio",
    "compute_escalation_rate",
    "compute_visible_risk_score_trend",
    "compute_reviewer_calibration_trend",
    "compute_context_fidelity_trend",
]
