"""
WQ-UNI-186 — Escalation Config: Configurable Clustering Thresholds.

Provides configurable clustering thresholds for the escalation contract.
Values can be updated without code deployment (configuration file).

Governed artifact — do not modify without architectural review.

WQ-UNI-186 design reference: team/handoffs/WQ-UNI-186_architect_design.md §3
"""

from __future__ import annotations

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Clustering thresholds — configurable per WQ-UNI-186 §3.2
# ---------------------------------------------------------------------------

#: Default clustering window in days.
CLUSTER_WINDOW_DAYS: int = 30

#: Default T2 exception threshold — cluster detected when >= this many
#: exceptions for the same (control_id, subscriber_id) within the window.
T2_CLUSTER_THRESHOLD: int = 5

#: Default T3 exception threshold — cluster detected when >= this many
#: exceptions for the same (control_id, subscriber_id) within the window.
T3_CLUSTER_THRESHOLD: int = 10


@dataclass(frozen=True)
class EscalationConfig:
    """
    Frozen configuration for the escalation contract.

    Fields:
        cluster_window_days: Number of days in the clustering detection window.
        t2_threshold:        Exception count threshold for T2 controls.
        t3_threshold:        Exception count threshold for T3 controls.
    """
    cluster_window_days: int = CLUSTER_WINDOW_DAYS
    t2_threshold: int = T2_CLUSTER_THRESHOLD
    t3_threshold: int = T3_CLUSTER_THRESHOLD

    def get_threshold(self, tier: str) -> int:
        """
        Return the clustering threshold for the given tier.

        Args:
            tier: "T2" or "T3".

        Returns:
            The threshold for the given tier.

        Raises:
            ValueError: If tier is not "T2" or "T3".
        """
        if tier.lower() in ("t2", "2"):
            return self.t2_threshold
        elif tier.lower() in ("t3", "3"):
            return self.t3_threshold
        else:
            raise ValueError(
                f"Unknown tier {tier!r}; expected 'T2', 'T3', 't2', or 't3'"
            )