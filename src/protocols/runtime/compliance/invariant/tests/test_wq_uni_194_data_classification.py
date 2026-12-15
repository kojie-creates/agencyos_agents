"""
Tests for WQ-UNI-194: Privacy/PII Discipline - Data Classification & Redaction

Test coverage:
  1. PII fields get hashed (actor_id, user_id, emails, authorized_by)
  2. SECRET/PHI fields get dropped (api_key, password, medical_record_number)
  3. Unclassified fields raise UnclassifiedPayloadFieldError
  4. Deterministic output (same input + salt → same hash)
  5. AUDIT_META fields retained as-is
  6. RAW_INPUT/RAW_OUTPUT fields get hashed
  7. Writer integration tests
"""

import os
import unittest
from typing import Any, Dict

from src.protocols.runtime.compliance.invariant.data_classification_registry import (
    DataClass,
    FieldClassification,
    HandlingRule,
    UnclassifiedPayloadFieldError,
    DataClassificationRegistry,
    get_handling_rule,
)

from src.protocols.runtime.compliance.invariant.redaction_layer import (
    RedactionLayer,
    RedactedField,
    RedactionResult,
)

from src.protocols.runtime.compliance.invariant.writers.control_violation_writer import (
    ControlViolationWriter,
    ControlViolationRecord,
)

from src.protocols.runtime.compliance.invariant.writers.sod_violation_writer import (
    SoDViolationWriter,
    SoDViolationRecord,
)

from src.protocols.runtime.compliance.invariant.writers.incident_log_writer import (
    IncidentLogWriter,
    IncidentLogRecord,
)

from src.protocols.runtime.compliance.invariant.writers.rtk_cross_framework_violation_writer import (
    RTKCrossFrameworkViolationWriter,
    RTKCrossFrameworkViolationRecord,
)


# Fixed salt for deterministic tests
_TEST_SALT = "test-salt-wq-uni-194"


class TestDataClassificationRegistry(unittest.TestCase):
    """Test DataClassificationRegistry field classification."""

    def test_pii_direct_fields_registered(self):
        """PII_DIRECT fields are registered and return correct classification."""
        pii_fields = ["actor_id", "user_id", "email", "emails", "authorized_by"]
        for field in pii_fields:
            classification = DataClassificationRegistry.get_classification(field)
            self.assertEqual(classification.data_class, DataClass.PII_DIRECT)
            self.assertEqual(get_handling_rule(classification.data_class), HandlingRule.HASH)

    def test_phi_fields_registered(self):
        """PHI fields are registered and return DROP handling."""
        phi_fields = ["medical_record_number", "diagnosis_code", "treatment_data", "health_condition"]
        for field in phi_fields:
            classification = DataClassificationRegistry.get_classification(field)
            self.assertEqual(classification.data_class, DataClass.PHI)
            self.assertEqual(get_handling_rule(classification.data_class), HandlingRule.DROP)

    def test_secret_fields_registered(self):
        """SECRET fields are registered and return DROP handling."""
        secret_fields = ["api_key", "api_secret", "access_token", "password", "private_key"]
        for field in secret_fields:
            classification = DataClassificationRegistry.get_classification(field)
            self.assertEqual(classification.data_class, DataClass.SECRET)
            self.assertEqual(get_handling_rule(classification.data_class), HandlingRule.DROP)

    def test_raw_input_fields_registered(self):
        """RAW_INPUT fields are registered and return HASH handling."""
        input_fields = ["user_prompt", "input_text", "prompt_content", "query"]
        for field in input_fields:
            classification = DataClassificationRegistry.get_classification(field)
            self.assertEqual(classification.data_class, DataClass.RAW_INPUT)
            self.assertEqual(get_handling_rule(classification.data_class), HandlingRule.HASH)

    def test_raw_output_fields_registered(self):
        """RAW_OUTPUT fields are registered and return HASH handling."""
        output_fields = ["model_output", "response_text", "completion", "generated_content"]
        for field in output_fields:
            classification = DataClassificationRegistry.get_classification(field)
            self.assertEqual(classification.data_class, DataClass.RAW_OUTPUT)
            self.assertEqual(get_handling_rule(classification.data_class), HandlingRule.HASH)

    def test_audit_meta_fields_registered(self):
        """AUDIT_META fields are registered and return RETAIN handling."""
        meta_fields = ["violation_id", "control_id", "violation_type", "timestamp", "severity"]
        for field in meta_fields:
            classification = DataClassificationRegistry.get_classification(field)
            self.assertEqual(classification.data_class, DataClass.AUDIT_META)
            self.assertEqual(get_handling_rule(classification.data_class), HandlingRule.RETAIN)

    def test_unclassified_field_raises(self):
        """Unclassified field raises UnclassifiedPayloadFieldError."""
        with self.assertRaises(UnclassifiedPayloadFieldError):
            DataClassificationRegistry.get_classification("unknown_field_xyz_123")

    def test_is_classified(self):
        """is_classified returns True for registered fields, False otherwise."""
        self.assertTrue(DataClassificationRegistry.is_classified("actor_id"))
        self.assertTrue(DataClassificationRegistry.is_classified("api_key"))
        self.assertFalse(DataClassificationRegistry.is_classified("unknown_field"))

    def test_get_fields_by_class(self):
        """get_fields_by_class returns all fields for a given DataClass."""
        pii_fields = DataClassificationRegistry.get_fields_by_class(DataClass.PII_DIRECT)
        self.assertIn("actor_id", pii_fields)
        self.assertIn("user_id", pii_fields)

        secret_fields = DataClassificationRegistry.get_fields_by_class(DataClass.SECRET)
        self.assertIn("api_key", secret_fields)
        self.assertIn("password", secret_fields)


class TestRedactionLayer(unittest.TestCase):
    """Test RedactionLayer hashing and dropping behavior."""

    def test_pii_field_is_hashed(self):
        """PII_DIRECT fields are hashed, not dropped."""
        result = RedactionLayer.redact_single_field("actor_id", "user-123", _TEST_SALT)
        self.assertTrue(result.was_hashed)
        self.assertFalse(result.was_dropped)
        self.assertIsNotNone(result.redacted_value)
        # Hash should be 64 hex characters
        self.assertEqual(len(result.redacted_value), 64)
        # Hash should not equal original
        self.assertNotEqual(result.redacted_value, "user-123")

    def test_secret_field_is_dropped(self):
        """SECRET fields are dropped (redacted_value is None)."""
        result = RedactionLayer.redact_single_field("api_key", "secret-key-123", _TEST_SALT)
        self.assertTrue(result.was_dropped)
        self.assertFalse(result.was_hashed)
        self.assertIsNone(result.redacted_value)

    def test_phi_field_is_dropped(self):
        """PHI fields are dropped (redacted_value is None)."""
        result = RedactionLayer.redact_single_field("medical_record_number", "MRN-12345", _TEST_SALT)
        self.assertTrue(result.was_dropped)
        self.assertFalse(result.was_hashed)
        self.assertIsNone(result.redacted_value)

    def test_audit_meta_field_retained(self):
        """AUDIT_META fields are retained as-is."""
        result = RedactionLayer.redact_single_field("violation_id", "viol-001", _TEST_SALT)
        self.assertFalse(result.was_dropped)
        self.assertFalse(result.was_hashed)
        self.assertEqual(result.redacted_value, "viol-001")

    def test_raw_input_is_hashed(self):
        """RAW_INPUT fields are hashed."""
        result = RedactionLayer.redact_single_field("user_prompt", "Hello, AI!", _TEST_SALT)
        self.assertTrue(result.was_hashed)
        self.assertFalse(result.was_dropped)
        self.assertEqual(len(result.redacted_value), 64)

    def test_raw_output_is_hashed(self):
        """RAW_OUTPUT fields are hashed."""
        result = RedactionLayer.redact_single_field("model_output", "The answer is 42.", _TEST_SALT)
        self.assertTrue(result.was_hashed)
        self.assertFalse(result.was_dropped)
        self.assertEqual(len(result.redacted_value), 64)

    def test_deterministic_hashing(self):
        """Same input + same salt produces same hash (deterministic)."""
        result1 = RedactionLayer.redact_single_field("actor_id", "user-123", _TEST_SALT)
        result2 = RedactionLayer.redact_single_field("actor_id", "user-123", _TEST_SALT)
        self.assertEqual(result1.redacted_value, result2.redacted_value)

    def test_different_salt_produces_different_hash(self):
        """Different salt produces different hash for same input."""
        result1 = RedactionLayer.redact_single_field("actor_id", "user-123", "salt-1")
        result2 = RedactionLayer.redact_single_field("actor_id", "user-123", "salt-2")
        self.assertNotEqual(result1.redacted_value, result2.redacted_value)

    def test_list_value_hashing(self):
        """List values are hashed element-wise."""
        result = RedactionLayer.redact_single_field("emails", ["a@test.com", "b@test.com"], _TEST_SALT)
        self.assertTrue(result.was_hashed)
        # Should contain hashed elements in bracket format
        self.assertTrue(result.redacted_value.startswith("["))
        self.assertTrue(result.redacted_value.endswith("]"))

    def test_null_value_hashing(self):
        """Null values are hashed as [null]."""
        result = RedactionLayer.redact_single_field("actor_id", None, _TEST_SALT)
        self.assertTrue(result.was_hashed)
        self.assertIsNotNone(result.redacted_value)
        self.assertEqual(len(result.redacted_value), 64)

    def test_payload_redaction_mixed_handling(self):
        """Payload with mixed field types is correctly redacted."""
        payload = {
            "actor_id": "user-123",       # PII_DIRECT → hash
            "api_key": "secret-key",       # SECRET → drop
            "violation_id": "viol-001",    # AUDIT_META → retain
            "user_prompt": "Hello",        # RAW_INPUT → hash
        }
        result = RedactionLayer.redact_payload(payload, _TEST_SALT)

        # Check counts
        self.assertEqual(result.hashed_count, 2)  # actor_id, user_prompt
        self.assertEqual(result.dropped_count, 1)  # api_key
        self.assertEqual(result.retained_count, 1)  # violation_id

        # Check redacted payload contents
        self.assertIn("actor_id", result.redacted_payload)
        self.assertNotIn("api_key", result.redacted_payload)  # dropped
        self.assertIn("violation_id", result.redacted_payload)
        self.assertEqual(result.redacted_payload["violation_id"], "viol-001")

    def test_payload_correlation_hash_deterministic(self):
        """Correlation hash is deterministic for same payload."""
        payload = {"actor_id": "user-123", "violation_id": "viol-001"}
        result1 = RedactionLayer.redact_payload(payload, _TEST_SALT)
        result2 = RedactionLayer.redact_payload(payload, _TEST_SALT)
        self.assertEqual(result1.correlation_hash, result2.correlation_hash)

    def test_unclassified_field_raises_in_payload(self):
        """Unclassified field in payload raises UnclassifiedPayloadFieldError."""
        payload = {"unknown_field_xyz": "value"}
        with self.assertRaises(UnclassifiedPayloadFieldError):
            RedactionLayer.redact_payload(payload, _TEST_SALT)

    def test_skip_unclassified_field(self):
        """skip_unclassified=True skips unknown fields instead of raising."""
        payload = {
            "actor_id": "user-123",
            "unknown_field_xyz": "value",
        }
        result = RedactionLayer.redact_payload(payload, _TEST_SALT, skip_unclassified=True)
        # actor_id should be hashed, unknown_field should be skipped
        self.assertEqual(result.hashed_count, 1)
        self.assertNotIn("unknown_field_xyz", result.redacted_payload)

    def test_is_field_dropped(self):
        """is_field_dropped returns True for PHI/SECRET fields."""
        self.assertTrue(RedactionLayer.is_field_dropped("api_key"))
        self.assertTrue(RedactionLayer.is_field_dropped("password"))
        self.assertTrue(RedactionLayer.is_field_dropped("medical_record_number"))
        self.assertFalse(RedactionLayer.is_field_dropped("actor_id"))

    def test_is_field_hashed(self):
        """is_field_hashed returns True for PII_DIRECT/RAW_INPUT/RAW_OUTPUT."""
        self.assertTrue(RedactionLayer.is_field_hashed("actor_id"))
        self.assertTrue(RedactionLayer.is_field_hashed("user_prompt"))
        self.assertTrue(RedactionLayer.is_field_hashed("model_output"))
        self.assertFalse(RedactionLayer.is_field_hashed("api_key"))
        self.assertFalse(RedactionLayer.is_field_hashed("violation_id"))


class TestControlViolationWriter(unittest.TestCase):
    """Test ControlViolationWriter integration."""

    def test_write_pii_fields_hashed(self):
        """PII fields in payload are hashed in written record."""
        writer = ControlViolationWriter(salt=_TEST_SALT)
        payload = {
            "actor_id": "user-123",
            "email": "test@example.com",
        }
        record = writer.write(
            violation_id="viol-001",
            control_id="UCL-001",
            violation_type="test_violation",
            payload=payload,
        )

        # PII fields should be hashed (64 char hex)
        self.assertEqual(len(record.redacted_payload["actor_id"]), 64)
        self.assertEqual(len(record.redacted_payload["email"]), 64)
        # Should not equal original
        self.assertNotEqual(record.redacted_payload["actor_id"], "user-123")

    def test_write_secret_fields_dropped(self):
        """SECRET fields in payload are dropped from written record."""
        writer = ControlViolationWriter(salt=_TEST_SALT)
        payload = {
            "actor_id": "user-123",
            "api_key": "secret-key",
        }
        record = writer.write(
            violation_id="viol-001",
            control_id="UCL-001",
            violation_type="test_violation",
            payload=payload,
        )

        # api_key should be dropped
        self.assertNotIn("api_key", record.redacted_payload)
        # actor_id should be present (hashed)
        self.assertIn("actor_id", record.redacted_payload)

    def test_write_unclassified_field_raises(self):
        """Unclassified field in payload raises UnclassifiedPayloadFieldError."""
        writer = ControlViolationWriter(salt=_TEST_SALT)
        payload = {
            "unknown_custom_field": "value",
        }
        with self.assertRaises(UnclassifiedPayloadFieldError):
            writer.write(
                violation_id="viol-001",
                control_id="UCL-001",
                violation_type="test_violation",
                payload=payload,
            )

    def test_write_correlation_hash_present(self):
        """Written record includes deterministic correlation_hash."""
        writer = ControlViolationWriter(salt=_TEST_SALT)
        payload = {"actor_id": "user-123"}

        record1 = writer.write(
            violation_id="viol-001",
            control_id="UCL-001",
            violation_type="test_violation",
            payload=payload,
        )
        record2 = writer.write(
            violation_id="viol-001",
            control_id="UCL-001",
            violation_type="test_violation",
            payload=payload,
        )

        # Same input should produce same correlation hash
        self.assertEqual(record1.correlation_hash, record2.correlation_hash)

    def test_write_batch(self):
        """write_batch writes multiple records."""
        writer = ControlViolationWriter(salt=_TEST_SALT)
        violations = [
            {
                "violation_id": "viol-001",
                "control_id": "UCL-001",
                "violation_type": "test_v1",
                "payload": {"actor_id": "user-1"},
            },
            {
                "violation_id": "viol-002",
                "control_id": "UCL-002",
                "violation_type": "test_v2",
                "payload": {"actor_id": "user-2"},
            },
        ]
        records = writer.write_batch(violations)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].violation_id, "viol-001")
        self.assertEqual(records[1].violation_id, "viol-002")


class TestSoDViolationWriter(unittest.TestCase):
    """Test SoDViolationWriter integration."""

    def test_write_with_conflicting_roles(self):
        """SoD writer handles conflicting_roles field."""
        writer = SoDViolationWriter(salt=_TEST_SALT)
        payload = {"actor_id": "user-123"}
        record = writer.write(
            violation_id="sod-001",
            control_id="UCL-016",
            conflict_type="role_conflict",
            payload=payload,
            conflicting_roles=["developer", "approver"],
        )

        self.assertEqual(record.conflicting_roles, ("developer", "approver"))
        self.assertIn("actor_id", record.redacted_payload)


class TestIncidentLogWriter(unittest.TestCase):
    """Test IncidentLogWriter integration."""

    def test_write_incident(self):
        """IncidentLogWriter writes incident with redacted payload."""
        writer = IncidentLogWriter(salt=_TEST_SALT)
        payload = {
            "actor_id": "user-123",
            "api_key": "secret",
        }
        record = writer.write(
            incident_id="inc-001",
            severity="high",
            incident_type="security_breach",
            payload=payload,
        )

        self.assertEqual(record.incident_id, "inc-001")
        self.assertIn("actor_id", record.redacted_payload)
        self.assertNotIn("api_key", record.redacted_payload)


class TestRTKCrossFrameworkViolationWriter(unittest.TestCase):
    """Test RTKCrossFrameworkViolationWriter integration."""

    def test_write_cross_framework(self):
        """RTK writer handles frameworks_involved field."""
        writer = RTKCrossFrameworkViolationWriter(salt=_TEST_SALT)
        payload = {"actor_id": "user-123"}
        record = writer.write(
            violation_id="rtk-001",
            control_id="UCL-013",
            frameworks_involved=["EU AI Act", "ISO 42001"],
            conflict_description="Conflicting requirements",
            payload=payload,
        )

        self.assertEqual(record.frameworks_involved, ("EU AI Act", "ISO 42001"))
        self.assertIn("actor_id", record.redacted_payload)


class TestHandlingRuleMapping(unittest.TestCase):
    """Test handling rule mapping is correct."""

    def test_all_data_classes_have_handling_rules(self):
        """All DataClass values have corresponding HandlingRule."""
        for data_class in DataClass:
            rule = get_handling_rule(data_class)
            self.assertIsInstance(rule, HandlingRule)

    def test_handling_rules_match_expected(self):
        """Handling rules match expected values."""
        self.assertEqual(get_handling_rule(DataClass.PII_DIRECT), HandlingRule.HASH)
        self.assertEqual(get_handling_rule(DataClass.PHI), HandlingRule.DROP)
        self.assertEqual(get_handling_rule(DataClass.SECRET), HandlingRule.DROP)
        self.assertEqual(get_handling_rule(DataClass.RAW_INPUT), HandlingRule.HASH)
        self.assertEqual(get_handling_rule(DataClass.RAW_OUTPUT), HandlingRule.HASH)
        self.assertEqual(get_handling_rule(DataClass.AUDIT_META), HandlingRule.RETAIN)


if __name__ == "__main__":
    unittest.main()
