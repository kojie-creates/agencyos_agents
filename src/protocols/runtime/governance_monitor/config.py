from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class PlanTier(str, Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


TIER_FREQUENCY_SECONDS: dict = {
    PlanTier.FREE: 3600,
    PlanTier.PRO: 900,
    PlanTier.ENTERPRISE: 300,
}


@dataclass
class OrgMonitoringConfig:
    org_id: str
    plan_tier: PlanTier
    workflow_names: List[str]
    frequency_override_seconds: Optional[int] = None
    enabled: bool = True

    @property
    def poll_interval_seconds(self) -> int:
        if self.frequency_override_seconds is not None:
            return self.frequency_override_seconds
        return TIER_FREQUENCY_SECONDS[self.plan_tier]


@dataclass
class MonitoringConfig:
    orgs: List[OrgMonitoringConfig] = field(default_factory=list)

    def get_org(self, org_id: str) -> Optional[OrgMonitoringConfig]:
        for org in self.orgs:
            if org.org_id == org_id:
                return org
        return None

    def add_org(self, config: OrgMonitoringConfig) -> None:
        existing = self.get_org(config.org_id)
        if existing is not None:
            self.orgs.remove(existing)
        self.orgs.append(config)
