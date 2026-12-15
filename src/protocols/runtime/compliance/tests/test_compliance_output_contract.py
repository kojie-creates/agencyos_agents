"""
Tests for Compliance Output Contract — WQ-UNI-035.

Validates all eight admissibility criteria through ComplianceOutputEnvelope:
  1. Outputs strictly derived from validated inputs and execution paths.
  2. Outputs are deterministic and reproducible under identical conditions.
  3. No implicit assumptions or inferred states in final outputs.
  4. All system states explicitly validated before being accepted.
  5. Any missing, unknown, or unverifiable data results in a failure state.
  6. All outputs include temporal validity context where applicable.
  7. Outputs conform to upstream (prism_trace_schema) and downstream
     (dashboard /api/prism) schema contracts.
  8. No downstream system dependency may rely on inferred or missing data.
"""

from __future__ import annotations

import re
import uuid

import pytest

from src.protocols.runtime.compliance.compliance_output_contract import (
    COMPLIANCE_OUTPUT_CONTRACT_VERSION,
    STANDARD_FIELDS,
    ComplianceOutputEnvelope,
    ComplianceOutputField,
    ContractViolationError,
    StandardFrameworkRecord,
    build_output_envelope,
    validate_output_envelope,
)
from src.protocols.runtime.compliance.prism_trace_schema import (
    PRISM_TRACE_SCHEMA_VERSION,
    build_prism_trace,
)


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

REGISTRY = {
    "EU_AI_ACT": {"name": "EU AI Act"},
    "ISO_42001": {"name": "ISO 42001"},
    "NIST_RMF": {"name": "NIST RMF"},
}

SNAPSHOT = {
    "EU_AI_ACT": {"covered": 38, "total": 40, "status": "COMPLIANT"},
    "ISO_42001": {"covered": 22, "total": 35, "status": "UNDER_REVIEW"},
    "NIST_RMF": {"covered": 10, "total": 30, "status": "NON_COMPLIANT"},
}

WINDOW_START = "2026-04-14T00:00:00+00:00"
WINDOW_END = "2026-04-14T23:59:59+00:00"

ISO8601_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def _valid_trace(framework_ids=None, report_id=None):
    return build_prism_trace(
        framework_ids=framework_ids or ["EU_AI_ACT", "ISO_42001", "NIST_RMF"],
        coverage_snapshot=SNAPSHOT,
        framework_registry=REGISTRY,
        window_start=WINDOW_START,
        window_end=WINDOW_END,
        report_id=report_id,
        consequence_owner="engineering",
        accountable_role="architect",
        ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
    )


def _valid_envelope(framework_ids=None, report_id=None):
    return build_output_envelope(_valid_trace(framework_ids=framework_ids, report_id=report_id))


# ---------------------------------------------------------------------------
# Contract version and schema lock (criterion 7)
# ---------------------------------------------------------------------------

class TestContractVersionLock:
    def test_contract_version_is_locked(self):
        """Criterion 7: contract_version is always COMPLIANCE_OUTPUT_CONTRACT_VERSION."""
        envelope = _valid_envelope()
        assert envelope.contract_version == COMPLIANCE_OUTPUT_CONTRACT_VERSION

    def test_schema_version_matches_upstream(self):
        """Criterion 7: schema_version matches PRISM_TRACE_SCHEMA_VERSION."""
        envelope = _valid_envelope()
        assert envelope.schema_version == PRISM_TRACE_SCHEMA_VERSION
        assert envelope.schema_version == "1.0"

    def test_validate_rejects_wrong_contract_version(self):
        """Criterion 7: validate_output_envelope raises on contract_version mismatch."""
        envelope = _valid_envelope()
        bad = ComplianceOutputEnvelope(
            contract_version="9.9",
            report_id=envelope.report_id,
            trace_id=envelope.trace_id,
            generated_at=envelope.generated_at,
            window_start=envelope.window_start,
            window_end=envelope.window_end,
            temporal_context=envelope.temporal_context,
            overall_verdict=envelope.overall_verdict,
            is_replayable=envelope.is_replayable,
            frameworks=envelope.frameworks,
            schema_version=envelope.schema_version,
            failure_cause=envelope.failure_cause,
        )
        with pytest.raises(ContractViolationError, match="contract_version mismatch"):
            validate_output_envelope(bad)

    def test_validate_rejects_wrong_schema_version(self):
        """Criterion 7: validate_output_envelope raises on schema_version mismatch."""
        envelope = _valid_envelope()
        bad = ComplianceOutputEnvelope(
            contract_version=envelope.contract_version,
            report_id=envelope.report_id,
            trace_id=envelope.trace_id,
            generated_at=envelope.generated_at,
            window_start=envelope.window_start,
            window_end=envelope.window_end,
            temporal_context=envelope.temporal_context,
            overall_verdict=envelope.overall_verdict,
            is_replayable=envelope.is_replayable,
            frameworks=envelope.frameworks,
            schema_version="9.9",
            failure_cause=envelope.failure_cause,
        )
        with pytest.raises(ContractViolationError, match="schema_version mismatch"):
            validate_output_envelope(bad)


# ---------------------------------------------------------------------------
# Criterion 1 — outputs strictly derived from validated inputs
# ---------------------------------------------------------------------------

class TestOutputsDerivedFromInputs:
    def test_report_id_matches_upstream_trace(self):
        """Criterion 1: report_id is taken directly from PrismTraceRecord."""
        report_id = str(uuid.uuid4())
        trace = _valid_trace(report_id=report_id)
        envelope = build_output_envelope(trace)
        assert envelope.report_id == trace.report_id
        assert envelope.report_id == report_id

    def test_trace_id_matches_upstream_trace(self):
        """Criterion 1: trace_id is taken directly from PrismTraceRecord."""
        trace = _valid_trace()
        envelope = build_output_envelope(trace)
        assert envelope.trace_id == trace.trace_id

    def test_framework_fields_match_trace_steps(self):
        """Criterion 1: all StandardFrameworkRecord fields mirror PrismEvaluationStep."""
        trace = _valid_trace(framework_ids=["EU_AI_ACT"])
        envelope = build_output_envelope(trace)
        assert len(envelope.frameworks) == 1
        fw = envelope.frameworks[0]
        step = trace.steps[0]
        assert fw.framework_id == step.framework_id
        assert fw.framework_name == step.framework_name
        assert fw.input_covered == step.input_covered
        assert fw.input_total == step.input_total
        assert fw.output_coverage_pct == step.output_coverage_pct
        assert fw.output_status == step.output_status
        assert fw.verdict == step.verdict
        assert fw.failure_cause == step.failure_cause
        assert fw.step_timestamp == step.step_timestamp
        assert fw.step_sequence == step.step_sequence

    def test_overall_verdict_matches_trace(self):
        """Criterion 1: overall_verdict is derived from PrismTraceRecord, not recomputed."""
        trace = _valid_trace()
        envelope = build_output_envelope(trace)
        assert envelope.overall_verdict == trace.overall_verdict

    def test_is_replayable_matches_trace(self):
        """Criterion 1: is_replayable is taken directly from PrismTraceRecord."""
        trace = _valid_trace()
        envelope = build_output_envelope(trace)
        assert envelope.is_replayable == trace.is_replayable


# ---------------------------------------------------------------------------
# Criterion 2 — deterministic and reproducible
# ---------------------------------------------------------------------------

class TestDeterminism:
    def test_identical_inputs_produce_identical_envelopes(self):
        """Criterion 2: same trace → same envelope (structural equality)."""
        report_id = str(uuid.uuid4())
        t1 = _valid_trace(report_id=report_id)
        t2 = _valid_trace(report_id=report_id)
        e1 = build_output_envelope(t1)
        e2 = build_output_envelope(t2)
        # Structural fields must be identical
        assert e1.contract_version == e2.contract_version
        assert e1.report_id == e2.report_id
        assert e1.trace_id == e2.trace_id
        assert e1.overall_verdict == e2.overall_verdict
        assert e1.is_replayable == e2.is_replayable
        assert e1.schema_version == e2.schema_version
        assert len(e1.frameworks) == len(e2.frameworks)
        for fw1, fw2 in zip(e1.frameworks, e2.frameworks):
            assert fw1.framework_id == fw2.framework_id
            assert fw1.output_coverage_pct == fw2.output_coverage_pct
            assert fw1.verdict == fw2.verdict

    def test_to_dict_is_deterministic(self):
        """Criterion 2: to_dict() on same envelope is structurally deterministic."""
        report_id = str(uuid.uuid4())
        e1 = _valid_envelope(report_id=report_id)
        e2 = _valid_envelope(report_id=report_id)
        d1 = e1.to_dict()
        d2 = e2.to_dict()
        assert d1["report_id"] == d2["report_id"]
        assert d1["overall_verdict"] == d2["overall_verdict"]
        assert d1["is_replayable"] == d2["is_replayable"]


# ---------------------------------------------------------------------------
# Criterion 3 — no implicit assumptions or inferred states
# ---------------------------------------------------------------------------

class TestNoInference:
    def test_failure_step_output_status_is_sentinel(self):
        """Criterion 3: failure steps carry empty output_status, not inferred status."""
        trace = build_prism_trace(
            framework_ids=["UNKNOWN"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        fw = envelope.frameworks[0]
        assert fw.verdict == "failure"
        assert fw.output_status == ""

    def test_failure_step_framework_name_is_sentinel(self):
        """Criterion 3: missing registry → framework_name is '' not inferred."""
        trace = build_prism_trace(
            framework_ids=["UNKNOWN"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        assert envelope.frameworks[0].framework_name == ""

    def test_framework_ids_not_reordered(self):
        """Criterion 3: framework order in envelope matches input order exactly."""
        ids = ["NIST_RMF", "EU_AI_ACT"]
        envelope = _valid_envelope(framework_ids=ids)
        assert [fw.framework_id for fw in envelope.frameworks] == ids


# ---------------------------------------------------------------------------
# Criterion 4 — all system states explicitly validated
# ---------------------------------------------------------------------------

class TestExplicitValidation:
    def test_validate_rejects_empty_report_id(self):
        """Criterion 4: empty report_id is rejected by validate_output_envelope."""
        envelope = _valid_envelope()
        bad = ComplianceOutputEnvelope(
            contract_version=envelope.contract_version,
            report_id="",
            trace_id=envelope.trace_id,
            generated_at=envelope.generated_at,
            window_start=envelope.window_start,
            window_end=envelope.window_end,
            temporal_context=envelope.temporal_context,
            overall_verdict=envelope.overall_verdict,
            is_replayable=envelope.is_replayable,
            frameworks=envelope.frameworks,
            schema_version=envelope.schema_version,
            failure_cause=envelope.failure_cause,
        )
        with pytest.raises(ContractViolationError, match="report_id"):
            validate_output_envelope(bad)

    def test_validate_rejects_unknown_overall_verdict(self):
        """Criterion 4: overall_verdict must be 'pass' or 'failure'."""
        envelope = _valid_envelope()
        bad = ComplianceOutputEnvelope(
            contract_version=envelope.contract_version,
            report_id=envelope.report_id,
            trace_id=envelope.trace_id,
            generated_at=envelope.generated_at,
            window_start=envelope.window_start,
            window_end=envelope.window_end,
            temporal_context=envelope.temporal_context,
            overall_verdict="unknown",
            is_replayable=envelope.is_replayable,
            frameworks=envelope.frameworks,
            schema_version=envelope.schema_version,
            failure_cause=envelope.failure_cause,
        )
        with pytest.raises(ContractViolationError, match="overall_verdict"):
            validate_output_envelope(bad)

    def test_validate_rejects_empty_frameworks(self):
        """Criterion 4: empty frameworks tuple is rejected."""
        envelope = _valid_envelope()
        bad = ComplianceOutputEnvelope(
            contract_version=envelope.contract_version,
            report_id=envelope.report_id,
            trace_id=envelope.trace_id,
            generated_at=envelope.generated_at,
            window_start=envelope.window_start,
            window_end=envelope.window_end,
            temporal_context=envelope.temporal_context,
            overall_verdict=envelope.overall_verdict,
            is_replayable=envelope.is_replayable,
            frameworks=(),
            schema_version=envelope.schema_version,
            failure_cause=envelope.failure_cause,
        )
        with pytest.raises(ContractViolationError, match="frameworks list is empty"):
            validate_output_envelope(bad)

    def test_validate_passes_for_valid_envelope(self):
        """Criterion 4: valid envelope passes validation without raising."""
        envelope = _valid_envelope()
        # Must not raise
        validate_output_envelope(envelope)

    def test_build_output_envelope_rejects_non_trace(self):
        """Criterion 4: build_output_envelope raises TypeError for non-PrismTraceRecord."""
        with pytest.raises(TypeError):
            build_output_envelope({"fake": "data"})  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Criterion 5 — missing data results in failure state
# ---------------------------------------------------------------------------

class TestMissingDataFailureState:
    def test_missing_registry_entry_propagates_as_failure(self):
        """Criterion 5: missing framework_registry entry → failure step in envelope."""
        trace = build_prism_trace(
            framework_ids=["MISSING_FW"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        assert envelope.overall_verdict == "failure"
        assert envelope.is_replayable is False
        fw = envelope.frameworks[0]
        assert fw.verdict == "failure"
        assert fw.failure_cause is not None

    def test_missing_coverage_snapshot_propagates_as_failure(self):
        """Criterion 5: missing coverage_snapshot entry → failure step in envelope."""
        trace = build_prism_trace(
            framework_ids=["EU_AI_ACT"],
            coverage_snapshot={},
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        assert envelope.overall_verdict == "failure"
        fw = envelope.frameworks[0]
        assert fw.verdict == "failure"

    def test_zero_total_controls_propagates_as_failure(self):
        """Criterion 5: zero total_controls → failure step with sentinel coverage_pct."""
        trace = build_prism_trace(
            framework_ids=["EU_AI_ACT"],
            coverage_snapshot={"EU_AI_ACT": {"covered": 0, "total": 0, "status": "COMPLIANT"}},
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        assert envelope.overall_verdict == "failure"
        assert envelope.frameworks[0].output_coverage_pct == -1.0

    def test_failure_cause_populated_on_failure(self):
        """Criterion 5: failure_cause on envelope is the first step failure cause."""
        trace = build_prism_trace(
            framework_ids=["BAD"],
            coverage_snapshot={},
            framework_registry={},
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        assert envelope.failure_cause is not None
        assert envelope.failure_cause == trace.failure_cause

    def test_failure_cause_none_on_pass(self):
        """Criterion 5: failure_cause is None when overall_verdict is 'pass'."""
        envelope = _valid_envelope()
        assert envelope.overall_verdict == "pass"
        assert envelope.failure_cause is None


# ---------------------------------------------------------------------------
# Criterion 6 — temporal validity context on all outputs
# ---------------------------------------------------------------------------

class TestTemporalValidity:
    def test_temporal_context_present_and_correct(self):
        """Criterion 6: temporal_context is '{window_start} / {window_end}'."""
        envelope = _valid_envelope()
        expected = f"{WINDOW_START} / {WINDOW_END}"
        assert envelope.temporal_context == expected

    def test_window_start_and_end_present(self):
        """Criterion 6: window_start and window_end are non-empty strings."""
        envelope = _valid_envelope()
        assert envelope.window_start == WINDOW_START
        assert envelope.window_end == WINDOW_END

    def test_generated_at_is_iso8601(self):
        """Criterion 6: generated_at is a valid ISO8601 UTC timestamp."""
        envelope = _valid_envelope()
        assert ISO8601_RE.match(envelope.generated_at)

    def test_each_framework_has_step_timestamp(self):
        """Criterion 6: every StandardFrameworkRecord carries a step_timestamp."""
        envelope = _valid_envelope()
        for fw in envelope.frameworks:
            assert ISO8601_RE.match(fw.step_timestamp)

    def test_failure_step_also_has_step_timestamp(self):
        """Criterion 6: temporal validity applies even to failure steps."""
        trace = build_prism_trace(
            framework_ids=["UNKNOWN"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        assert ISO8601_RE.match(envelope.frameworks[0].step_timestamp)

    def test_validate_rejects_mismatched_temporal_context(self):
        """Criterion 6: temporal_context not matching window_start/end is rejected."""
        envelope = _valid_envelope()
        bad = ComplianceOutputEnvelope(
            contract_version=envelope.contract_version,
            report_id=envelope.report_id,
            trace_id=envelope.trace_id,
            generated_at=envelope.generated_at,
            window_start=envelope.window_start,
            window_end=envelope.window_end,
            temporal_context="wrong / context",
            overall_verdict=envelope.overall_verdict,
            is_replayable=envelope.is_replayable,
            frameworks=envelope.frameworks,
            schema_version=envelope.schema_version,
            failure_cause=envelope.failure_cause,
        )
        with pytest.raises(ContractViolationError, match="temporal_context"):
            validate_output_envelope(bad)


# ---------------------------------------------------------------------------
# Criterion 7 — schema contract conformance (producer/consumer alignment)
# ---------------------------------------------------------------------------

class TestSchemaContractConformance:
    def test_to_dict_contains_all_standard_fields(self):
        """Criterion 7: to_dict() output contains every field in STANDARD_FIELDS."""
        envelope = _valid_envelope()
        d = envelope.to_dict()
        for field_name in STANDARD_FIELDS:
            assert field_name in d, f"STANDARD_FIELDS field '{field_name}' missing from to_dict()"

    def test_framework_records_to_dict_structure(self):
        """Criterion 7: each framework record in to_dict has the expected fields."""
        envelope = _valid_envelope(framework_ids=["EU_AI_ACT"])
        d = envelope.to_dict()
        assert len(d["frameworks"]) == 1
        fw_dict = d["frameworks"][0]
        expected_keys = {
            "framework_id", "framework_name", "input_covered", "input_total",
            "output_coverage_pct", "output_status", "verdict", "failure_cause",
            "step_timestamp", "step_sequence",
        }
        assert expected_keys.issubset(fw_dict.keys())

    def test_standard_fields_registry_completeness(self):
        """Criterion 7: STANDARD_FIELDS covers all ComplianceOutputEnvelope fields."""
        import dataclasses
        envelope_fields = {f.name for f in dataclasses.fields(ComplianceOutputEnvelope)}
        for fname in envelope_fields:
            assert fname in STANDARD_FIELDS, (
                f"Envelope field '{fname}' is not registered in STANDARD_FIELDS"
            )

    def test_all_standard_fields_are_descriptors(self):
        """Criterion 7: every entry in STANDARD_FIELDS is a ComplianceOutputField."""
        for name, descriptor in STANDARD_FIELDS.items():
            assert isinstance(descriptor, ComplianceOutputField), (
                f"STANDARD_FIELDS['{name}'] is not a ComplianceOutputField"
            )
            assert descriptor.name == name

    def test_temporal_fields_marked_in_standard_fields(self):
        """Criterion 7: temporal fields are correctly flagged in STANDARD_FIELDS."""
        temporal_field_names = {
            name for name, desc in STANDARD_FIELDS.items() if desc.temporal
        }
        assert "generated_at" in temporal_field_names
        assert "window_start" in temporal_field_names
        assert "window_end" in temporal_field_names
        assert "temporal_context" in temporal_field_names

    def test_trace_id_format_in_envelope(self):
        """Criterion 7: trace_id format is 'prism:{report_id}' — matches upstream contract."""
        report_id = str(uuid.uuid4())
        envelope = _valid_envelope(report_id=report_id)
        assert envelope.trace_id == f"prism:{report_id}"


# ---------------------------------------------------------------------------
# Criterion 8 — no downstream dependency on inferred or missing data
# ---------------------------------------------------------------------------

class TestNoInferredDataDownstream:
    def test_failure_step_sentinel_values_block_downstream_use(self):
        """
        Criterion 8: failure steps carry sentinel values so downstream consumers
        cannot use partial data as valid.
        """
        trace = build_prism_trace(
            framework_ids=["MISSING"],
            coverage_snapshot={},
            framework_registry={},
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        fw = envelope.frameworks[0]
        assert fw.input_covered == -1
        assert fw.input_total == -1
        assert fw.output_coverage_pct == -1.0
        assert fw.output_status == ""
        assert fw.framework_name == ""

    def test_is_replayable_false_signals_unreliable_envelope(self):
        """
        Criterion 8: is_replayable=False is the machine-readable signal that
        downstream replay cannot rely on this envelope.
        """
        trace = build_prism_trace(
            framework_ids=["BAD"],
            coverage_snapshot={},
            framework_registry={},
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        assert envelope.is_replayable is False

    def test_valid_envelope_is_replayable(self):
        """Criterion 8: a fully valid envelope sets is_replayable=True."""
        envelope = _valid_envelope()
        assert envelope.is_replayable is True
        assert envelope.failure_cause is None

    def test_partial_failure_makes_envelope_not_replayable(self):
        """
        Criterion 8: one failing step makes is_replayable=False even when
        other steps succeeded.
        """
        snapshot = dict(SNAPSHOT)
        snapshot["EU_AI_ACT"] = {"covered": 0, "total": 0, "status": "COMPLIANT"}
        trace = build_prism_trace(
            framework_ids=["EU_AI_ACT", "ISO_42001"],
            coverage_snapshot=snapshot,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for posture trace violations",
        )
        envelope = build_output_envelope(trace)
        assert envelope.is_replayable is False
        verdicts = [fw.verdict for fw in envelope.frameworks]
        assert "failure" in verdicts
        assert "pass" in verdicts
