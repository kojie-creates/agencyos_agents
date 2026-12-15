"""Tests for L1 Substrate Integrity Gate module."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.substrate.completeness import CompletenessChecker
from src.protocols.runtime.substrate.epistemic import EpistemicChecker, SourceVerifierProtocol
from src.protocols.runtime.substrate.fidelity import FidelityChecker
from src.protocols.runtime.substrate.gate import SubstrateGate, SubstrateGateConfig
from src.protocols.runtime.substrate.schema import (
    EpistemicContext,
    GateVerdict,
    IntegrityReport,
    IntegrityToken,
    SourceVerificationResult,
    StageResult,
    SubstrateIntegrityError,
    SubstrateIntegrityRequest,
    SubstrateIntegrityResult,
    SubstrateManifest,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

NOW = datetime.now(timezone.utc)


def _ts(offset_seconds: int = 0) -> str:
    return (NOW + timedelta(seconds=offset_seconds)).isoformat()


def _manifest(
    source_channel: str = "test_channel",
    source_id: str = "test-001",
    checksum: str | None = None,
    ts: str | None = None,
) -> SubstrateManifest:
    return SubstrateManifest(
        source_channel=source_channel,
        source_id=source_id,
        submitted_at=ts or _ts(-10),
        checksum_sha256=checksum,
    )


def _checksum(data: dict) -> str:
    return hashlib.sha256(str(data).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------


class TestSubstrateIntegrityRequest:
    def test_construct(self):
        m = _manifest()
        req = SubstrateIntegrityRequest(
            manifest=m,
            system_id="sys-1",
            schema_id="evf-v2",
            payload={"field_1": "value_1"},
        )
        assert req.system_id == "sys-1"
        assert req.schema_id == "evf-v2"
        assert req.payload["field_1"] == "value_1"
        assert req.epistemic_context is None

    def test_with_epistemic_context(self):
        m = _manifest()
        ctx = EpistemicContext(
            observation_timestamp=_ts(-5),
            observation_system="emr_gateway",
        )
        req = SubstrateIntegrityRequest(
            manifest=m,
            system_id="sys-1",
            schema_id="evf-v2",
            payload={},
            epistemic_context=ctx,
        )
        assert req.epistemic_context is not None
        assert req.epistemic_context.observation_system == "emr_gateway"


class TestSubstrateIntegrityResult:
    def test_construct_pass(self):
        sr = StageResult(stage="fidelity", passed=True, detail="ok", context={})
        m = _manifest()
        token = IntegrityToken(
            token_id="tok-1",
            manifest_hash="abc",
            verdict=GateVerdict.PASS,
            issued_at=_ts(),
            expires_at=_ts(3600),
        )
        result = SubstrateIntegrityResult(
            verdict=GateVerdict.PASS,
            stage_results=(sr,),
            blocked_at=None,
            evaluated_at=_ts(),
            manifest=m,
            integrity_token=token,
        )
        assert result.verdict == GateVerdict.PASS
        assert result.integrity_token is not None

    def test_construct_block(self):
        sr = StageResult(stage="fidelity", passed=False, detail="checksum fail", context={})
        m = _manifest()
        result = SubstrateIntegrityResult(
            verdict=GateVerdict.BLOCK,
            stage_results=(sr,),
            blocked_at="fidelity",
            evaluated_at=_ts(),
            manifest=m,
            integrity_token=None,
        )
        assert result.blocked_at == "fidelity"
        assert result.integrity_token is None


class TestEpistemicContext:
    def test_construct(self):
        ctx = EpistemicContext(
            observation_timestamp=_ts(),
            observation_system="emr_gateway",
            provenance_chain=({"from": "A", "to": "B"},),
        )
        assert ctx.observation_system == "emr_gateway"
        assert len(ctx.provenance_chain) == 1


class TestIntegrityReportExtended:
    def test_with_witness_event_id(self):
        sr = StageResult(stage="fidelity", passed=True, detail="ok", context={})
        m = _manifest()
        report = IntegrityReport(
            verdict=GateVerdict.PASS,
            stage_results=(sr,),
            blocked_at=None,
            evaluated_at=_ts(),
            manifest=m,
            witness_event_id="witness-001",
        )
        d = report.to_dict()
        assert d["witness_event_id"] == "witness-001"

    def test_without_witness_event_id(self):
        sr = StageResult(stage="fidelity", passed=True, detail="ok", context={})
        m = _manifest()
        report = IntegrityReport(
            verdict=GateVerdict.PASS,
            stage_results=(sr,),
            blocked_at=None,
            evaluated_at=_ts(),
            manifest=m,
        )
        d = report.to_dict()
        assert "witness_event_id" not in d


class TestSubstrateIntegrityError:
    def test_carries_report(self):
        sr = StageResult(stage="fidelity", passed=False, detail="fail", context={})
        m = _manifest()
        report = IntegrityReport(
            verdict=GateVerdict.BLOCK,
            stage_results=(sr,),
            blocked_at="fidelity",
            evaluated_at=_ts(),
            manifest=m,
        )
        exc = SubstrateIntegrityError("BLOCK at fidelity", report)
        assert exc.report.blocked_at == "fidelity"
        assert "BLOCK at fidelity" in str(exc)


# ---------------------------------------------------------------------------
# FidelityChecker
# ---------------------------------------------------------------------------


class TestFidelityChecker:
    def test_pass_all(self):
        data = {"key": "value", "nested": {"inner": "data"}}
        m = _manifest()
        result = FidelityChecker().check(m, data)
        assert result.passed
        assert result.stage == "fidelity"

    def test_checksum_match(self):
        data = {"field": "hello"}
        cs = _checksum(data)
        m = _manifest(checksum=cs)
        result = FidelityChecker().check(m, data)
        assert result.passed

    def test_checksum_mismatch(self):
        data = {"field": "hello"}
        m = _manifest(checksum="00000000deadbeef" * 4)
        result = FidelityChecker().check(m, data)
        assert not result.passed
        assert "checksum" in result.detail.lower()

    def test_binary_detection(self):
        data = {"field": "valid\x00binary"}
        result = FidelityChecker().check(_manifest(), data)
        assert not result.passed
        assert "null byte" in result.detail.lower()

    def test_depth_exceeded(self):
        data = {"l1": {"l2": {"l3": {"l4": {"l5": {"l6": "too deep"}}}}}}
        checker = FidelityChecker(max_field_depth=3)
        result = checker.check(_manifest(), data)
        assert not result.passed
        assert "depth" in result.detail.lower()

    def test_depth_ok(self):
        data = {"l1": {"l2": {"l3": "ok"}}}
        checker = FidelityChecker(max_field_depth=3)
        result = checker.check(_manifest(), data)
        assert result.passed

    def test_non_dict_data(self):
        result = FidelityChecker().check(_manifest(), "not a dict")  # type: ignore[arg-type]
        assert not result.passed


# ---------------------------------------------------------------------------
# CompletenessChecker
# ---------------------------------------------------------------------------


class TestCompletenessChecker:
    def test_all_fields_present(self):
        data = {"a": "1", "b": "2", "c": "3"}
        result = CompletenessChecker().check(data, required_fields=("a", "b", "c"))
        assert result.passed

    def test_missing_fields(self):
        data = {"a": "1"}
        result = CompletenessChecker().check(data, required_fields=("a", "b", "c"))
        assert not result.passed
        assert "missing" in result.detail.lower()

    def test_phantom_fields(self):
        data = {"known": "val", "unknown": "ghost"}
        schema = {"known": str}
        result = CompletenessChecker().check(data, schema_field_types=schema)
        assert not result.passed
        assert "phantom" in result.detail.lower()

    def test_phantom_skipped_when_no_schema(self):
        data = {"known": "val", "unknown": "ghost"}
        result = CompletenessChecker().check(data)
        assert result.passed  # no schema = no phantom check

    def test_type_mismatch(self):
        data = {"field": 123}
        schema = {"field": str}
        result = CompletenessChecker().check(data, schema_field_types=schema)
        assert not result.passed
        assert "expected str" in result.detail.lower()


# ---------------------------------------------------------------------------
# EpistemicChecker
# ---------------------------------------------------------------------------


class _TestVerifier:
    """SourceVerifierProtocol implementation for testing."""

    def __init__(self, verified: bool = True, detail: str = "OK"):
        self._verified = verified
        self._detail = detail

    def verify_source(self, channel: str, source_id: str) -> SourceVerificationResult:
        return SourceVerificationResult(
            verified=self._verified,
            detail=self._detail,
            source_metadata={"channel": channel, "source_id": source_id},
        )


class TestEpistemicChecker:
    def test_skip_when_no_verifier(self):
        m = _manifest(ts=_ts(-10))
        result = EpistemicChecker().check(m, system_id="sys-1")
        assert result.passed  # skips gracefully
        assert "skipped" in result.detail

    def test_source_verified(self):
        m = _manifest(ts=_ts(-10))
        verifier = _TestVerifier(verified=True)
        result = EpistemicChecker().check(m, system_id="sys-1", source_verifier=verifier)
        assert result.passed

    def test_source_fails(self):
        m = _manifest(ts=_ts(-10))
        verifier = _TestVerifier(verified=False, detail="Source not found")
        result = EpistemicChecker().check(m, system_id="sys-1", source_verifier=verifier)
        assert not result.passed

    def test_temporal_currency_fails(self):
        m = _manifest(ts=_ts(-7200))  # 2 hours ago
        checker = EpistemicChecker(max_staleness_seconds=300)  # 5 min
        result = checker.check(m, system_id="sys-1")
        assert not result.passed
        assert "stale" in result.detail.lower() or "old" in result.detail.lower()

    def test_future_timestamp(self):
        m = _manifest(ts=_ts(3600))  # 1 hour in future
        result = EpistemicChecker().check(m, system_id="sys-1")
        assert not result.passed
        assert "future" in result.detail.lower()

    def test_proxy_misattribution(self):
        m = _manifest(source_channel="source_a")
        ctx = EpistemicContext(
            observation_timestamp=_ts(-10),
            observation_system="different_system_b",
        )
        result = EpistemicChecker().check(m, system_id="sys-1", epistemic_context=ctx)
        assert not result.passed
        assert "proxy" in result.detail.lower()

    def test_chain_of_custody_break(self):
        m = _manifest(ts=_ts(-10))
        ctx = EpistemicContext(
            observation_timestamp=_ts(-10),
            observation_system="sys_a",
            provenance_chain=({"from": "A"},),  # missing "to"
        )
        result = EpistemicChecker().check(m, system_id="sys-1", epistemic_context=ctx)
        assert not result.passed


# ---------------------------------------------------------------------------
# SubstrateGate (integration)
# ---------------------------------------------------------------------------


class TestSubstrateGate:
    def test_pass_all_stages(self):
        data = {"field": "value"}
        cs = _checksum(data)
        m = _manifest(checksum=cs, ts=_ts(-10))
        gate = SubstrateGate()
        result = gate.evaluate(m, data)
        assert result.verdict == GateVerdict.PASS
        assert result.integrity_token is not None

    def test_block_on_fidelity(self):
        data = {"field": "valid\x00binary"}
        m = _manifest(checksum=_checksum(data), ts=_ts(-10))
        gate = SubstrateGate()
        with pytest.raises(SubstrateIntegrityError) as exc_info:
            gate.evaluate(m, data)
        assert exc_info.value.report.blocked_at == "fidelity"

    def test_flag_on_completeness_default(self):
        """When completeness not in blocked_stages, failure = FLAG not BLOCK."""
        data = {"field": "value"}
        m = _manifest(ts=_ts(-10))
        gate = SubstrateGate(config=SubstrateGateConfig(blocked_stages=("fidelity",)))
        # required_fields missing -> completeness fails, but not blocked
        result = gate.evaluate(m, data, required_fields=("field", "missing_field"))
        assert result.verdict == GateVerdict.FLAG
        assert result.integrity_token is not None

    def test_flag_on_epistemic(self):
        """When epistemic not in blocked_stages, stale timestamp = FLAG."""
        m = _manifest(ts=_ts(-7200))
        gate = SubstrateGate(
            config=SubstrateGateConfig(
                require_epistemic_verify=True,
                blocked_stages=("fidelity",),
            ),
        )
        result = gate.evaluate(m, {"field": "value"})
        assert result.verdict == GateVerdict.FLAG
        assert result.integrity_token is not None

    def test_evaluate_request_convenience(self):
        data = {"field": "value"}
        m = _manifest(ts=_ts(-10))
        req = SubstrateIntegrityRequest(
            manifest=m,
            system_id="sys-1",
            schema_id="evf-v2",
            payload=data,
        )
        gate = SubstrateGate()
        result = gate.evaluate_request(req)
        assert result.verdict == GateVerdict.PASS

    def test_token_has_ttl(self):
        data = {"field": "value"}
        m = _manifest(ts=_ts(-10))
        gate = SubstrateGate()
        result = gate.evaluate(m, data)
        token = result.integrity_token
        assert token is not None
        issued = datetime.fromisoformat(token.issued_at.replace("Z", "+00:00"))
        expires = datetime.fromisoformat(token.expires_at.replace("Z", "+00:00"))
        delta = (expires - issued).total_seconds()
        assert delta == pytest.approx(3600, abs=5)

    def test_no_checksum_still_passes(self):
        data = {"field": "value"}
        m = _manifest(checksum=None, ts=_ts(-10))  # no checksum, but not required
        gate = SubstrateGate(
            config=SubstrateGateConfig(require_checksum=False),
        )
        result = gate.evaluate(m, data)
        assert result.verdict == GateVerdict.PASS

    def test_blocked_stage_in_report(self):
        data = {"field": "valid\x00bad"}
        m = _manifest(ts=_ts(-10))
        gate = SubstrateGate()
        try:
            gate.evaluate(m, data)
            pytest.fail("Expected SubstrateIntegrityError")
        except SubstrateIntegrityError as exc:
            assert exc.report.blocked_at == "fidelity"
            assert exc.report.verdict == GateVerdict.BLOCK
