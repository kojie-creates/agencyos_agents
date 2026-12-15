"""
Tests for GDPR Art 35 Conditions (Art 25 Precondition) — WQ-UNI-369.

art35_dpia_complete UnblockingCondition for Art 25 enforcement.
"""

import pytest
import tempfile
import os
import json
from datetime import datetime, timezone

from src.protocols.runtime.compliance.gdpr.art35.conditions import (
    art35_dpia_complete_condition,
    get_art35_attestation,
    AttestationNotFoundError,
    MalformedAttestationError,
)


class TestArt35DPIACompleteCondition:
    """art35_dpia_complete — AttestationExists condition for Art 25."""

    def test_condition_id(self):
        condition = art35_dpia_complete_condition(
            processing_activity_id="act_001",
        )
        assert condition.condition_id.startswith("art35_dpia_complete_")

    def test_condition_type_attestation_exists(self):
        from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionType
        condition = art35_dpia_complete_condition(
            processing_activity_id="act_001",
        )
        assert condition.condition_type == ConditionType.ATTESTATION_EXISTS

    def test_parameters_have_control_id_and_system_id(self):
        condition = art35_dpia_complete_condition(
            processing_activity_id="act_001",
        )
        assert "control_id" in condition.parameters
        assert "system_id" in condition.parameters
        assert condition.parameters["control_id"] == "art35_dpia_complete"
        assert condition.parameters["system_id"] == "act_001"

    def test_description_includes_activity_id(self):
        condition = art35_dpia_complete_condition(
            processing_activity_id="act_001",
        )
        assert "act_001" in condition.description


class TestGetArt35Attestation:
    """get_art35_attestation() — retrieve attestation from store."""

    def test_returns_none_when_store_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = get_art35_attestation(
                processing_activity_id="act_001",
                attestation_store_path=tmpdir,
            )
            assert result is None

    def test_returns_none_when_file_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # No file written
            result = get_art35_attestation(
                processing_activity_id="act_001",
                attestation_store_path=tmpdir,
            )
            assert result is None

    def test_returns_attestation_when_exists(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            now = datetime.now(timezone.utc).isoformat()
            attestation_data = {
                "attestation_id": "att_001",
                "processing_activity_id": "act_001",
                "stages": {},
                "risk_assessments": [],
                "mitigation_measures": [],
                "residual_risks": [],
                "dpo_opinion": None,
                "overall_assessment": "low_risk",
                "art25_precondition_met": True,
                "assessed_at": now,
                "window_end": "2027-04-20T00:00:00Z",
                "instrument_id": "gdpr-art35-v1",
                "instrument_version": "1.0",
            }

            # Write attestation file
            fname = f"attestation_art35_dpia_complete_act_001_{datetime.now(timezone.utc).strftime('%Y%m%d')}.json"
            fpath = os.path.join(tmpdir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(attestation_data, f)

            result = get_art35_attestation(
                processing_activity_id="act_001",
                attestation_store_path=tmpdir,
            )
            assert result is not None
            assert result["attestation_id"] == "att_001"

    def test_malformed_json_raises_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fname = f"attestation_art35_dpia_complete_act_001_{datetime.now(timezone.utc).strftime('%Y%m%d')}.json"
            fpath = os.path.join(tmpdir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                f.write("not valid json {{{")

            with pytest.raises(MalformedAttestationError):
                get_art35_attestation(
                    processing_activity_id="act_001",
                    attestation_store_path=tmpdir,
                )

    def test_missing_required_fields_raises_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            now = datetime.now(timezone.utc).isoformat()
            # Missing required fields (stages, overall_assessment)
            attestation_data = {
                "attestation_id": "att_001",
                "processing_activity_id": "act_001",
                # missing stages, risk_assessments, etc.
            }

            fname = f"attestation_art35_dpia_complete_act_001_{datetime.now(timezone.utc).strftime('%Y%m%d')}.json"
            fpath = os.path.join(tmpdir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(attestation_data, f)

            with pytest.raises(MalformedAttestationError):
                get_art35_attestation(
                    processing_activity_id="act_001",
                    attestation_store_path=tmpdir,
                )

    def test_expired_attestation_returns_none(self):
        """Expired attestation (window_end in past) is treated as not found."""
        with tempfile.TemporaryDirectory() as tmpdir:
            now = datetime.now(timezone.utc).isoformat()
            attestation_data = {
                "attestation_id": "att_001",
                "processing_activity_id": "act_001",
                "stages": {},
                "risk_assessments": [],
                "mitigation_measures": [],
                "residual_risks": [],
                "dpo_opinion": None,
                "overall_assessment": "low_risk",
                "art25_precondition_met": True,
                "assessed_at": now,
                "window_end": "2025-01-01T00:00:00Z",  # expired
                "instrument_id": "gdpr-art35-v1",
                "instrument_version": "1.0",
            }

            fname = f"attestation_art35_dpia_complete_act_001_{datetime.now(timezone.utc).strftime('%Y%m%d')}.json"
            fpath = os.path.join(tmpdir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(attestation_data, f)

            result = get_art35_attestation(
                processing_activity_id="act_001",
                attestation_store_path=tmpdir,
            )
            assert result is None  # expired treated as not found

    def test_art25_precondition_not_met_returns_none(self):
        """Attestation with art25_precondition_met=False is not valid for Art 25."""
        with tempfile.TemporaryDirectory() as tmpdir:
            now = datetime.now(timezone.utc).isoformat()
            attestation_data = {
                "attestation_id": "att_001",
                "processing_activity_id": "act_001",
                "stages": {},
                "risk_assessments": [],
                "mitigation_measures": [],
                "residual_risks": [],
                "dpo_opinion": None,
                "overall_assessment": "high_risk",
                "art25_precondition_met": False,  # not met
                "assessed_at": now,
                "window_end": "2027-04-20T00:00:00Z",
                "instrument_id": "gdpr-art35-v1",
                "instrument_version": "1.0",
            }

            fname = f"attestation_art35_dpia_complete_act_001_{datetime.now(timezone.utc).strftime('%Y%m%d')}.json"
            fpath = os.path.join(tmpdir, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(attestation_data, f)

            result = get_art35_attestation(
                processing_activity_id="act_001",
                attestation_store_path=tmpdir,
            )
            assert result is None  # art25_precondition_met=False means not valid