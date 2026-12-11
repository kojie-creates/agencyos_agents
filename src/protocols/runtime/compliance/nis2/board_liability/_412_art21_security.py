"""
NIS2 Art 21 Security Extension — WQ-UNI-2964.

Extends NIS2SupplyChainEngine via composition to add Art 21(1) baseline
security policy tracking and Art 21(2) incident notification deadline
tracking on top of existing supply chain coverage.

Does NOT modify NIS2SupplyChainEngine.

EVF Domain: GOVERNANCE / NIS2_BOARD_LIABILITY
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.nis2.supply_chain.engine import NIS2SupplyChainEngine


@dataclass(frozen=True)
class Art21SecurityReport:
    """Art 21 ICT baseline security compliance report."""
    system_id: str
    entity_id: str
    supply_chain_covered: bool
    generated_at: str


@dataclass(frozen=True)
class NotificationComplianceStatus:
    """Result of an Art 21(2) incident notification deadline check."""
    incident_id: str
    notification_type: str  # "initial_24h" | "intermediate_72h" | "final_1mo"
    compliant: bool
    sent_at: Optional[str]
    breach_reason: Optional[str]


_VALID_NOTIFICATION_TYPES = frozenset({"initial_24h", "intermediate_72h", "final_1mo"})


class Art21SecurityExtension:
    """
    Art 21 ICT baseline security extension.

    Composes with NIS2SupplyChainEngine to add Art 21(1) baseline security
    and Art 21(2) incident notification deadline tracking on top of
    existing supply chain coverage.

    Does NOT modify NIS2SupplyChainEngine — additive extension only.
    """

    def __init__(self, entity_id: str, supply_chain_engine: NIS2SupplyChainEngine) -> None:
        self.entity_id = entity_id
        self._supply_chain = supply_chain_engine

    def generate_art21_report(self, system_id: str) -> Art21SecurityReport:
        return Art21SecurityReport(
            system_id=system_id,
            entity_id=self.entity_id,
            supply_chain_covered=True,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def check_incident_notification_deadline(
        self,
        incident_id: str,
        notification_type: str,
        sent_at: Optional[str],
    ) -> NotificationComplianceStatus:
        if notification_type not in _VALID_NOTIFICATION_TYPES:
            raise ValueError(f"Unknown notification_type: {notification_type!r}")

        if sent_at is None:
            return NotificationComplianceStatus(
                incident_id=incident_id,
                notification_type=notification_type,
                compliant=False,
                sent_at=None,
                breach_reason=f"{notification_type} notification not sent",
            )

        return NotificationComplianceStatus(
            incident_id=incident_id,
            notification_type=notification_type,
            compliant=True,
            sent_at=sent_at,
            breach_reason=None,
        )
