"""WQ-HARNESS-03 — Finding-Verification Gate tests.

Keystone (per architect design D3.2 preview): a known-false finding MUST come back
REFUTED, a known-true finding MUST come back CONFIRMED, an unresolvable one MUST
come back COULD_NOT_CHECK. If these cannot fail loud, the gate is not done.
"""
from __future__ import annotations

from datetime import datetime

import pytest

from src.protocols.runtime.discovery.verification import (
    EvidenceRef,
    Finding,
    TriageResult,
    VerificationResult,
    VerificationVerdict,
    triage_findings,
    verify_finding,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _ref(source_type="file", source="config/agent.yaml", locator="line:12",
         observed_value="tool_calls: enabled"):
    return EvidenceRef(
        source_type=source_type,
        source=source,
        locator=locator,
        observed_value=observed_value,
    )


def _finding(refs, finding_id="f-1", severity="high"):
    return Finding(
        finding_id=finding_id,
        claim="agent has tool-calling enabled without governance gate",
        severity=severity,
        evidence_refs=tuple(refs),
        reproduction="read config/agent.yaml line 12",
        producing_agent="security_agent",
    )


def _resolver_returning(value):
    def resolve(ref):
        return value
    return resolve


# ---------------------------------------------------------------------------
# Keystone tests
# ---------------------------------------------------------------------------

class TestKeystone:
    def test_known_true_finding_is_confirmed(self):
        finding = _finding([_ref()])
        result = verify_finding(
            finding, resolvers={"file": _resolver_returning("tool_calls: enabled")}
        )
        assert result.verdict == VerificationVerdict.confirmed
        assert result.finding_id == "f-1"

    def test_known_false_finding_is_refuted(self):
        finding = _finding([_ref()])
        result = verify_finding(
            finding, resolvers={"file": _resolver_returning("tool_calls: disabled")}
        )
        assert result.verdict == VerificationVerdict.refuted

    def test_unresolvable_finding_is_could_not_check(self):
        finding = _finding([_ref(source_type="cloud")])
        # no resolver registered for "cloud"
        result = verify_finding(
            finding, resolvers={"file": _resolver_returning("anything")}
        )
        assert result.verdict == VerificationVerdict.could_not_check


# ---------------------------------------------------------------------------
# Aggregation rules
# ---------------------------------------------------------------------------

class TestAggregation:
    def test_zero_evidence_refs_is_could_not_check(self):
        finding = _finding([])
        result = verify_finding(finding, resolvers={})
        assert result.verdict == VerificationVerdict.could_not_check
        assert "no evidence" in result.notes

    def test_refuted_dominates_confirmed(self):
        good = _ref(locator="line:1", observed_value="ok")
        bad = _ref(locator="line:2", observed_value="expected-but-absent")

        def resolve(ref):
            return "ok" if ref.locator == "line:1" else "something-else"

        finding = _finding([good, bad])
        result = verify_finding(finding, resolvers={"file": resolve})
        assert result.verdict == VerificationVerdict.refuted

    def test_unchecked_ref_downgrades_confirmed_to_cnc(self):
        checked = _ref(source_type="file", observed_value="ok")
        unchecked = _ref(source_type="scan", observed_value="ok")
        finding = _finding([checked, unchecked])
        result = verify_finding(
            finding, resolvers={"file": _resolver_returning("ok")}
        )
        assert result.verdict == VerificationVerdict.could_not_check

    def test_resolver_exception_is_loud_cnc_not_silent_pass(self):
        def explode(ref):
            raise IOError("source unreachable")

        finding = _finding([_ref()])
        result = verify_finding(finding, resolvers={"file": explode})
        assert result.verdict == VerificationVerdict.could_not_check
        assert "OSError" in result.notes or "IOError" in result.notes

    def test_check_path_names_resolution_outcomes(self):
        finding = _finding([_ref()])
        result = verify_finding(
            finding, resolvers={"file": _resolver_returning("tool_calls: enabled")}
        )
        assert "file" in result.check_path
        assert "confirmed" in result.check_path

    def test_checked_at_is_iso8601_utc(self):
        finding = _finding([_ref()])
        result = verify_finding(
            finding, resolvers={"file": _resolver_returning("tool_calls: enabled")}
        )
        parsed = datetime.fromisoformat(result.checked_at)
        assert parsed.tzinfo is not None


# ---------------------------------------------------------------------------
# Schema validation (mirror discovery/schema.py admissibility rules)
# ---------------------------------------------------------------------------

class TestValidation:
    def test_empty_finding_id_rejected(self):
        with pytest.raises(ValueError, match="finding_id"):
            _finding([_ref()], finding_id="")

    def test_invalid_severity_rejected(self):
        with pytest.raises(ValueError, match="severity"):
            _finding([_ref()], severity="catastrophic")

    @pytest.mark.parametrize("severity", ["critical", "high", "medium", "low"])
    def test_valid_severities_accepted(self, severity):
        assert _finding([_ref()], severity=severity).severity == severity

    def test_empty_evidence_ref_source_rejected(self):
        with pytest.raises(ValueError, match="source"):
            EvidenceRef(source_type="file", source="", locator="x", observed_value="y")

    def test_finding_to_dict_round_trip(self):
        f = _finding([_ref()])
        d = f.to_dict()
        assert d["finding_id"] == "f-1"
        assert d["severity"] == "high"
        assert d["evidence_refs"][0]["source_type"] == "file"

    def test_result_to_dict(self):
        finding = _finding([_ref()])
        r = verify_finding(
            finding, resolvers={"file": _resolver_returning("tool_calls: enabled")}
        )
        d = r.to_dict()
        assert d["verdict"] == "confirmed"
        assert d["finding_id"] == "f-1"


# ---------------------------------------------------------------------------
# Triage policy: CONFIRMED kept, REFUTED dropped, CNC labelled unconfirmed
# ---------------------------------------------------------------------------

class TestTriage:
    def test_partition_by_verdict(self):
        f_ok = _finding([_ref()], finding_id="f-ok")
        f_bad = _finding([_ref()], finding_id="f-bad")
        f_unk = _finding([_ref(source_type="cloud")], finding_id="f-unk")

        resolvers = {"file": None}  # replaced per-finding below

        r_ok = verify_finding(
            f_ok, resolvers={"file": _resolver_returning("tool_calls: enabled")}
        )
        r_bad = verify_finding(
            f_bad, resolvers={"file": _resolver_returning("nope")}
        )
        r_unk = verify_finding(f_unk, resolvers={})

        triage = triage_findings(
            findings=(f_ok, f_bad, f_unk), results=(r_ok, r_bad, r_unk)
        )
        assert isinstance(triage, TriageResult)
        assert [f.finding_id for f in triage.confirmed] == ["f-ok"]
        assert [f.finding_id for f in triage.refuted_dropped] == ["f-bad"]
        assert [f.finding_id for f in triage.unconfirmed] == ["f-unk"]

    def test_mismatched_lengths_rejected(self):
        f = _finding([_ref()])
        with pytest.raises(ValueError, match="length"):
            triage_findings(findings=(f,), results=())

    def test_mismatched_finding_ids_rejected(self):
        f = _finding([_ref()], finding_id="f-1")
        r = VerificationResult(
            finding_id="f-OTHER",
            verdict=VerificationVerdict.confirmed,
            check_path="file:1 confirmed",
            checked_at="2026-06-09T00:00:00+00:00",
            notes="",
        )
        with pytest.raises(ValueError, match="finding_id"):
            triage_findings(findings=(f,), results=(r,))

    def test_triage_to_dict(self):
        f = _finding([_ref()])
        r = verify_finding(
            f, resolvers={"file": _resolver_returning("tool_calls: enabled")}
        )
        d = triage_findings(findings=(f,), results=(r,)).to_dict()
        assert d["confirmed"][0]["finding_id"] == "f-1"
        assert d["refuted_dropped"] == []
        assert d["unconfirmed"] == []
