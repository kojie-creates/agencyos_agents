#!/usr/bin/env python3
"""
Data Governance & Retention Service - Missing Pillar 3 (from Gemma-4-E4B review)

Implements Time-to-Live (TTL) at the data layer for both ledgers:
- authority_decisions (WHY)
- audit_events (WHAT)

Records WHY data is retained and which compliance mandate dictates its
lifespan. A Data Expiration Service runs periodic cleanups per retention
policy. Legal retention VALUES must be set by a human compliance officer;
the code implements only the mechanism.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any


@dataclass(frozen=True)
class RetentionPolicy:
    """Retention policy for a ledger: why retained + mandated lifespan."""
    policy_id: str
    ledger: str  # "authority_decisions" or "audit_events"
    compliance_mandate: str  # e.g., "GDPR", "CCPA", "internal-audit"
    retention_days: int      # HUMAN-SET value (mechanism only, no legal defaults)
    anonymization_required: bool = False


@dataclass(frozen=True)
class ExpirationResult:
    """Result of a retention cleanup run."""
    purged_count: int
    ledger: str
    policy_id: str


class DataExpirationService:
    """
    Periodic cleanup based on retention policies.

    Far more complex than letting records expire from an index: each record
    carries a retention rationale + mandate, and cleanup is policy-driven.
    """

    def __init__(self, db_gateway: Any = None,
                 policies: Optional[List[RetentionPolicy]] = None):
        self.db_gateway = db_gateway
        self._policies: Dict[str, RetentionPolicy] = {}
        if policies:
            for p in policies:
                self._policies[p.policy_id] = p

    def register_policy(self, policy: RetentionPolicy) -> str:
        """Compliance officer (human) registers a retention policy."""
        self._policies[policy.policy_id] = policy
        if self.db_gateway:
            try:
                self.db_gateway.execute(
                    "INSERT INTO retention_policies "
                    "(ledger, compliance_mandate, retention_days, anonymization_required) "
                    "VALUES ($1,$2,$3,$4)",
                    policy.ledger, policy.compliance_mandate,
                    policy.retention_days, policy.anonymization_required)
            except Exception as e:
                print(f"Failed to store retention policy in DB: {e}")
        return policy.policy_id

    def purge_expired(self, ledger: str, records: List[Dict[str, Any]],
                      policy_id: Optional[str] = None) -> ExpirationResult:
        """
        Purge records older than the policy's retention window.

        Args:
            ledger: which ledger to clean
            records: list of record dicts with 'created_at' ISO timestamps
            policy_id: optional explicit policy (default: policy for ledger)

        Returns:
            ExpirationResult with purged count
        """
        now = datetime.now(timezone.utc)
        # Find policy for this ledger
        policy = None
        if policy_id:
            policy = self._policies.get(policy_id)
        else:
            for p in self._policies.values():
                if p.ledger == ledger:
                    policy = p
                    break

        if policy is None:
            raise ValueError(f"No retention policy registered for ledger {ledger}")

        cutoff = now - timedelta(days=policy.retention_days)
        purged = 0
        for rec in records:
            ts = datetime.fromisoformat(rec.get("created_at", ""))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts < cutoff:
                purged += 1
                if self.db_gateway:
                    try:
                        self.db_gateway.execute(
                            f"DELETE FROM {ledger} WHERE created_at < $1",
                            cutoff.isoformat())
                    except Exception as e:
                        print(f"Failed to purge record in DB: {e}")
        return ExpirationResult(purged_count=purged, ledger=ledger, policy_id=policy.policy_id)


if __name__ == "__main__":
    svc = DataExpirationService()
    # DEFAULTS WIRED IN (human-confirmed 2026-12-13):
    # GDPR ~7-year post-deactivation for authority_decisions, 365-day internal-audit
    # for audit_events; anonymization required on both.
    svc.register_policy(RetentionPolicy(policy_id="RP-001",
                                        ledger="authority_decisions",
                                        compliance_mandate="GDPR",
                                        retention_days=2555,  # ~7 years
                                        anonymization_required=True))
    svc.register_policy(RetentionPolicy(policy_id="RP-002",
                                        ledger="audit_events",
                                        compliance_mandate="internal-audit",
                                        retention_days=365,
                                        anonymization_required=True))

    old_records = [{"created_at": "2020-01-01T00:00:00Z"}, {"created_at": "2026-12-01T00:00:00Z"}]
    res = svc.purge_expired("authority_decisions", old_records, "RP-001")
    print(f"Purged {res.purged_count} expired records from {res.ledger} under {res.policy_id}")
