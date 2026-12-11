# WQ-UNI-109
"""
WQ-UNI-109 — HITRUST CSF 09.ad Log Retention Policy Engine.

Implements the log retention enforcement engine for HITRUST CSF 09.ad
(Administrator and Operator Logs) compliance.

This engine builds on UCL-014 (Unified Control Layer) log infrastructure
and does NOT duplicate log storage or retention mechanisms. It provides
policy definition, enforcement, and reporting capabilities.

Key functions:
  - apply_retention(): Apply retention policy to a log type.
  - enforce_policy(): Validate and enforce retention compliance.
  - generate_retention_report(): Generate compliance audit report.

UCL-014 Integration:
  - References runtime.state.immutable_event_log as system of record.
  - Uses runtime.retention.policy_store for policy management.
  - Uses runtime.retention.deletion_engine for purge operations.

HITRUST CSF 09.ad Requirements:
  - Administrator logs: 1 year online, 3 years archived minimum.
  - Operator logs: 1 year online, 3 years archived minimum.
  - Security audit logs: 1 year online, 3 years archived minimum.

FINRA 17a-4 Alignment (for financial_audit log type):
  - Total retention: 6 years minimum.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Iterable, Optional

from src.protocols.runtime.compliance.log_retention.schema import (
    ComplianceFramework,
    LogRetentionPolicy,
    LogType,
    RetentionComplianceReport,
    RetentionPeriod,
    RetentionTier,
)

# Import control violation writer from WQ-UNI-007
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default retention policies (HITRUST CSF 09.ad + FINRA 17a-4)
# ---------------------------------------------------------------------------

# UCL-014 reference: runtime.state.immutable_event_log is the system of record
# for all governance, security, and audit logs.
_UCL_014_REFERENCE = "runtime.state.immutable_event_log (UCL-014)"

# HITRUST CSF 09.ad minimum retention periods
_HITRUST_ONLINE_MIN_YEARS = 1
_HITRUST_ARCHIVED_MIN_YEARS = 3

# FINRA 17a-4 minimum retention period
_FINRA_TOTAL_MIN_YEARS = 6


def _create_default_policies() -> list[LogRetentionPolicy]:
    """
    Create default retention policies aligned with HITRUST CSF 09.ad and FINRA 17a-4.

    Returns:
        List of LogRetentionPolicy instances covering all log types.
    """
    return [
        # Administrator Access Logs (HITRUST 09.ad)
        LogRetentionPolicy(
            policy_id="hitrust-admin-access",
            log_type=LogType.ADMINISTRATOR_ACCESS,
            online_retention=RetentionPeriod(
                duration_years=_HITRUST_ONLINE_MIN_YEARS,
                tier=RetentionTier.ONLINE,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ONLINE_MIN_YEARS} year online",
            ),
            archived_retention=RetentionPeriod(
                duration_years=_HITRUST_ARCHIVED_MIN_YEARS,
                tier=RetentionTier.ARCHIVED,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ARCHIVED_MIN_YEARS} years archived",
            ),
            compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
            ucl_014_reference=_UCL_014_REFERENCE,
            notes="Administrator login/logout/session events",
        ),
        # Administrator Action Logs (HITRUST 09.ad)
        LogRetentionPolicy(
            policy_id="hitrust-admin-action",
            log_type=LogType.ADMINISTRATOR_ACTION,
            online_retention=RetentionPeriod(
                duration_years=_HITRUST_ONLINE_MIN_YEARS,
                tier=RetentionTier.ONLINE,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ONLINE_MIN_YEARS} year online",
            ),
            archived_retention=RetentionPeriod(
                duration_years=_HITRUST_ARCHIVED_MIN_YEARS,
                tier=RetentionTier.ARCHIVED,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ARCHIVED_MIN_YEARS} years archived",
            ),
            compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
            ucl_014_reference=_UCL_014_REFERENCE,
            notes="Administrative configuration changes, policy updates",
        ),
        # Operator Access Logs (HITRUST 09.ad)
        LogRetentionPolicy(
            policy_id="hitrust-operator-access",
            log_type=LogType.OPERATOR_ACCESS,
            online_retention=RetentionPeriod(
                duration_years=_HITRUST_ONLINE_MIN_YEARS,
                tier=RetentionTier.ONLINE,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ONLINE_MIN_YEARS} year online",
            ),
            archived_retention=RetentionPeriod(
                duration_years=_HITRUST_ARCHIVED_MIN_YEARS,
                tier=RetentionTier.ARCHIVED,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ARCHIVED_MIN_YEARS} years archived",
            ),
            compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
            ucl_014_reference=_UCL_014_REFERENCE,
            notes="Operator login/logout/session events",
        ),
        # Operator Action Logs (HITRUST 09.ad)
        LogRetentionPolicy(
            policy_id="hitrust-operator-action",
            log_type=LogType.OPERATOR_ACTION,
            online_retention=RetentionPeriod(
                duration_years=_HITRUST_ONLINE_MIN_YEARS,
                tier=RetentionTier.ONLINE,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ONLINE_MIN_YEARS} year online",
            ),
            archived_retention=RetentionPeriod(
                duration_years=_HITRUST_ARCHIVED_MIN_YEARS,
                tier=RetentionTier.ARCHIVED,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ARCHIVED_MIN_YEARS} years archived",
            ),
            compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
            ucl_014_reference=_UCL_014_REFERENCE,
            notes="Operator-initiated actions, workflow executions",
        ),
        # Security Audit Logs (HITRUST 09.ad)
        LogRetentionPolicy(
            policy_id="hitrust-security-audit",
            log_type=LogType.SECURITY_AUDIT,
            online_retention=RetentionPeriod(
                duration_years=_HITRUST_ONLINE_MIN_YEARS,
                tier=RetentionTier.ONLINE,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ONLINE_MIN_YEARS} year online",
            ),
            archived_retention=RetentionPeriod(
                duration_years=_HITRUST_ARCHIVED_MIN_YEARS,
                tier=RetentionTier.ARCHIVED,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ARCHIVED_MIN_YEARS} years archived",
            ),
            compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
            ucl_014_reference=_UCL_014_REFERENCE,
            notes="Security-relevant events, authentication failures",
        ),
        # Governance Decision Logs (HITRUST 09.ad + UCL-014 binding)
        LogRetentionPolicy(
            policy_id="hitrust-governance-decision",
            log_type=LogType.GOVERNANCE_DECISION,
            online_retention=RetentionPeriod(
                duration_years=_HITRUST_ONLINE_MIN_YEARS,
                tier=RetentionTier.ONLINE,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ONLINE_MIN_YEARS} year online",
            ),
            archived_retention=RetentionPeriod(
                duration_years=_HITRUST_ARCHIVED_MIN_YEARS,
                tier=RetentionTier.ARCHIVED,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ARCHIVED_MIN_YEARS} years archived",
            ),
            compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
            ucl_014_reference=_UCL_014_REFERENCE,
            notes="Governance evaluation outcomes (UCL-014 binding invariant)",
        ),
        # System Event Logs (HITRUST 09.ad)
        LogRetentionPolicy(
            policy_id="hitrust-system-event",
            log_type=LogType.SYSTEM_EVENT,
            online_retention=RetentionPeriod(
                duration_years=_HITRUST_ONLINE_MIN_YEARS,
                tier=RetentionTier.ONLINE,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ONLINE_MIN_YEARS} year online",
            ),
            archived_retention=RetentionPeriod(
                duration_years=_HITRUST_ARCHIVED_MIN_YEARS,
                tier=RetentionTier.ARCHIVED,
                description=f"HITRUST 09.ad minimum: {_HITRUST_ARCHIVED_MIN_YEARS} years archived",
            ),
            compliance_framework=ComplianceFramework.HITRUST_CSF_09AD,
            ucl_014_reference=_UCL_014_REFERENCE,
            notes="Infrastructure events, health checks, alerts",
        ),
        # Financial Audit Logs (FINRA 17a-4 alignment)
        LogRetentionPolicy(
            policy_id="finra-financial-audit",
            log_type=LogType.FINANCIAL_AUDIT,
            online_retention=RetentionPeriod(
                duration_years=_FINRA_TOTAL_MIN_YEARS,
                tier=RetentionTier.ONLINE,
                description=f"FINRA 17a-4: {_FINRA_TOTAL_MIN_YEARS} years online (extended)",
            ),
            archived_retention=RetentionPeriod(
                duration_years=0,
                tier=RetentionTier.ARCHIVED,
                description="FINRA 17a-4: No separate archive (online retention satisfies total)",
            ),
            compliance_framework=ComplianceFramework.FINRA_17A4,
            ucl_014_reference=_UCL_014_REFERENCE,
            notes="Financial transaction logs; 6-year FINRA minimum",
        ),
    ]


# ---------------------------------------------------------------------------
# LogRetentionEngine
# ---------------------------------------------------------------------------

class LogRetentionEngine:
    """
    Engine for enforcing log retention policies per HITRUST CSF 09.ad.

    This engine provides:
      - Policy registration and lookup by log type.
      - Retention enforcement (validation against UCL-014 infrastructure).
      - Compliance report generation for audit purposes.

    UCL-014 Integration:
      - Does NOT duplicate log storage; references immutable_event_log.
      - Policies are enforced through UCL-014 retention mechanisms.
      - Audit reports reference UCL-014 as implementation mechanism.

    Usage:
        engine = LogRetentionEngine()
        policy = engine.get_policy(LogType.ADMINISTRATOR_ACCESS)
        report = engine.generate_retention_report()
    """

    def __init__(
        self,
        custom_policies: Optional[Iterable[LogRetentionPolicy]] = None,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        """
        Initialize the retention engine with default or custom policies.

        Args:
            custom_policies: Optional iterable of LogRetentionPolicy instances.
                             If provided, these policies are used instead of defaults.
            control_writer: Optional ControlViolationWriter for OBEXGATE integration (WQ-UNI-172).
            incident_engine: Optional IncidentResponseEngine for canonical V110 promotion.
        """
        self._policies: dict[LogType, LogRetentionPolicy] = {}
        self._control_writer = control_writer
        self._incident_engine: Optional[IncidentResponseEngine] = (
            incident_engine or (IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None)
        )
        policies = custom_policies if custom_policies is not None else _create_default_policies()
        for policy in policies:
            self._policies[policy.log_type] = policy

    def get_policy(self, log_type: LogType) -> Optional[LogRetentionPolicy]:
        """
        Retrieve the retention policy for a specific log type.

        Args:
            log_type: The LogType to look up.

        Returns:
            LogRetentionPolicy if registered, None otherwise.
        """
        return self._policies.get(log_type)

    def list_policies(self) -> list[LogRetentionPolicy]:
        """
        Return all registered retention policies.

        Returns:
            List of LogRetentionPolicy instances.
        """
        return list(self._policies.values())

    def apply_retention(
        self,
        log_type: LogType,
        event_ids: Iterable[str],
        operator: str,
    ) -> dict:
        """
        Apply retention policy to a batch of log events.

        This method tags events with their retention requirements based on
        the log type's policy. The actual retention enforcement is performed
        by UCL-014 infrastructure (immutable_event_log + retention engine).

        Args:
            log_type:    The LogType of events to apply retention to.
            event_ids:   Iterable of event IDs from immutable_event_log.
            operator:    Identity of the operator applying retention.

        Returns:
            Dict with keys:
                - "policy_id": str, the applied policy ID.
                - "event_count": int, number of events processed.
                - "online_until": str, ISO8601 date until which events stay online.
                - "archive_after": str, ISO8601 date after which events move to archive.
                - "ucl_014_reference": str, reference to implementation mechanism.

        Raises:
            ValueError: If no policy is registered for the log_type.
        """
        policy = self.get_policy(log_type)
        if policy is None:
            raise ValueError(f"No retention policy registered for log_type={log_type.value}")

        event_count = len(list(event_ids))
        now = datetime.now(timezone.utc)

        # Compute retention dates
        online_until = now.replace(year=now.year + policy.online_retention.duration_years)
        archive_after = online_until.replace(
            year=online_until.year + policy.archived_retention.duration_years
        )

        result = {
            "policy_id": policy.policy_id,
            "event_count": event_count,
            "online_until": online_until.isoformat(),
            "archive_after": archive_after.isoformat(),
            "ucl_014_reference": policy.ucl_014_reference,
            "operator": operator,
            "applied_at": now.isoformat(),
        }

        logger.info(
            "LogRetentionEngine.apply_retention: applied policy=%s to %d events (log_type=%s)",
            policy.policy_id, event_count, log_type.value
        )

        return result

    def enforce_policy(self, log_type: LogType) -> dict:
        """
        Validate and enforce retention policy compliance for a log type.

        This method checks that the retention policy for the specified log type
        meets minimum regulatory requirements (HITRUST CSF 09.ad or FINRA 17a-4).

        Enforcement checks:
          1. Policy exists for the log type.
          2. Online retention meets minimum (1 year for HITRUST, 6 for FINRA).
          3. Archived retention meets minimum (3 years for HITRUST).
          4. UCL-014 reference is present (implementation mechanism).

        Args:
            log_type: The LogType to enforce policy for.

        Returns:
            Dict with keys:
                - "compliant": bool, True if policy meets all requirements.
                - "policy_id": str, the evaluated policy ID.
                - "checks_passed": list[str], list of passed check names.
                - "checks_failed": list[str], list of failed check names.
                - "notes": str, additional findings or recommendations.

        Raises:
            ValueError: If no policy is registered for the log_type.
        """
        policy = self.get_policy(log_type)
        if policy is None:
            raise ValueError(f"No retention policy registered for log_type={log_type.value}")

        checks_passed: list[str] = []
        checks_failed: list[str] = []
        notes: list[str] = []

        # Check 1: Policy exists (already passed by this point)
        checks_passed.append("policy_exists")

        # Check 2: UCL-014 reference present
        if policy.ucl_014_reference:
            checks_passed.append("ucl_014_reference_present")
        else:
            checks_failed.append("ucl_014_reference_missing")

        # Check 3: Online retention meets minimum
        framework = policy.compliance_framework
        if framework == ComplianceFramework.FINRA_17A4:
            min_online = _FINRA_TOTAL_MIN_YEARS
            if policy.online_retention.duration_years >= min_online:
                checks_passed.append("finra_online_retention_minimum")
            else:
                checks_failed.append("finra_online_retention_insufficient")
                notes.append(f"FINRA requires {min_online} years; policy has {policy.online_retention.duration_years}")
        else:
            # HITRUST CSF 09.ad
            if policy.online_retention.duration_years >= _HITRUST_ONLINE_MIN_YEARS:
                checks_passed.append("hitrust_online_retention_minimum")
            else:
                checks_failed.append("hitrust_online_retention_insufficient")
                notes.append(f"HITRUST requires {_HITRUST_ONLINE_MIN_YEARS} year online; policy has {policy.online_retention.duration_years}")

        # Check 4: Archived retention meets minimum (not applicable for FINRA)
        if framework != ComplianceFramework.FINRA_17A4:
            if policy.archived_retention.duration_years >= _HITRUST_ARCHIVED_MIN_YEARS:
                checks_passed.append("hitrust_archived_retention_minimum")
            else:
                checks_failed.append("hitrust_archived_retention_insufficient")
                notes.append(f"HITRUST requires {_HITRUST_ARCHIVED_MIN_YEARS} years archived; policy has {policy.archived_retention.duration_years}")

        # Check 5: Retention tiers are valid
        if policy.online_retention.tier == RetentionTier.ONLINE:
            checks_passed.append("online_tier_valid")
        else:
            checks_failed.append("online_tier_invalid")

        if policy.archived_retention.tier in (RetentionTier.ARCHIVED, RetentionTier.ONLINE):
            checks_passed.append("archived_tier_valid")
        else:
            checks_failed.append("archived_tier_invalid")

        compliant = len(checks_failed) == 0

        result = {
            "compliant": compliant,
            "policy_id": policy.policy_id,
            "log_type": log_type.value,
            "framework": framework.value,
            "checks_passed": checks_passed,
            "checks_failed": checks_failed,
            "notes": "; ".join(notes) if notes else "All checks passed",
        }

        logger.info(
            "LogRetentionEngine.enforce_policy: policy=%s compliant=%s (log_type=%s)",
            policy.policy_id, compliant, log_type.value
        )

        # Emit ControlViolationRecord when retention policy is non-compliant (WQ-UNI-172)
        if not compliant and self._control_writer and _CONTROL_VIOLATION_AVAILABLE:
            detected_at = datetime.now(timezone.utc).isoformat()
            violation = ControlViolationRecord(
                control_id="UCL-014",
                rule_id="log-retention-policy-breach",
                actor_id=log_type.value,
                violation_type="log_retention_violation",
                detected_at=detected_at,
                blocked=False,
                consequence_owner="Engineering",
                accountable_role="Architect",
                ownership_basis="role_descriptions.md: Engineering §Owns — implementation; log retention engine emission",
            )
            self._control_writer.write(
                violation=violation,
                trace_id=f"log-retention-{policy.policy_id}",
                turn_number=1,
                sequence=1,
            )
            if self._incident_engine is not None:
                try:
                    canonical_incident_emit(violation, engine=self._incident_engine)
                except Exception:
                    pass  # Non-blocking — emit failure must not break log retention

        return result

    def generate_retention_report(
        self,
        log_types: Optional[Iterable[LogType]] = None,
    ) -> RetentionComplianceReport:
        """
        Generate a retention compliance report for audit purposes.

        This method aggregates retention policies and their compliance status
        into a report suitable for HITRUST CSF 09.ad audit evidence.

        Args:
            log_types: Optional iterable of LogTypes to include.
                       If None, all registered log types are included.

        Returns:
            RetentionComplianceReport with:
                - policies: Tuple of LogRetentionPolicy instances.
                - generated_at: ISO8601 UTC timestamp.
                - overall_status: "compliant", "partial", or "non_compliant".
                - ucl_014_binding: Reference to UCL-014 implementation.
        """
        if log_types is None:
            policies = self.list_policies()
        else:
            policies = [
                self._policies[lt]
                for lt in log_types
                if lt in self._policies
            ]

        # Compute overall status
        all_compliant = True
        any_compliant = False

        for policy in policies:
            try:
                result = self.enforce_policy(policy.log_type)
                if result["compliant"]:
                    any_compliant = True
                else:
                    all_compliant = False
            except ValueError:
                all_compliant = False

        if not policies:
            overall_status = "compliant"
        elif all_compliant:
            overall_status = "compliant"
        elif any_compliant:
            overall_status = "partial"
        else:
            overall_status = "non_compliant"

        generated_at = datetime.now(timezone.utc).isoformat()

        report = RetentionComplianceReport(
            policies=tuple(policies),
            generated_at=generated_at,
            overall_status=overall_status,
            ucl_014_binding=_UCL_014_REFERENCE,
        )

        logger.info(
            "LogRetentionEngine.generate_retention_report: generated report with %d policies (status=%s)",
            len(policies), overall_status
        )

        return report


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------

def create_hitrust_compliant_engine() -> LogRetentionEngine:
    """
    Create a LogRetentionEngine pre-configured with HITRUST CSF 09.ad policies.

    Returns:
        LogRetentionEngine with default HITRUST-compliant policies.
    """
    return LogRetentionEngine()


def get_minimum_retention_requirements() -> dict:
    """
    Return minimum retention requirements per regulatory framework.

    Returns:
        Dict with framework names and their minimum retention periods.
    """
    return {
        "hitrust_csf_09ad": {
            "online_years": _HITRUST_ONLINE_MIN_YEARS,
            "archived_years": _HITRUST_ARCHIVED_MIN_YEARS,
            "description": "Administrator and Operator Logs",
        },
        "finra_17a4": {
            "total_years": _FINRA_TOTAL_MIN_YEARS,
            "description": "Financial records (SEC 17 CFR 240.17a-4)",
        },
    }
