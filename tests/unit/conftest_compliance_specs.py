# =============================================================
# tests/unit/conftest_compliance_specs.py
# AGENCYOS COMPLIANCE SPECS V1.0 (Phase 1 Specification)
# MANDATE: This file defines the mandatory, non-bypassable contracts for message validation.
# Every rule defined here MUST be implemented in ComplianceValidator.py 
# before it is considered production ready.

import datetime
from typing import Dict, Any
# We assume these tools/contracts exist and are available via environment pathing.
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope


class SpecTestHarness:
    """A static harness to define the expected behavior (specs) for compliance checks."""

    @staticmethod
    def test_schema_integrity(envelope: AgencyOSMessageEnvelope, raw_payload: Dict[str, Any]) -> tuple[bool, str]:
        """
        Rule 1 Spec: Ensures the payload structure strictly matches contract definition.
        Input: Message Envelope, Raw Payload Dictionary
        Output: (is_compliant: bool, violation_detail: str)
        """
        # Mock test case: Check for required 'payload' key and its type
        if "payload" not in raw_payload or not isinstance(raw_payload["payload"], dict):
            return False, "Structural failure: Message must contain a valid 'payload' dictionary."

        return True, ""


    @staticmethod
    def test_source_authority(envelope: AgencyOSMessageEnvelope, raw_payload: Dict[str, Any]) -> tuple[bool, str]:
        """
        Rule 2 Spec: Validates that the sender (envelope.from_service) is authorized to send this type of message.
        Input: Message Envelope (contains from_service), Raw Payload Dictionary
        Output: (is_compliant: bool, violation_detail: str)
        """
        # This list represents the current system whitelist for service-to-service communication.
        WHITELISTED_SERVICES = ["StateService", "EvidenceStore", "UserAPI"] 
        if envelope.from_service not in WHITELISTED_SERVICES:
            return False, f"Source service '{envelope.from_service}' is not on the authorized whitelist."

        return True, ""


    @staticmethod
    def test_temporal_consistency(raw_payload: Dict[str, Any]) -> tuple[bool, str]:
        """
        Rule 3 Spec: Validates that the message timestamp is plausible (within a reasonable time window).
        Input: Raw Payload Dictionary
        Output: (is_compliant: bool, violation_detail: str)
        """
        try:
            # Expected format: ISO 8601 string in raw_payload['payload']['timestamp']
            raw_data = raw_payload.get("payload", {})
            timestamp_str = raw_data.get("timestamp")
            if not timestamp_str:
                return False, "Timestamp field is mandatory and cannot be empty."

            message_dt = datetime.datetime.fromisoformat(timestamp_str)
        except (KeyError, ValueError):
             return False, f"Invalid timestamp format provided or missing required keys."


        current_time = datetime.datetime.now()
        # Allow 10 minutes clock drift buffer for real-world network latency and time sync issues.
        if abs(message_dt - current_time) > datetime.timedelta(minutes=10): 
            return False, f"Timestamp ({message_dt}) is outside the acceptable +/- 10 minute window of current time."

        return True, ""


    @staticmethod
    def test_state_pre_requisites(raw_payload: Dict[str, Any]) -> tuple[bool, str]:
        """
        Rule 4 Spec: Ensures that the target resource ID being modified already exists in the system's known state.
        Input: Raw Payload Dictionary
        Output: (is_compliant: bool, violation_detail: str)
        """
        resource_id = raw_payload.get("payload", {}).get("resource_id")
        if not resource_id:
             return False, "Cannot validate without a target Resource ID in the payload."

        # Mock check rule: For this spec file, we assume success unless it's empty or doesn't follow naming convention.
        if not resource_id or not str(resource_id).startswith("RES-"): 
            return False, f"Resource ID '{resource_id}' does not conform to expected format (must start with RES-)."

        return True, ""
