"""WQ-UNI-3375 — admission gate + admissibility validator extension (REQ-3375-3)."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.evf.admission_gate import (
    AdmissionWithCalibration,
    ReviewerCalibrationSubCheck,
    SignedField,
    SystemAdmissionResult,
    evaluate_admission_with_calibration,
)
from src.protocols.runtime.evf.admissibility_validator import (
    AdmissibilityWithCalibration,
    EVFAdmissibilityResult,
    ReviewerFieldCalibration,
    attach_reviewer_calibration,
)
from src.protocols.runtime.evf.reviewer_calibration.engine import CalibrationEngine
from src.protocols.runtime.evf.reviewer_calibration.schema import (
    CalibrationState,
    EvidenceKind,
    ReviewerCalibrationEntry,
)
from src.protocols.runtime.evf.reviewer_calibration.store import ReviewerCalibrationStore


# ----- helpers --------------------------------------------------------------


def _engine_with(state: CalibrationState, reviewer_id="r1", decision_class="dc"):
    store = ReviewerCalibrationStore()
    if state is not CalibrationState.UNTESTED:
        store.append(
            ReviewerCalibrationEntry(
                reviewer_id=reviewer_id,
                decision_class=decision_class,
                calibration_state=state,
                evidence_kind=EvidenceKind.TRAINING,
                evidence_ref="ref",
                recorded_at=datetime.now(timezone.utc).isoformat(),
            )
        )
    return CalibrationEngine(store=store, stale_after_seconds=10_000)


def _admission_pass() -> SystemAdmissionResult:
    return SystemAdmissionResult(
        per_system_results=[],
        org_wide_result=None,
        fria_constraint_records=(),
        admission_allowed=True,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
    )


def _gate_returning(result: SystemAdmissionResult) -> MagicMock:
    gate = MagicMock()
    gate.evaluate.return_value = result
    return gate


# ----- admission_gate extension --------------------------------------------


def test_calibration_non_blocking_by_default_passes_admission():
    gate = _gate_returning(_admission_pass())
    engine = _engine_with(CalibrationState.DECALIBRATED)
    fields = (SignedField(field_id="f1", reviewer_id="r1", decision_class="dc"),)

    combined = evaluate_admission_with_calibration(
        gate=gate,
        record=SimpleNamespace(),
        signed_fields=fields,
        calibration_engine=engine,
    )
    assert isinstance(combined, AdmissionWithCalibration)
    assert combined.calibration_admission_allowed is True
    assert combined.calibration_sub_checks[0].evaluation.state is CalibrationState.DECALIBRATED
    assert combined.calibration_sub_checks[0].blocking is False


def test_calibration_blocking_when_decision_class_enrolled():
    gate = _gate_returning(_admission_pass())
    engine = _engine_with(CalibrationState.DECALIBRATED)
    fields = (SignedField(field_id="f1", reviewer_id="r1", decision_class="dc"),)

    combined = evaluate_admission_with_calibration(
        gate=gate,
        record=SimpleNamespace(),
        signed_fields=fields,
        calibration_engine=engine,
        blocking_decision_classes=frozenset({"dc"}),
    )
    assert combined.calibration_admission_allowed is False
    assert combined.calibration_sub_checks[0].blocking is True


def test_calibration_calibrated_field_does_not_block_even_when_enrolled():
    gate = _gate_returning(_admission_pass())
    engine = _engine_with(CalibrationState.CALIBRATED)
    fields = (SignedField(field_id="f1", reviewer_id="r1", decision_class="dc"),)

    combined = evaluate_admission_with_calibration(
        gate=gate,
        record=SimpleNamespace(),
        signed_fields=fields,
        calibration_engine=engine,
        blocking_decision_classes=frozenset({"dc"}),
    )
    assert combined.calibration_admission_allowed is True
    assert combined.calibration_sub_checks[0].blocking is False


def test_existing_admission_failure_propagates():
    failing = SystemAdmissionResult(
        per_system_results=[],
        org_wide_result=None,
        fria_constraint_records=(),
        admission_allowed=False,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
    )
    gate = _gate_returning(failing)
    engine = _engine_with(CalibrationState.CALIBRATED)
    combined = evaluate_admission_with_calibration(
        gate=gate,
        record=SimpleNamespace(),
        signed_fields=(),
        calibration_engine=engine,
    )
    assert combined.calibration_admission_allowed is False


def test_signed_field_dataclass_fields():
    sf = SignedField(field_id="x", reviewer_id="r", decision_class="d")
    assert sf.field_id == "x"
    sub = ReviewerCalibrationSubCheck(
        field_id="x",
        reviewer_id="r",
        decision_class="d",
        evaluation=_engine_with(CalibrationState.CALIBRATED).evaluate("r1", "dc"),
        blocking=False,
    )
    assert sub.field_id == "x"


# ----- admissibility_validator extension -----------------------------------


def _result(admissible: bool) -> EVFAdmissibilityResult:
    return EVFAdmissibilityResult(submission_id="s1", admissible=admissible, trace=())


def test_attach_no_signed_fields_passes_through():
    result = _result(True)
    engine = _engine_with(CalibrationState.CALIBRATED)
    wrapper = attach_reviewer_calibration(
        admissibility=result,
        signed_fields=(),
        calibration_engine=engine,
    )
    assert isinstance(wrapper, AdmissibilityWithCalibration)
    assert wrapper.overall_admissible is True
    assert wrapper.calibration_sub_results == ()


def test_attach_non_blocking_keeps_overall_true():
    result = _result(True)
    engine = _engine_with(CalibrationState.STALE)
    wrapper = attach_reviewer_calibration(
        admissibility=result,
        signed_fields=(("f1", "r1", "dc"),),
        calibration_engine=engine,
    )
    assert wrapper.overall_admissible is True
    assert wrapper.calibration_sub_results[0].blocking is False


def test_attach_blocking_class_flips_overall():
    result = _result(True)
    engine = _engine_with(CalibrationState.STALE)
    wrapper = attach_reviewer_calibration(
        admissibility=result,
        signed_fields=(("f1", "r1", "dc"),),
        calibration_engine=engine,
        blocking_decision_classes=frozenset({"dc"}),
    )
    assert wrapper.overall_admissible is False
    assert wrapper.calibration_sub_results[0].blocking is True


def test_attach_admissibility_false_stays_false():
    result = _result(False)
    engine = _engine_with(CalibrationState.CALIBRATED)
    wrapper = attach_reviewer_calibration(
        admissibility=result,
        signed_fields=(("f1", "r1", "dc"),),
        calibration_engine=engine,
    )
    assert wrapper.overall_admissible is False


def test_reviewer_field_calibration_dataclass_fields():
    engine = _engine_with(CalibrationState.CALIBRATED)
    rfc = ReviewerFieldCalibration(
        field_id="f",
        reviewer_id="r",
        decision_class="d",
        evaluation=engine.evaluate("r1", "dc"),
        blocking=False,
    )
    assert rfc.field_id == "f"
