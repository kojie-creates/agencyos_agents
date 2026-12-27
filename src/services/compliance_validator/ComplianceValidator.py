from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope
from src.core.enums import FieldNameEnum 
from src.core.db_gateway import DatabaseGateway
from src.core.exceptions import ComplianceValidationError
import datetime  # Added for temporal checks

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
        if report.violations: # Early exit if schema fails entirely
             raise ComplianceValidationError(report.violations, source="compliance_validator")

        # 1. Check Source Authority (Are we allowed to send this?)
        await self._check_source_authority(envelope, raw_payload, report)
        
        # 2. Check Temporal Consistency (Is the message timely and plausible?)
        await self._check_temporal_consistency(envelope, raw_payload, report)

        # 3. Check State Pre-Requisites (Does the target resource exist?)
        await self._check_state_pre_requisites(envelope, raw_payload, report)


        # --- PHASE 2: DYNAMIC GOVERNANCE RULES (Database Lookup) ---
        rules = await self.db.fetch_rules(envelope.from_service)

        for rule in rules:
            try:
                violation = await self._execute_rule_check(rule, envelope, raw_payload)

                if violation and "error" in violation:
                    # Fail-closed (ADR-015): dynamic-rule errors BLOCK, not warn.
                    report.violations.append(
                        {"source": "RuleExecution", "rule_id": rule.get("rule_id"), "error": violation["error"]}
                    )
                elif violation:
                    report.violations.append(
                        {
                            "rule_id": rule["rule_id"],
                            "description": rule["description"],
                            "failed_field": violation["failed_field"],
                            "details": "Violation detected; state transition MUST FAIL.", 
                        }
                    )
            except Exception as e:
                # Fail-closed (ADR-015): internal validator errors BLOCK, not warn.
                report.violations.append({"source": "ValidatorInternal", "error": str(e)})


        # Final determination of compliance status
        if report.violations:
            raise ComplianceValidationError(report.violations, source="compliance_validator")
        elif report.warnings and not report.violations:
            print("Warning detected, but system is compliant.")  # Log internal warning
        else:
            print("Validation successful. Message passes all checks.")

        return report


    # --- Foundational Rule Implementations (New Methods) ---
    
    async def _check_schema_integrity(self, envelope: AgencyOSMessageEnvelope, payload: Dict[str, Any], report: ValidationReport):
        """
        Rule 1: Ensures the payload structure matches the expected contract defined in contracts.py.
        This is a critical structural check for message handling.
        """
        # Validate payload exists and is a dict (structural integrity check)
        if "payload" not in payload or not isinstance(payload["payload"], dict):
            report.violations.append({"field": "Payload", "detail": "Missing required 'payload' block."})
        else:
            # Validate required fields exist in payload per contract schema
            required_fields = ["timestamp", "user_id", "message_type"]
            missing = [f for f in required_fields if f not in payload["payload"]]
            if missing:
                report.violations.append({
                    "field": "Payload",
                    "detail": f"Missing required fields: {', '.join(missing)}",
                })


    async def _check_source_authority(self, envelope: AgencyOSMessageEnvelope, payload: Dict[str, Any], report: ValidationReport):
        """
        Rule 2: Validates that the sender (envelope.from_service) is authorized to send data of this type.
        This enforces system-level trust boundaries.
        """
        # DB lookup: fetch rules for this service to verify it's registered/active
        try:
            rules = await self.db.fetch_rules(envelope.from_service)
            if not rules:
                # Service not registered in database — fail-closed violation
                report.violations.append({
                    "field": FieldNameEnum.SOURCE_SERVICE,
                    "actual_value": envelope.from_service,
                    "expected_condition": "Source service must be registered and active in the governance registry.",
                })
        except Exception as e:
            # Fail-closed (ADR-015): DB lookup errors BLOCK, not warn.
            report.violations.append({
                "field": FieldNameEnum.SOURCE_SERVICE,
                "actual_value": envelope.from_service,
                "expected_condition": f"Service registry lookup failed: {str(e)}",
            })

        # Verify user_id is present and valid (from payload["payload"])
        user_id = payload.get("payload", {}).get("user_id")
        if not user_id or str(user_id).strip() == "anonymous":
            await self.db.log_violation(
                "GOV-R001",  # Placeholder rule ID for user ID validation
                envelope.message_id,
                FieldNameEnum.SOURCE_ACTOR_ID,
                user_id,
                "A verifiable user ID (UUID) must be present.",
            )
            return {
                "failed_field": FieldNameEnum.SOURCE_ACTOR_ID,
                "actual_value": payload.get("payload", {}).get("user_id"),
                "expected_condition": "A verifiable user ID (UUID) must be present.",
            }
        # Check for valid message type (from payload["payload"])
        message_type = payload.get("payload", {}).get("message_type")
        if not message_type:
            await self.db.log_violation(
                "GOV-R002",  # Placeholder rule ID for message type validation
                envelope.message_id,
                FieldNameEnum.SOURCE_MESSAGE_TYPE,
                None,
                "Message type must be specified.",
            )
            return {
                "failed_field": FieldNameEnum.SOURCE_MESSAGE_TYPE,
                "actual_value": payload.get("payload", {}).get("message_type"),
                "expected_condition": "A valid message type must be present.",
            }


    async def _check_temporal_consistency(self, envelope: AgencyOSMessageEnvelope, payload: Dict[str, Any], report: ValidationReport):
        """
        Rule 3: Validates that the message timestamp is plausible (within a reasonable window).
        Prevents replay attacks and handles clock skew.
        """
        try:
            message_dt = datetime.datetime.fromisoformat(payload["payload"]["timestamp"])
        except KeyError:
            report.violations.append({"field": "Timestamp", "detail": "Missing 'timestamp' field."})
            return
        except ValueError as e:
            # Fail-closed (ADR-015): malformed timestamp format is a violation, not a crash.
            report.violations.append({"field": "Timestamp", "detail": f"Malformed timestamp format: {e}"})
            return

        if message_dt.tzinfo is None:
            message_dt = message_dt.replace(tzinfo=datetime.timezone.utc)  # ADR-010: treat naive as UTC
        current_time = datetime.datetime.now(datetime.timezone.utc)
        time_diff = abs(message_dt - current_time)

        if time_diff > datetime.timedelta(minutes=10): # Allow 10 minutes clock drift buffer
            report.violations.append({
                "field": "Timestamp", 
                "actual_value": message_dt, 
                "expected_condition": "Message timestamp must be within +/- 10 minutes of current time.",
            })


    async def _check_state_pre_requisites(self, envelope: AgencyOSMessageEnvelope, payload: Dict[str, Any], report: ValidationReport):
        """
        Rule 4: Ensures that the target resource ID being modified already exists in the system's known state.
        This prevents 'write-on-nothing' failures and maintains data integrity.
        """
        resource_id = payload.get("payload", {}).get("resource_id")
        if not resource_id:
             report.violations.append({"field": "ResourceID", "detail": "Cannot validate without a target Resource ID."})
             return

        # The actual database lookup is done via the gateway, which handles connection pooling.
        exists = await self.db.resource_exists(resource_id) 
        if not exists:
            report.violations.append({
                "field": "ResourceID", 
                "actual_value": resource_id,
                "expected_condition": f"Target Resource ID '{resource_id}' must already exist in the State Service."
            })


    # --- Core Rule Execution (Kept largely intact but with clearer structure) ---

    async def _execute_rule_check(self, rule: Dict, envelope: AgencyOSMessageEnvelope, payload: Dict) -> Optional[Dict]:
        """Executes the specific compliance check defined by a dynamic governance rule."""
        try:
            # Existing logic for Source Actor ID (Rule 2 placeholder remains here as an example of DB-driven rule)
            user_id = payload.get("payload", {}).get("user_id") # Using generic key access for now
            if not user_id or str(user_id).strip() == "anonymous":
                await self.db.log_violation(
                    rule["rule_id"],
                    envelope.message_id, 
                    FieldNameEnum.SOURCE_ACTOR_ID, # Use Enum for field name
                    user_id,
                    "A verifiable user ID (UUID) must be present.",
                )
                return {
                    "failed_field": FieldNameEnum.SOURCE_ACTOR_ID,
                    "actual_value": payload.get("payload", {}).get("user_id"),
                    "expected_condition": "A verifiable user ID (UUID) must be present.",
                }
        except Exception as e:
            # Fail-closed (ADR-015): rule-execution errors BLOCK, not warn.
            raise ComplianceValidationError(
                f"Failed to run rule {rule['rule_id']}: {str(e)}"
            ) from e

        return None



# ==================================================
# End of ComplianceValidator.py - ADR-006 Implementation
# ==================================================
