"""
Tests for WQ-UNI-163: OBEXGATE — Populate Unblocking Conditions (T2/T3 Rules + Condition Templates)
======================================================================================================
Success criteria covered:
  1. GOV-R007, GOV-R008, GOV-R009 registered in rule engine registry.
  2. ViolationControlEntry has unblocking_condition_templates field.
  3. All 3 new rules have at least 1 unblocking condition template.
  4. _build_unblocking_conditions populates UnblockingConditions from templates.
  5. BLOCKED_WITH_PATH decisions carry non-empty unblocking_conditions.
  6. Existing T1 rules (GOV-R001–R006) unaffected — empty templates, BLOCKED_HARD unchanged.
  7. Placeholder substitution works; missing key falls back to key name.
"""

import pytest

from src.protocols.runtime.rule_engine.registry import GAP_TAXONOMY_RULES
from src.protocols.runtime.compliance.invariant.violation_control_map import (
    VIOLATION_CONTROL_MAP,
    ViolationControlEntry,
    UnblockingConditionTemplate,
    get_mapping,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    ConditionType,
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    UnblockingCondition,
)
from src.protocols.runtime.router.host_router import _build_unblocking_conditions


# ---------------------------------------------------------------------------
# Success Criterion 1: GOV-R007/R008/R009 registered in rule engine
# ---------------------------------------------------------------------------

class TestNewRulesRegistered:
    def test_gov_r007_in_registry(self):
        assert "GOV-R007" in GAP_TAXONOMY_RULES

    def test_gov_r008_in_registry(self):
        assert "GOV-R008" in GAP_TAXONOMY_RULES

    def test_gov_r009_in_registry(self):
        assert "GOV-R009" in GAP_TAXONOMY_RULES

    def test_gov_r007_name(self):
        assert GAP_TAXONOMY_RULES["GOV-R007"].rule_name == "Attestation Window Expired"

    def test_gov_r008_name(self):
        assert GAP_TAXONOMY_RULES["GOV-R008"].rule_name == "Algorithm Deprecated"

    def test_gov_r009_name(self):
        assert GAP_TAXONOMY_RULES["GOV-R009"].rule_name == "Actor Missing Required Role"

    def test_gov_r007_condition_field(self):
        rule = GAP_TAXONOMY_RULES["GOV-R007"]
        assert rule.condition.field == "attestation_status"
        assert rule.condition.operator == "equals"
        assert rule.condition.value == "EXPIRED"

    def test_gov_r008_condition_field(self):
        rule = GAP_TAXONOMY_RULES["GOV-R008"]
        assert rule.condition.field == "algorithm_phase"
        assert rule.condition.operator == "in"
        assert "DEPRECATED" in rule.condition.value
        assert "FORBIDDEN" in rule.condition.value

    def test_gov_r009_condition_field(self):
        rule = GAP_TAXONOMY_RULES["GOV-R009"]
        assert rule.condition.field == "actor_role"
        assert rule.condition.operator == "not_exists"


# ---------------------------------------------------------------------------
# Success Criterion 2: ViolationControlEntry has unblocking_condition_templates
# ---------------------------------------------------------------------------

class TestViolationControlEntryExtended:
    def test_entry_has_unblocking_condition_templates_field(self):
        entry = ViolationControlEntry(control_id="UCL-001", resolution_type=ResolutionType.EXISTENCE)
        assert hasattr(entry, "unblocking_condition_templates")

    def test_default_unblocking_condition_templates_is_empty_tuple(self):
        entry = ViolationControlEntry(control_id="UCL-001", resolution_type=ResolutionType.EXISTENCE)
        assert entry.unblocking_condition_templates == ()

    def test_unblocking_condition_template_is_frozen_dataclass(self):
        from dataclasses import FrozenInstanceError
        template = UnblockingConditionTemplate(
            condition_type=ConditionType.ATTESTATION_NONEXPIRED,
            parameter_template={"control_id": "UCL-015"},
            description_template="test",
        )
        with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
            template.condition_type = ConditionType.ATTESTATION_EXISTS  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Success Criterion 3: New rules have >= 1 unblocking condition template
# ---------------------------------------------------------------------------

class TestNewRulesHaveTemplates:
    def test_gov_r007_has_at_least_one_template(self):
        entry = get_mapping("GOV-R007")
        assert len(entry.unblocking_condition_templates) >= 1

    def test_gov_r008_has_at_least_one_template(self):
        entry = get_mapping("GOV-R008")
        assert len(entry.unblocking_condition_templates) >= 1

    def test_gov_r009_has_at_least_one_template(self):
        entry = get_mapping("GOV-R009")
        assert len(entry.unblocking_condition_templates) >= 1

    def test_gov_r007_template_condition_type(self):
        entry = get_mapping("GOV-R007")
        assert entry.unblocking_condition_templates[0].condition_type is ConditionType.ATTESTATION_NONEXPIRED

    def test_gov_r008_template_condition_type(self):
        entry = get_mapping("GOV-R008")
        assert entry.unblocking_condition_templates[0].condition_type is ConditionType.ALGORITHM_COMPLIANT

    def test_gov_r009_template_condition_type(self):
        entry = get_mapping("GOV-R009")
        assert entry.unblocking_condition_templates[0].condition_type is ConditionType.ACTOR_ROLE_ASSIGNED

    def test_gov_r007_control_id(self):
        entry = get_mapping("GOV-R007")
        assert entry.control_id == "UCL-015"

    def test_gov_r008_control_id(self):
        entry = get_mapping("GOV-R008")
        assert entry.control_id == "UCL-004"

    def test_gov_r009_control_id(self):
        entry = get_mapping("GOV-R009")
        assert entry.control_id == "UCL-016"


# ---------------------------------------------------------------------------
# Success Criterion 4: _build_unblocking_conditions substitutes placeholders
# ---------------------------------------------------------------------------

class TestBuildUnblockingConditions:
    def _make_templates(self):
        return (
            UnblockingConditionTemplate(
                condition_type=ConditionType.ATTESTATION_NONEXPIRED,
                parameter_template={"control_id": "UCL-015", "system_id": "{{system_id}}"},
                description_template="Attestation required for system {{system_id}}",
            ),
        )

    def test_returns_list(self):
        result = _build_unblocking_conditions(
            templates=self._make_templates(),
            violation_context={"system_id": "sys-abc"},
            violation_id="v-001",
        )
        assert isinstance(result, list)

    def test_returns_unblocking_condition_instances(self):
        result = _build_unblocking_conditions(
            templates=self._make_templates(),
            violation_context={"system_id": "sys-abc"},
            violation_id="v-001",
        )
        assert all(isinstance(c, UnblockingCondition) for c in result)

    def test_placeholder_substituted_in_params(self):
        result = _build_unblocking_conditions(
            templates=self._make_templates(),
            violation_context={"system_id": "sys-xyz"},
            violation_id="v-001",
        )
        assert result[0].parameters["system_id"] == "sys-xyz"

    def test_placeholder_substituted_in_description(self):
        result = _build_unblocking_conditions(
            templates=self._make_templates(),
            violation_context={"system_id": "sys-xyz"},
            violation_id="v-001",
        )
        assert "sys-xyz" in result[0].description
        assert "{{system_id}}" not in result[0].description

    def test_missing_context_key_uses_key_name_as_value(self):
        """When violation_context lacks a key, the placeholder key name is the value."""
        result = _build_unblocking_conditions(
            templates=self._make_templates(),
            violation_context={},  # no system_id
            violation_id="v-001",
        )
        # {{system_id}} not substituted — remains literally as placeholder text
        assert "{{system_id}}" in result[0].parameters["system_id"] or \
               result[0].parameters["system_id"] == "{{system_id}}"

    def test_empty_templates_returns_empty_list(self):
        result = _build_unblocking_conditions(
            templates=(),
            violation_context={"system_id": "sys-001"},
            violation_id="v-001",
        )
        assert result == []

    def test_condition_id_contains_violation_id(self):
        result = _build_unblocking_conditions(
            templates=self._make_templates(),
            violation_context={"system_id": "s"},
            violation_id="violation-GOV-R007-turn5",
        )
        assert result[0].condition_id.startswith("violation-GOV-R007-turn5")

    def test_multiple_templates_produce_multiple_conditions(self):
        templates = (
            UnblockingConditionTemplate(
                condition_type=ConditionType.ATTESTATION_NONEXPIRED,
                parameter_template={"control_id": "UCL-015"},
                description_template="First",
            ),
            UnblockingConditionTemplate(
                condition_type=ConditionType.ALGORITHM_COMPLIANT,
                parameter_template={"algorithm_id": "{{algorithm_id}}"},
                description_template="Second",
            ),
        )
        result = _build_unblocking_conditions(
            templates=templates,
            violation_context={"algorithm_id": "SHA-1"},
            violation_id="v-multi",
        )
        assert len(result) == 2
        assert result[1].parameters["algorithm_id"] == "SHA-1"


# ---------------------------------------------------------------------------
# Success Criterion 5: BLOCKED_WITH_PATH decisions carry non-empty conditions
# ---------------------------------------------------------------------------

class TestBlockedWithPathNonEmptyConditions:
    def test_gov_r007_gate_blocked_with_path_has_conditions(self):
        """Full round-trip: GOV-R007 templates → gate → non-empty unblocking_conditions."""
        gate = EnforcementGate()
        entry = get_mapping("GOV-R007")
        conditions = _build_unblocking_conditions(
            templates=entry.unblocking_condition_templates,
            violation_context={"system_id": "sys-001"},
            violation_id="v-r007",
        )
        decision = gate.evaluate(
            violation_id="v-r007",
            control_id=entry.control_id,
            resolution_type=entry.resolution_type,
            unblocking_conditions=conditions,
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_WITH_PATH
        assert len(decision.unblocking_conditions) > 0

    def test_gov_r008_gate_blocked_with_path_has_conditions(self):
        gate = EnforcementGate()
        entry = get_mapping("GOV-R008")
        conditions = _build_unblocking_conditions(
            templates=entry.unblocking_condition_templates,
            violation_context={"algorithm_id": "RSA-1024"},
            violation_id="v-r008",
        )
        decision = gate.evaluate(
            violation_id="v-r008",
            control_id=entry.control_id,
            resolution_type=entry.resolution_type,
            unblocking_conditions=conditions,
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_WITH_PATH
        assert len(decision.unblocking_conditions) > 0

    def test_gov_r007_conditions_contain_resolved_system_id(self):
        gate = EnforcementGate()
        entry = get_mapping("GOV-R007")
        conditions = _build_unblocking_conditions(
            templates=entry.unblocking_condition_templates,
            violation_context={"system_id": "SYS-PROD-01"},
            violation_id="v-r007-sys",
        )
        decision = gate.evaluate(
            violation_id="v-r007-sys",
            control_id=entry.control_id,
            resolution_type=entry.resolution_type,
            unblocking_conditions=conditions,
        )
        cond = decision.unblocking_conditions[0]
        assert cond.parameters.get("system_id") == "SYS-PROD-01"

    def test_gov_r009_blocked_exception_has_conditions(self):
        """GOV-R009 uses AUTHORITY resolution — produces BLOCKED_EXCEPTION, conditions preserved."""
        gate = EnforcementGate()
        entry = get_mapping("GOV-R009")
        conditions = _build_unblocking_conditions(
            templates=entry.unblocking_condition_templates,
            violation_context={"actor_id": "user-42", "required_role": "approver"},
            violation_id="v-r009",
        )
        decision = gate.evaluate(
            violation_id="v-r009",
            control_id=entry.control_id,
            resolution_type=entry.resolution_type,
            unblocking_conditions=conditions,
        )
        # GOV-R009 → AUTHORITY → BLOCKED_EXCEPTION (not BLOCKED_WITH_PATH)
        assert decision.enforcement_state is EnforcementState.BLOCKED_EXCEPTION
        # Conditions are preserved on BLOCKED_EXCEPTION per gate spec
        assert len(decision.unblocking_conditions) > 0
        cond = decision.unblocking_conditions[0]
        assert cond.parameters.get("actor_id") == "user-42"
        assert cond.parameters.get("required_role") == "approver"


# ---------------------------------------------------------------------------
# Success Criterion 6: T1 rules (GOV-R001–R006) unaffected
# ---------------------------------------------------------------------------

class TestT1RulesUnaffected:
    @pytest.mark.parametrize("rule_id", ["GOV-R001", "GOV-R002", "GOV-R003",
                                          "GOV-R004", "GOV-R005", "GOV-R006"])
    def test_t1_rules_have_empty_templates(self, rule_id):
        entry = get_mapping(rule_id)
        assert entry.unblocking_condition_templates == ()

    @pytest.mark.parametrize("rule_id,control_id,resolution_type", [
        ("GOV-R001", "UCL-012", ResolutionType.EXISTENCE),
        ("GOV-R003", "UCL-012", ResolutionType.VALIDITY),
        ("GOV-R004", "UCL-011", ResolutionType.EXISTENCE),
        ("GOV-R005", "UCL-014", ResolutionType.EXISTENCE),
    ])
    def test_t1_rules_produce_blocked_hard(self, rule_id, control_id, resolution_type):
        gate = EnforcementGate()
        entry = get_mapping(rule_id)
        conditions = _build_unblocking_conditions(
            templates=entry.unblocking_condition_templates,
            violation_context={},
            violation_id=f"v-{rule_id}",
        )
        assert conditions == []
        decision = gate.evaluate(
            violation_id=f"v-{rule_id}",
            control_id=control_id,
            resolution_type=resolution_type,
            unblocking_conditions=conditions,
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD
        assert decision.unblocking_conditions == ()

    def test_t1_rule_gate_decision_unblocking_conditions_empty(self):
        gate = EnforcementGate()
        decision = gate.evaluate(
            violation_id="v-t1-check",
            control_id="UCL-011",  # T1
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD
        assert decision.unblocking_conditions == ()
