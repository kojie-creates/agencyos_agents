from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope
from src.core.enums import FieldNameEnum 
from src.core.db_gateway import DatabaseGateway
from src.core.exceptions import ComplianceValidationError
import datetime

# MANDATORY PHASE 1 VALIDATIONS (The Core Basics) ---
@dataclass
class ValidationReport:
    """Result of validating a message against governance rules."""
    is_compliant: bool = True 
    violations: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[Dict[str, Any]] = field(default_factory=list)

class ComplianceValidator:
    """Service responsible for compliance validation per ADR-006 governance rules."""

    def __init__(self, db_gateway: DatabaseGateway):
        """Initialize ComplianceValidator with database gateway for dynamic rule checks."""
        self.db = db_gateway

    async def validate_message(
        self, envelope: AgencyOSMessageEnvelope, raw_payload: Dict[str, Any]
    ) -> ValidationReport:
        """
        Executes the validation process against all mandatory governance rules defined in ADR-006.
            envelope: The message envelope containing context (source_service).
            raw_payload: The specific JSON payload to check for compliance violations.

        Returns:
            A ValidationReport detailing success, warnings, and critical violations.
        Raises:
            ComplianceValidationError: If any mandatory rule is violated.
        """
        report = ValidationReport()

        # --- MANDATORY PHASE 1 VALIDATIONS (The Core Basics) ---
        # These checks are always run first to enforce the basic contract regardless of DB rules.
        await self._check_schema_integrity(envelope, raw_payload, report)
        if report.violations:
            raise ComplianceValidationError(report.violations)

        # 1. Check Source Authority (Are we allowed to send this?)
        await self._check_source_authority(envelope, raw_payload, report)

        # 2. Check Temporal Consistency (Is the message timely and plausible?)
        await self._check_temporal_consistency(envelope, raw_payload, report)

    async def _execute_rule_check(self, rule: Dict, envelope: AgencyOSMessageEnvelope, payload: Dict) -> Optional[Dict]:
        """Executes the specific compliance check defined by a dynamic governance rule."""
        try:
            # Existing logic for Source Actor ID (Rule 2 placeholder remains here as an example of DB-driven rule)
            user_id = payload.get("user_id") # Using generic key access for now
            if not user_id or str(user_id).strip() == "anonymous":
                await self.db.log_violation(
                    rule["rule_id"],
                    envelope.message_id,
                    FieldNameEnum.SOURCE_ACTOR_ID,
                    "A verifiable user ID (UUID) must be present."
                )
                return {
                    "failed_field": FieldNameEnum.SOURCE_ACTOR_ID,
                    "actual_value": payload.get("user_id"),
                    "expected_condition": "A verifiable user ID (UUID) must be present."
                }
        except Exception as e:
            # Fail-closed (ADR-015): rule execution failure MUST raise error, not warning
            raise ComplianceValidationError(
                [{"field": rule['rule_id'], "detail": f"Rule execution failed: {str(e)}"}]
            )

    async def _check_schema_integrity(self, envelope: AgencyOSMessageEnvelope, payload: Dict[str, Any], report: ValidationReport):
        """
        Rule 1: Ensures the payload structure matches the expected contract defined in contracts.py.
        This is a critical structural check for message handling.
        """
        # TODO: Implement schema validation using Pydantic or similar library against expected schema.
        # For now, we assume basic checks pass if the dictionary keys are present.
        if "payload" not in payload or not isinstance(payload["payload"], dict):
            report.violations.append({"field": "Payload", "detail": "Missing required 'payload' block."})

    async def _check_source_authority(self, method: AgencyOSMessageEnvelope, envelope: AgencyOSMessageEnvelope, payload: Dict[str, Any], report: ValidationReport):
        """
        Rule 2: Validates that the sender (envelope.from_service) is authorized to send data of this type.
        This enforces system-level trust boundaries.
        """
        # TODO: Implement check against an internal service registry/whitelist (DB lookup).
        if envelope.from_service not in ["StateService", "EvidenceStore"]:
            report.violations.append({
                "field": FieldNameEnum.SOURCE_SERVICE,
                "actual_value": envelope.from_service,
                "expected_condition": "Source service must be whitelisted and active."
            }

    async def _check_temporal_consistency(self, envelope: AgencyOSMessageEnvelope, payload: Dict[str, Any], report: ValidationReport):
        """
        Rule 3: Validates that the message timestamp is plausible (within a reasonable window).
        Prevents replay attacks and handles clock skew.
        """
        try:
            # Parse ISO format timestamp from payload
            message_dt = datetime.datetime.fromisoformat(payload["timestamp"])
        except KeyError:
            report.violations.append({"field": "Timestamp", "detail": "Missing 'timestamp' field."})
            return

        # If naive (no timezone), assume UTC for validation
        if message_dt.tzinfo is None:
            message_dt = message_dt.replace(tzinfo=datetime.timezone.utc)

        # Convert to ISO 8601 string with Z suffix
        message_str = message_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        current_time = datetime.datetime.now(datetime.timezone.utc)
        time_diff = abs((message_dt - current_time).total_seconds()) / 3600

        if time_diff > datetime.timedelta(minutes=10):
            report.violations.append({
                "field": "Timestamp",
                "actual_value": message_str,
                "expected_condition": f"Message timestamp must be within +/- 10 minutes of current time."
            })

        return
