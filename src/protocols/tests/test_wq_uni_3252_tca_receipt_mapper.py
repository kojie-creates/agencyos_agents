from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact import (
    AccountabilityBinding,
    AccountabilityLevel,
    BoundaryState,
    ConsentForm,
    ConsentRecord,
    ConsentStatus,
    EvidenceStatus,
    TruthRecord,
    TruthStatus,
    compute_consent_content_hash,
    compute_truth_content_hash,
    generate_trust_receipt,
)
from src.protocols.runtime.decision_artifact.accountability import generate_binding
from src.protocols.runtime.decision_artifact.tca_receipt_mapper import build_tca_receipt
from src.protocols.runtime.decision_artifact.truth_record import generate_truth_record


def _truth_record(decision_id: str = "decision-1") -> TruthRecord:
    return generate_truth_record(
        decision_id=decision_id,
        truth_status=TruthStatus.verified,
        evidence_status=EvidenceStatus.present,
        verification_status="verified",
        contradiction_status="none",
        source_refs=("ehr:record-1",),
        evidence_hashes=("a" * 64,),
    )


def _consent_record(decision_id: str = "decision-1") -> ConsentRecord:
    from src.protocols.runtime.decision_artifact import generate_consent_record

    return generate_consent_record(
        decision_id=decision_id,
        consent_id="consent-1",
        subject_id_hash="subject-hash",
        scope="processing_activity:credit-review",
        consent_status=ConsentStatus.valid,
        consent_form=ConsentForm.explicit,
        framework="GDPR",
        authority_basis="data-subject-consent",
        evidence_hash="b" * 64,
        granted_at="2026-05-10T00:00:00+00:00",
    )


def _binding(decision_id: str = "decision-1") -> AccountabilityBinding:
    return generate_binding(
        decision_id=decision_id,
        decision_owner="alice@org",
        approver_id="bob@org",
        accountability_level=AccountabilityLevel.high_impact,
        binding_notes="override approved",
    )


def _base(overrides: dict | None = None) -> dict:
    """Return fresh base kwargs dict, optionally merged with overrides."""
    kw = dict(
        receipt_id="receipt-1",
        decision_id="decision-1",
        action_id="action-1",
        trace_id="trace-1",
        boundary_state=BoundaryState.approve,
        production_event=True,
        simulated=False,
        action_type="credit_decision",
        reason_code="tca_complete",
        decision_outcome="approve",
        artifact_content_hash="e" * 64,
    )
    if overrides:
        kw.update(overrides)
    return kw


class TestBuildTcaReceipt:
    """T/C/A companion-to-trust-receipt mapper tests."""

    def test_full_tca_present(self):
        """All three companion records mapped into receipt hashes."""
        truth = _truth_record()
        consent = _consent_record()
        binding = _binding()

        receipt = build_tca_receipt(
            **_base(),
            truth_record=truth,
            consent_record=consent,
            accountability_binding=binding,
        )

        assert receipt.truth_record_hash is not None
        assert receipt.consent_record_hash is not None
        assert receipt.accountability_hash is not None
        assert receipt.truth_record_hash == compute_truth_content_hash(
            truth.to_dict()
        )
        assert receipt.consent_record_hash == compute_consent_content_hash(
            consent.to_dict()
        )

    def test_full_tca_present_export_hashes_match(self):
        """Export dict contains all three TCA hashes when records present."""
        truth = _truth_record()
        consent = _consent_record()
        binding = _binding()

        receipt = build_tca_receipt(
            **_base(),
            truth_record=truth,
            consent_record=consent,
            accountability_binding=binding,
        )

        exported = receipt.for_export()

        assert "truth_record_hash" in exported
        assert "consent_record_hash" in exported
        assert "accountability_hash" in exported
        assert exported["truth_record_hash"] == truth.for_export()["truth_content_hash"]
        assert (
            exported["consent_record_hash"]
            == consent.for_export()["consent_content_hash"]
        )
        assert (
            exported["accountability_hash"]
            == binding.for_export()["accountability_content_hash"]
        )

    def test_truth_only(self):
        """Only truth record provided; consent and accountability remain None."""
        receipt = build_tca_receipt(
            **_base(),
            truth_record=_truth_record(),
        )

        assert receipt.truth_record_hash is not None
        assert receipt.consent_record_hash is None
        assert receipt.accountability_hash is None

    def test_consent_only(self):
        """Only consent record provided; truth and accountability remain None."""
        receipt = build_tca_receipt(
            **_base(),
            consent_record=_consent_record(),
        )

        assert receipt.consent_record_hash is not None
        assert receipt.truth_record_hash is None
        assert receipt.accountability_hash is None

    def test_accountability_only(self):
        """Only accountability binding provided; truth and consent remain None."""
        receipt = build_tca_receipt(
            **_base(),
            accountability_binding=_binding(),
        )

        assert receipt.accountability_hash is not None
        assert receipt.truth_record_hash is None
        assert receipt.consent_record_hash is None

    def test_no_tca_records(self):
        """No companion records; all three hash fields None (explicit missing)."""
        receipt = build_tca_receipt(**_base())

        assert receipt.truth_record_hash is None
        assert receipt.consent_record_hash is None
        assert receipt.accountability_hash is None

    def test_simulated_receipt(self):
        """Simulated=True, production_event=False accepted."""
        receipt = build_tca_receipt(
            **_base(dict(production_event=False, simulated=True)),
            truth_record=_truth_record(),
        )

        assert receipt.simulated is True
        assert receipt.production_event is False
        assert receipt.truth_record_hash is not None

    def test_production_and_simulated_rejected(self):
        """Both production_event and simulated True raises ValueError."""
        with pytest.raises(ValueError, match="cannot both be true"):
            build_tca_receipt(
                **_base(dict(production_event=True, simulated=True)),
            )

    def test_extra_kwargs_forwarded(self):
        """Additional kwargs like sovereignty_status forwarded to receipt."""
        receipt = build_tca_receipt(
            **_base(),
            sovereignty_status="sovereign",
            resource_pressure_status="normal",
            truth_record=_truth_record(),
        )

        assert receipt.sovereignty_status == "sovereign"
        assert receipt.resource_pressure_status == "normal"

    def test_different_decision_ids_per_record(self):
        """Records keyed by same decision_id; hash fields populated correctly."""
        truth = _truth_record(decision_id="decision-A")
        consent = _consent_record(decision_id="decision-A")
        binding = _binding(decision_id="decision-A")

        receipt = build_tca_receipt(
            **_base(dict(decision_id="decision-A")),
            truth_record=truth,
            consent_record=consent,
            accountability_binding=binding,
        )

        assert receipt.decision_id == "decision-A"
        assert receipt.truth_record_hash is not None
        assert receipt.consent_record_hash is not None
        assert receipt.accountability_hash is not None

    def test_mismatched_record_decision_id_rejected(self):
        """Companion records must belong to the same decision as the receipt."""
        with pytest.raises(ValueError, match="truth_record.decision_id"):
            build_tca_receipt(
                **_base(dict(decision_id="decision-1")),
                truth_record=_truth_record(decision_id="decision-2"),
            )

    def test_receipt_delegates_to_generate_trust_receipt(self):
        """Mapper output identical to direct generate_trust_receipt with hashes."""
        truth = _truth_record()
        truth_hash = truth.for_export()["truth_content_hash"]

        mapped = build_tca_receipt(
            **_base(),
            truth_record=truth,
        )
        direct = generate_trust_receipt(
            **_base(),
            truth_record_hash=truth_hash,
        )

        assert mapped.truth_record_hash == direct.truth_record_hash
        assert mapped.receipt_id == direct.receipt_id
        assert mapped.decision_id == direct.decision_id

    def test_empty_decision_id_rejected(self):
        """Empty required fields propagate TrustReceipt validation."""
        with pytest.raises(ValueError, match="decision_id must be non-empty"):
            build_tca_receipt(
                **_base(dict(decision_id="")),
                truth_record=_truth_record(),
            )
