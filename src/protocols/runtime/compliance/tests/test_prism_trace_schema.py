"""
Tests for PRISM Trace Schema — WQ-UNI-034.

Rewritten: WQ-UNI-183 added consequence_owner/accountable_role/ownership_basis
as mandatory keyword-only arguments to build_prism_trace(). All call sites updated.

Validates all eight admissibility criteria:
  1. Outputs strictly derived from validated inputs.
  2. Outputs are deterministic under identical conditions.
  3. No implicit assumptions or inferred states.
  4. All system states explicitly validated before acceptance.
  5. Missing/unknown/unverifiable data results in failure state.
  6. All outputs include temporal validity context.
  7. Outputs conform to upstream (posture_engine) and downstream (dashboard) contracts.
  8. No downstream dependency may rely on inferred or missing data.
"""

from __future__ import annotations

import re
import uuid

import pytest

from src.protocols.runtime.compliance.prism_trace_schema import (
    FAILURE_CAUSE_EMPTY_FRAMEWORK_IDS,
    FAILURE_CAUSE_MISSING_COVERAGE_SNAPSHOT,
    FAILURE_CAUSE_MISSING_FRAMEWORK_REGISTRY,
    FAILURE_CAUSE_ZERO_TOTAL_CONTROLS,
    PRISM_TRACE_SCHEMA_VERSION,
    PrismEvaluationStep,
    PrismTraceMissingInputError,
    PrismTraceRecord,
    build_prism_trace,
)


# ---------------------------------------------------------------------------
# Ownership triple — all roles must pass validate_role() from role_resolver
# ---------------------------------------------------------------------------
_OWNER = "Engineering"
_ACCOUNTABLE = "Product Steward"
_BASIS = "governance-record"  # non-speculative grounding


# ---------------------------------------------------------------------------
# Fixtures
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


def _build_valid() -> PrismTraceRecord:
    return build_prism_trace(
        framework_ids=["EU_AI_ACT", "ISO_42001", "NIST_RMF"],
        coverage_snapshot=SNAPSHOT,
        framework_registry=REGISTRY,
        window_start=WINDOW_START,
        window_end=WINDOW_END,
        consequence_owner=_OWNER,
        accountable_role=_ACCOUNTABLE,
        ownership_basis=_BASIS,
    )


# ---------------------------------------------------------------------------
# WQ-UNI-183 ownership field tests
# ---------------------------------------------------------------------------

class TestOwnershipFields:
    """Tests for WQ-UNI-183 consequence ownership fields on PrismTraceRecord."""

    def test_ownership_fields_present_on_trace(self):
        """Verify consequence_owner, accountable_role, ownership_basis are on the record."""
        trace = _build_valid()
        assert trace.consequence_owner == _OWNER
        assert trace.accountable_role == _ACCOUNTABLE
        assert trace.ownership_basis == _BASIS

    def test_ownership_fields_on_failure_trace(self):
        """Ownership fields are set even when overall verdict is failure."""
        trace = build_prism_trace(
            framework_ids=["UNKNOWN"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert trace.overall_verdict == "failure"
        assert trace.consequence_owner == _OWNER
        assert trace.accountable_role == _ACCOUNTABLE
        assert trace.ownership_basis == _BASIS

    def test_ownership_fields_in_dict_output(self):
        """Ownership fields appear in to_dict() output for downstream consumers."""
        trace = _build_valid()
        d = trace.to_dict()
        assert d["consequence_owner"] == _OWNER
        assert d["accountable_role"] == _ACCOUNTABLE
        assert d["ownership_basis"] == _BASIS

    def test_missing_consequence_owner_raises(self):
        """Omitting consequence_owner raises ValueError."""
        with pytest.raises(ValueError, match="consequence_owner is required"):
            build_prism_trace(
                framework_ids=["EU_AI_ACT"],
                coverage_snapshot=SNAPSHOT,
                framework_registry=REGISTRY,
                window_start=WINDOW_START,
                window_end=WINDOW_END,
                accountable_role=_ACCOUNTABLE,
                ownership_basis=_BASIS,
            )

    def test_missing_accountable_role_raises(self):
        """Omitting accountable_role raises ValueError."""
        with pytest.raises(ValueError, match="accountable_role is required"):
            build_prism_trace(
                framework_ids=["EU_AI_ACT"],
                coverage_snapshot=SNAPSHOT,
                framework_registry=REGISTRY,
                window_start=WINDOW_START,
                window_end=WINDOW_END,
                consequence_owner=_OWNER,
                ownership_basis=_BASIS,
            )

    def test_missing_ownership_basis_raises(self):
        """Omitting ownership_basis raises ValueError."""
        with pytest.raises(ValueError, match="ownership_basis is required"):
            build_prism_trace(
                framework_ids=["EU_AI_ACT"],
                coverage_snapshot=SNAPSHOT,
                framework_registry=REGISTRY,
                window_start=WINDOW_START,
                window_end=WINDOW_END,
                consequence_owner=_OWNER,
                accountable_role=_ACCOUNTABLE,
            )

    def test_ownership_basis_rejects_speculative_language(self):
        """ownership_basis containing speculative phrases raises ValueError."""
        with pytest.raises(ValueError, match="speculative language"):
            build_prism_trace(
                framework_ids=["EU_AI_ACT"],
                coverage_snapshot=SNAPSHOT,
                framework_registry=REGISTRY,
                window_start=WINDOW_START,
                window_end=WINDOW_END,
                consequence_owner=_OWNER,
                accountable_role=_ACCOUNTABLE,
                ownership_basis="likely owned by the submitter",  # contains "likely"
            )

    def test_ownership_basis_accepts_non_speculative_basis(self):
        """Non-speculative ownership_basis is accepted and propagated."""
        trace = build_prism_trace(
            framework_ids=["EU_AI_ACT"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis="EU AI Act Art. 9 governance record",
        )
        assert trace.ownership_basis == "EU AI Act Art. 9 governance record"


# ---------------------------------------------------------------------------
# Criterion 5 — missing/unverifiable data results in failure state
# ---------------------------------------------------------------------------

class TestFailureStates:
    def test_empty_framework_ids_raises(self):
        """Criterion 5: empty framework_ids is unverifiable — must raise."""
        with pytest.raises(PrismTraceMissingInputError):
            build_prism_trace(
                framework_ids=[],
                coverage_snapshot=SNAPSHOT,
                framework_registry=REGISTRY,
                window_start=WINDOW_START,
                window_end=WINDOW_END,
                consequence_owner=_OWNER,
                accountable_role=_ACCOUNTABLE,
                ownership_basis=_BASIS,
            )

    def test_none_framework_ids_raises(self):
        """Criterion 5: None framework_ids is unverifiable — must raise."""
        with pytest.raises((PrismTraceMissingInputError, TypeError)):
            build_prism_trace(
                framework_ids=None,  # type: ignore[arg-type]
                coverage_snapshot=SNAPSHOT,
                framework_registry=REGISTRY,
                window_start=WINDOW_START,
                window_end=WINDOW_END,
                consequence_owner=_OWNER,
                accountable_role=_ACCOUNTABLE,
                ownership_basis=_BASIS,
            )

    def test_missing_registry_entry_produces_failure_step(self):
        """Criterion 5: framework absent from registry → failure step, not silent skip."""
        trace = build_prism_trace(
            framework_ids=["UNKNOWN_FW"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert trace.overall_verdict == "failure"
        assert trace.failure_cause == FAILURE_CAUSE_MISSING_FRAMEWORK_REGISTRY
        assert trace.is_replayable is False
        step = trace.steps[0]
        assert step.verdict == "failure"
        assert step.failure_cause == FAILURE_CAUSE_MISSING_FRAMEWORK_REGISTRY
        assert step.input_covered == -1
        assert step.input_total == -1
        assert step.framework_name == ""

    def test_missing_coverage_snapshot_entry_produces_failure_step(self):
        """Criterion 5: framework absent from coverage_snapshot → failure step."""
        trace = build_prism_trace(
            framework_ids=["EU_AI_ACT"],
            coverage_snapshot={},
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert trace.overall_verdict == "failure"
        assert trace.failure_cause == FAILURE_CAUSE_MISSING_COVERAGE_SNAPSHOT
        assert trace.is_replayable is False
        step = trace.steps[0]
        assert step.verdict == "failure"
        assert step.failure_cause == FAILURE_CAUSE_MISSING_COVERAGE_SNAPSHOT

    def test_zero_total_controls_produces_failure_step(self):
        """Criterion 5: total_controls=0 is unverifiable — must produce failure step."""
        snapshot = {"EU_AI_ACT": {"covered": 0, "total": 0, "status": "COMPLIANT"}}
        trace = build_prism_trace(
            framework_ids=["EU_AI_ACT"],
            coverage_snapshot=snapshot,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert trace.overall_verdict == "failure"
        assert trace.failure_cause == FAILURE_CAUSE_ZERO_TOTAL_CONTROLS
        step = trace.steps[0]
        assert step.output_coverage_pct == -1.0
        assert step.verdict == "failure"

    def test_partial_failure_sets_overall_to_failure(self):
        """Criterion 5: one failing step contaminates the overall verdict."""
        snapshot = dict(SNAPSHOT)
        snapshot["EU_AI_ACT"] = {"covered": 0, "total": 0, "status": "COMPLIANT"}
        trace = build_prism_trace(
            framework_ids=["EU_AI_ACT", "ISO_42001"],
            coverage_snapshot=snapshot,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert trace.overall_verdict == "failure"
        assert trace.is_replayable is False
        verdicts = [s.verdict for s in trace.steps]
        assert "failure" in verdicts
        assert "pass" in verdicts


# ---------------------------------------------------------------------------
# Criterion 1, 2, 3 — outputs derived from inputs, deterministic, no inference
# ---------------------------------------------------------------------------

class TestOutputDeterminism:
    def test_coverage_pct_derived_from_inputs(self):
        """Criterion 1: coverage_pct is exactly covered/total*100, not inferred."""
        trace = _build_valid()
        eu_step = next(s for s in trace.steps if s.framework_id == "EU_AI_ACT")
        assert eu_step.output_coverage_pct == round((38 / 40) * 100.0, 2)

    def test_output_status_equals_input_status(self):
        """Criterion 3: output_status is validated input_status — not inferred."""
        trace = _build_valid()
        for step in trace.steps:
            snap = SNAPSHOT[step.framework_id]
            assert step.output_status == snap["status"]

    def test_step_sequence_is_monotonic(self):
        """Criterion 2: step_sequence is 1-indexed and monotonically increasing."""
        trace = _build_valid()
        sequences = [s.step_sequence for s in trace.steps]
        assert sequences == list(range(1, len(trace.steps) + 1))

    def test_identical_inputs_produce_identical_outputs(self):
        """
        Criterion 2: determinism — two calls with identical inputs produce
        structurally identical outputs (modulo timestamps and report_id).
        """
        report_id = str(uuid.uuid4())
        t1 = build_prism_trace(
            framework_ids=["EU_AI_ACT"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            report_id=report_id,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        t2 = build_prism_trace(
            framework_ids=["EU_AI_ACT"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            report_id=report_id,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert t1.trace_id == t2.trace_id
        assert t1.report_id == t2.report_id
        assert t1.overall_verdict == t2.overall_verdict
        assert t1.is_replayable == t2.is_replayable
        assert t1.schema_version == t2.schema_version
        step1 = t1.steps[0]
        step2 = t2.steps[0]
        assert step1.framework_id == step2.framework_id
        assert step1.input_covered == step2.input_covered
        assert step1.input_total == step2.input_total
        assert step1.output_coverage_pct == step2.output_coverage_pct
        assert step1.verdict == step2.verdict

    def test_framework_ids_requested_is_exact_copy_of_input(self):
        """Criterion 3: framework_ids_requested is the exact input list, never inferred."""
        ids = ["EU_AI_ACT", "NIST_RMF"]
        trace = build_prism_trace(
            framework_ids=ids,
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert list(trace.framework_ids_requested) == ids


# ---------------------------------------------------------------------------
# Criterion 4 — all system states explicitly validated
# ---------------------------------------------------------------------------

class TestExplicitValidation:
    def test_all_valid_inputs_produce_pass_steps(self):
        """Criterion 4: when all inputs are valid, all steps pass."""
        trace = _build_valid()
        assert all(s.verdict == "pass" for s in trace.steps)
        assert trace.overall_verdict == "pass"
        assert trace.is_replayable is True

    def test_step_count_matches_framework_ids(self):
        """Criterion 4: exactly one step per framework_id — no implicit merging."""
        ids = ["EU_AI_ACT", "ISO_42001"]
        trace = build_prism_trace(
            framework_ids=ids,
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert len(trace.steps) == len(ids)
        step_fids = [s.framework_id for s in trace.steps]
        assert step_fids == ids


# ---------------------------------------------------------------------------
# Criterion 6 — temporal validity context on all outputs
# ---------------------------------------------------------------------------

class TestTemporalValidity:
    def test_temporal_context_present_on_trace(self):
        """Criterion 6: PrismTraceRecord carries temporal_context field."""
        trace = _build_valid()
        assert trace.temporal_context == f"{WINDOW_START} / {WINDOW_END}"
        assert trace.window_start == WINDOW_START
        assert trace.window_end == WINDOW_END

    def test_generated_at_is_iso8601(self):
        """Criterion 6: generated_at is a valid ISO8601 UTC timestamp."""
        trace = _build_valid()
        assert ISO8601_RE.match(trace.generated_at)

    def test_each_step_has_step_timestamp(self):
        """Criterion 6: every step carries its own ISO8601 step_timestamp."""
        trace = _build_valid()
        for step in trace.steps:
            assert ISO8601_RE.match(step.step_timestamp)

    def test_failure_step_also_has_step_timestamp(self):
        """Criterion 6: temporal validity applies even to failure steps."""
        trace = build_prism_trace(
            framework_ids=["UNKNOWN"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert ISO8601_RE.match(trace.steps[0].step_timestamp)


# ---------------------------------------------------------------------------
# Criterion 7 — schema contract conformance
# ---------------------------------------------------------------------------

class TestSchemaContractConformance:
    def test_schema_version_is_locked(self):
        """Criterion 7: schema_version field locks the producer/consumer contract."""
        trace = _build_valid()
        assert trace.schema_version == PRISM_TRACE_SCHEMA_VERSION
        assert trace.schema_version == "1.0"

    def test_trace_id_format(self):
        """Criterion 7: trace_id format is 'prism:{report_id}'."""
        report_id = str(uuid.uuid4())
        trace = build_prism_trace(
            framework_ids=["EU_AI_ACT"],
            coverage_snapshot=SNAPSHOT,
            framework_registry=REGISTRY,
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            report_id=report_id,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert trace.trace_id == f"prism:{report_id}"
        assert trace.report_id == report_id

    def test_to_dict_is_json_safe(self):
        """Criterion 7: to_dict() produces a structure compatible with dashboard contract."""
        trace = _build_valid()
        d = trace.to_dict()
        assert isinstance(d["framework_ids_requested"], list)
        assert isinstance(d["steps"], list)
        assert all(isinstance(s, dict) for s in d["steps"])
        for s in d["steps"]:
            assert "framework_id" in s
            assert "output_coverage_pct" in s
            assert "verdict" in s
            assert "step_timestamp" in s

    def test_step_dict_fields_match_posture_engine_shapes(self):
        """Criterion 7: step fields align with FrameworkPosture fields in posture_engine."""
        trace = _build_valid()
        eu_step = next(s for s in trace.steps if s.framework_id == "EU_AI_ACT")
        assert eu_step.input_covered == 38
        assert eu_step.input_total == 40
        assert eu_step.output_coverage_pct == 95.0
        assert eu_step.output_status == "COMPLIANT"
        assert eu_step.framework_name == "EU AI Act"


# ---------------------------------------------------------------------------
# Criterion 8 — no downstream dependency on inferred or missing data
# ---------------------------------------------------------------------------

class TestNoInferredDataDownstream:
    def test_failure_step_sentinel_values_prevent_downstream_use(self):
        """
        Criterion 8: failure steps carry sentinel values (-1, -1.0, "")
        so downstream consumers cannot accidentally use partial data as valid.
        """
        trace = build_prism_trace(
            framework_ids=["MISSING"],
            coverage_snapshot={},
            framework_registry={},
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        step = trace.steps[0]
        assert step.input_covered == -1
        assert step.input_total == -1
        assert step.output_coverage_pct == -1.0
        assert step.output_status == ""
        assert step.framework_name == ""

    def test_is_replayable_false_signals_unreliable_trace(self):
        """
        Criterion 8: is_replayable=False is the machine-readable signal that
        downstream replay cannot rely on this trace.
        """
        trace = build_prism_trace(
            framework_ids=["BAD"],
            coverage_snapshot={},
            framework_registry={},
            window_start=WINDOW_START,
            window_end=WINDOW_END,
            consequence_owner=_OWNER,
            accountable_role=_ACCOUNTABLE,
            ownership_basis=_BASIS,
        )
        assert trace.is_replayable is False

    def test_valid_trace_is_replayable(self):
        """Criterion 8: a fully valid trace sets is_replayable=True for downstream use."""
        trace = _build_valid()
        assert trace.is_replayable is True
        assert trace.failure_cause is None