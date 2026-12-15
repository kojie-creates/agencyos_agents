"""
WQ-UNI-227 — Trust Services Criteria Mapping: OBEXGATE Control-to-TSC Linkage

Tests for:
  - TSC mapping file loads correctly with valid schema
  - All 21 UCL controls map to at least one TSC criterion (no orphaned controls)
  - All in-scope TSC criteria have at least one UCL control mapped
  - EventType enum values match evidence contract Section 3.1
  - ReportType enum values match evidence contract Section 3.2
  - Typed failure modes are correctly defined

Per architect design at team/handoffs/WQ-UNI-227_architect_design.md
"""

import json
import pytest
from pathlib import Path

# ---------------------------------------------------------------------------
# In-scope TSC criteria catalog (from architect design Section 1)
# ---------------------------------------------------------------------------

TSC_CRITERIA_IN_SCOPE = {
    # Security — Common Criteria
    "CC1.1", "CC1.2", "CC2.1", "CC2.2", "CC3.1", "CC3.2", "CC4.1", "CC4.2",
    "CC5.1", "CC5.2", "CC5.3",
    # Security — Control Activities
    "CC6.1", "CC6.2", "CC6.3", "CC6.4", "CC6.5", "CC6.6", "CC6.7", "CC6.8", "CC6.9",
    # Availability
    "A1.1", "A1.2", "A1.3",
    # Processing Integrity
    "PI1.1", "PI1.2", "PI1.3",
    # Confidentiality
    "C1.1", "C1.2",
    # Privacy
    "P1.1", "P1.2", "P1.3", "P1.4", "P1.5", "P1.6", "P1.7", "P1.8", "P1.9",
    "P3.1", "P4.1", "P5.1", "P5.2", "P5.3", "P6.1",
}

# All 21 UCL controls (from ucl_criticality_registry.py)
ALL_UCL_CONTROLS = {
    "UCL-001", "UCL-002", "UCL-003", "UCL-004", "UCL-005", "UCL-006", "UCL-007",
    "UCL-008", "UCL-009", "UCL-010", "UCL-011", "UCL-012", "UCL-013", "UCL-014",
    "UCL-015", "UCL-016", "UCL-017", "UCL-018", "UCL-019", "UCL-020", "UCL-021",
}

# Evidence contract — EventTypes required for TSC mapping (from architect design Section 3.1)
# Note: shadow_decision_recorded and shadow_mode_transition are NOT in Section 3.1
# so they are excluded here (they are shadow-mode only, not TSC evidence)
TSC_EVENT_TYPES = {
    "governance_decision",
    "enforcement_decision",
    "ucl_control_violation",
    "sod_violation",
    "determinism_check_passed",
    "determinism_violation",
    "actor_attribution",
    "boundary_check",
    "human_override",
    "override_applied",
    "rule_applied",
    "policy_enforced",
    "state_snapshot",
    "audit_export",
    "escalation_trigger_sent",
    "alert_dispatched",
    "alert_confirmed",
    "alert_delivery_failed",
    "rtk_cross_framework_violation",
}

# Evidence contract — ReportTypes required for TSC mapping (from architect design Section 3.2)
TSC_REPORT_TYPES = {
    "compliance_posture",
    "violation_summary",
    "exception_activity",
    "ownership_coverage",
}


# ---------------------------------------------------------------------------
# Load TSC mapping file
# ---------------------------------------------------------------------------

def _load_tsc_mappings():
    """Load the TSC mapping JSON file."""
    mapping_path = Path(__file__).parent.parent.parent.parent / "context" / "governance" / "rule_framework_mappings_tsc.json"
    if not mapping_path.exists():
        pytest.fail(f"TSC mapping file not found at {mapping_path}")
    with open(mapping_path, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Test: TSC mapping file schema validation
# ---------------------------------------------------------------------------

class TestTSCMappingFileSchema:
    """Verify the TSC mapping file loads and has valid schema."""

    def test_tsc_mapping_file_loads(self):
        """TSC mapping file can be loaded as JSON."""
        data = _load_tsc_mappings()
        assert "mappings" in data
        assert isinstance(data["mappings"], list)
        assert len(data["mappings"]) > 0

    def test_tsc_mapping_has_metadata(self):
        """TSC mapping file has required _metadata."""
        data = _load_tsc_mappings()
        assert "_metadata" in data
        assert "schema_version" in data["_metadata"]
        assert "last_updated" in data["_metadata"]
        assert "description" in data["_metadata"]

    def test_each_mapping_has_required_fields(self):
        """Each mapping entry has rule_id, framework, control_id, version, mapped_at."""
        data = _load_tsc_mappings()
        required_fields = {"rule_id", "framework", "control_id", "version", "mapped_at"}
        for mapping in data["mappings"]:
            assert required_fields.issubset(mapping.keys()), f"Mapping missing fields: {mapping}"

    def test_all_mappings_are_tsc_framework(self):
        """All mappings in the TSC file are for the TSC framework."""
        data = _load_tsc_mappings()
        for mapping in data["mappings"]:
            assert mapping["framework"] == "TSC", f"Expected framework TSC, got {mapping['framework']}"

    def test_all_rule_ids_are_valid_ucl_controls(self):
        """All rule_ids in TSC mappings are valid UCL-NNN format."""
        data = _load_tsc_mappings()
        import re
        ucl_pattern = re.compile(r"^UCL-\d{3}$")
        for mapping in data["mappings"]:
            assert ucl_pattern.match(mapping["rule_id"]), f"Invalid UCL format: {mapping['rule_id']}"

    def test_all_control_ids_are_valid_tsc_criteria(self):
        """All control_ids in TSC mappings are valid TSC criterion IDs."""
        data = _load_tsc_mappings()
        for mapping in data["mappings"]:
            control_id = mapping["control_id"]
            # TSC criteria are like CC6.1, A1.1, PI1.2, P3.1, etc.
            assert control_id in TSC_CRITERIA_IN_SCOPE, f"Unknown TSC criterion: {control_id}"


# ---------------------------------------------------------------------------
# Test: All UCL controls mapped (no orphaned controls)
# ---------------------------------------------------------------------------

class TestAllUCLControlsMapped:
    """Every UCL control must map to at least one TSC criterion."""

    def test_all_21_ucl_controls_have_at_least_one_tsc_mapping(self):
        """All 21 UCL controls appear in at least one TSC mapping."""
        data = _load_tsc_mappings()
        mapped_controls = {m["rule_id"] for m in data["mappings"]}
        unmapped = ALL_UCL_CONTROLS - mapped_controls
        assert len(unmapped) == 0, f"Unmapped UCL controls: {sorted(unmapped)}"


# ---------------------------------------------------------------------------
# Test: All TSC criteria mapped
# ---------------------------------------------------------------------------

class TestAllTSCCriteriaMapped:
    """Every in-scope TSC criterion must have at least one UCL control mapped."""

    def test_all_in_scope_tsc_criteria_have_mapping(self):
        """All in-scope TSC criteria appear in at least one mapping."""
        data = _load_tsc_mappings()
        mapped_criteria = {m["control_id"] for m in data["mappings"]}
        unmapped = TSC_CRITERIA_IN_SCOPE - mapped_criteria
        assert len(unmapped) == 0, f"Unmapped TSC criteria: {sorted(unmapped)}"


# ---------------------------------------------------------------------------
# Test: EventType enum verification
# ---------------------------------------------------------------------------

class TestTSCEventTypeVerification:
    """Verify EventType enum values match the evidence contract."""

    def test_event_type_enum_values_exist(self):
        """Required EventType values are defined in immutable_event_log.py."""
        from src.protocols.runtime.state.immutable_event_log import EventType

        missing = TSC_EVENT_TYPES - {e.value for e in EventType}
        assert len(missing) == 0, f"Missing EventType values: {missing}"

    def test_event_type_category_mapping_complete(self):
        """All TSC evidence event types can be categorized (decision/action/override/violation)."""
        from src.protocols.runtime.state.immutable_event_log import EventType

        unknown_category_types = []
        for event_value in TSC_EVENT_TYPES:
            try:
                category = EventType.category(event_value)
                if category == "unknown":
                    unknown_category_types.append(event_value)
            except Exception:
                unknown_category_types.append(event_value)

        assert len(unknown_category_types) == 0, f"EventTypes with unknown category: {unknown_category_types}"


# ---------------------------------------------------------------------------
# Test: ReportType enum verification
# ---------------------------------------------------------------------------

class TestTSCReportTypeVerification:
    """Verify ReportType enum values match the evidence contract."""

    def test_report_type_enum_values_exist(self):
        """Required ReportType values are defined in schemas.py."""
        from src.protocols.runtime.reporting.schemas import ReportType

        missing = TSC_REPORT_TYPES - {r.value for r in ReportType}
        assert len(missing) == 0, f"Missing ReportType values: {missing}"


# ---------------------------------------------------------------------------
# Test: Emit/Consume table consistency
# ---------------------------------------------------------------------------

class TestEmitConsumeTable:
    """Verify the Emit/Consume table mappings are consistent with the evidence contract."""

    def test_each_mapping_rule_id_exists_in_ucl_registry(self):
        """Each rule_id in TSC mappings exists in the UCL criticality registry."""
        from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
            validate_control_id,
        )

        data = _load_tsc_mappings()
        invalid = []
        for mapping in data["mappings"]:
            if not validate_control_id(mapping["rule_id"]):
                invalid.append(mapping["rule_id"])

        assert len(invalid) == 0, f"Invalid UCL control IDs in mappings: {invalid}"


# ---------------------------------------------------------------------------
# Test: Evidence locations are canonical
# ---------------------------------------------------------------------------

class TestEvidenceLocationContract:
    """Verify evidence locations are canonical (EventType, ReportType, or API endpoint)."""

    def test_event_types_for_each_control_are_registered(self):
        """For each UCL control, all emitted event types are registered in EventType enum."""
        from src.protocols.runtime.state.immutable_event_log import EventType

        data = _load_tsc_mappings()

        # Emit/Consume table from architect design Section 5
        # Format: UCL Control -> Event Types Emitted
        emit_consume_table = {
            "UCL-001": ["determinism_check_passed", "determinism_violation"],
            "UCL-002": ["rule_applied"],
            "UCL-003": ["governance_decision"],
            "UCL-004": ["governance_decision"],
            "UCL-005": ["enforcement_decision"],
            "UCL-006": ["ucl_control_violation", "override_applied"],
            "UCL-007": ["rule_applied"],
            "UCL-008": ["enforcement_decision", "ucl_control_violation"],
            "UCL-009": ["rule_applied"],
            "UCL-010": ["governance_incident", "enforcement_decision"],
            "UCL-011": ["boundary_check", "governance_decision"],
            "UCL-012": ["governance_decision", "enforcement_decision"],
            "UCL-013": ["enforcement_decision", "ucl_control_violation"],
            "UCL-014": ["audit_export", "state_snapshot"],
            "UCL-015": ["rule_applied"],
            "UCL-016": ["sod_violation"],
            "UCL-017": ["governance_decision"],
            "UCL-018": ["governance_incident"],
            "UCL-019": ["enforcement_decision"],
            "UCL-020": ["actor_attribution", "enforcement_decision"],
            "UCL-021": ["governance_decision", "human_override", "ucl_control_violation"],
        }

        all_event_types = {e.value for e in EventType}
        missing_events = []

        for control_id, events in emit_consume_table.items():
            for event in events:
                if event not in all_event_types:
                    missing_events.append((control_id, event))

        assert len(missing_events) == 0, f"Event types not in EventType enum: {missing_events}"


# ---------------------------------------------------------------------------
# Test: Typed failure modes
# ---------------------------------------------------------------------------

class TestTypedFailureModes:
    """Verify typed failure modes are defined and accessible."""

    def test_tsc_mapping_has_no_orphaned_mappings(self):
        """No mapping references a TSC criterion that is out of scope."""
        data = _load_tsc_mappings()
        out_of_scope = []
        for mapping in data["mappings"]:
            if mapping["control_id"] not in TSC_CRITERIA_IN_SCOPE:
                out_of_scope.append(mapping["control_id"])

        assert len(out_of_scope) == 0, f"Out-of-scope TSC criteria in mappings: {out_of_scope}"

    def test_tsc_mapping_version_is_semver_format(self):
        """All mapping versions follow semver format."""
        data = _load_tsc_mappings()
        import re
        semver_pattern = re.compile(r"^\d+\.\d+\.\d+$")

        invalid_version = []
        for mapping in data["mappings"]:
            if not semver_pattern.match(mapping["version"]):
                invalid_version.append(mapping["version"])

        assert len(invalid_version) == 0, f"Invalid semver versions: {invalid_version}"

    def test_tsc_mapping_mapped_at_is_iso8601(self):
        """All mapped_at timestamps are valid ISO8601."""
        from datetime import datetime

        data = _load_tsc_mappings()
        invalid_timestamps = []

        for mapping in data["mappings"]:
            try:
                datetime.fromisoformat(mapping["mapped_at"].replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                invalid_timestamps.append(mapping["mapped_at"])

        assert len(invalid_timestamps) == 0, f"Invalid ISO8601 timestamps: {invalid_timestamps}"


# ---------------------------------------------------------------------------
# Test: Cross-reference consistency
# ---------------------------------------------------------------------------

class TestCrossReferenceConsistency:
    """Verify cross-references to related governance artifacts are valid."""

    def test_tsc_mapping_file_referenced_in_main_mappings(self):
        """TSC mapping file is referenced in the main rule_framework_mappings.json."""
        main_mapping_path = Path(__file__).parent.parent.parent.parent / "context" / "governance" / "rule_framework_mappings.json"
        with open(main_mapping_path, "r", encoding="utf-8") as f:
            main_data = json.load(f)

        # TSC should be in supported_frameworks
        assert "supported_frameworks" in main_data, "supported_frameworks not found in main mappings"
        assert "TSC" in main_data["supported_frameworks"], "TSC not in supported_frameworks"

        # framework_mappings_files should reference the TSC file
        assert "framework_mappings_files" in main_data, "framework_mappings_files not found in main mappings"
        assert "TSC" in main_data["framework_mappings_files"], "TSC not in framework_mappings_files"
        assert "rule_framework_mappings_tsc.json" in main_data["framework_mappings_files"].get("TSC", ""), \
            "TSC does not point to rule_framework_mappings_tsc.json"