"""Tests for L1 Substrate Integrity Gate integrator (gate_integrator.py)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.substrate.gate_integrator import GateIntegrator
from src.protocols.runtime.substrate.gate import SubstrateGate, SubstrateGateConfig
from src.protocols.runtime.substrate.schema import (
    EpistemicContext,
    GateVerdict,
    SubstrateIntegrityResult,
    SubstrateManifest,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _manifest(**kw: str | None) -> SubstrateManifest:
    return SubstrateManifest(
        source_channel=kw.get("channel", "test-channel"),
        source_id=kw.get("id", "test-id"),
        submitted_at=kw.get("ts", _now()),
        checksum_sha256=kw.get("checksum"),
    )


class TestGateIntegrator:
    def test_run_gate_pass(self):
        integrator = GateIntegrator()
        m = _manifest()
        result = integrator.run_gate(m, {"field": "value"})
        assert result.verdict == GateVerdict.PASS
        assert result.integrity_token is not None

    def test_run_gate_block_wrong_checksum(self):
        """Wrong checksum triggers fidelity block."""
        data = {"field": "value"}
        wrong_cs = hashlib.sha256(b"different data").hexdigest()
        integrator = GateIntegrator()
        m = _manifest(checksum=wrong_cs)
        result = integrator.run_gate(m, data)
        assert result.verdict == GateVerdict.BLOCK
        assert result.integrity_token is None

    def test_run_gate_block_on_fidelity(self):
        """Null byte triggers fidelity block."""
        integrator = GateIntegrator()
        m = _manifest()
        result = integrator.run_gate(m, {"field": "valid\x00bad"})
        assert result.verdict == GateVerdict.BLOCK
        assert result.blocked_at == "fidelity"

    def test_is_passed_true(self):
        integrator = GateIntegrator()
        m = _manifest()
        result = integrator.run_gate(m, {"field": "value"})
        assert integrator.is_passed(result) is True

    def test_is_passed_false(self):
        integrator = GateIntegrator()
        m = _manifest()
        result = integrator.run_gate(m, {"field": "valid\x00bad"})
        assert integrator.is_passed(result) is False

    def test_is_blocked_true(self):
        data = {"field": "value"}
        wrong_cs = hashlib.sha256(b"different data").hexdigest()
        integrator = GateIntegrator()
        m = _manifest(checksum=wrong_cs)
        result = integrator.run_gate(m, data)
        assert integrator.is_blocked(result) is True

    def test_is_blocked_false(self):
        integrator = GateIntegrator()
        m = _manifest()
        result = integrator.run_gate(m, {"field": "value"})
        assert integrator.is_blocked(result) is False

    def test_run_gate_with_epistemic_context(self):
        integrator = GateIntegrator()
        m = _manifest(channel="emr-system")
        ctx = EpistemicContext(
            observation_timestamp=_now(),
            observation_system="emr-system",
        )
        result = integrator.run_gate(m, {"field": "value"}, epistemic_context=ctx)
        assert result.verdict == GateVerdict.PASS


class TestTransportRouting:
    """ADR §2.5 rows 10/11 + §2.8 backward compat — covered at the integrator."""

    def test_invalid_env_transport_raises(self, monkeypatch: pytest.MonkeyPatch):
        import pytest

        from src.protocols.runtime.substrate.gate_integrator import _resolve_transport

        monkeypatch.setenv("WITNESS_TRANSPORT", "carrier_pigeon")
        with pytest.raises(ValueError):
            _resolve_transport()

    def test_invalid_explicit_transport_raises(self):
        import pytest

        from src.protocols.runtime.substrate.gate_integrator import GateIntegrator

        with pytest.raises(ValueError):
            GateIntegrator(transport="carrier_pigeon")

    def test_in_process_with_observer_uses_observer(self):
        from src.protocols.runtime.substrate.gate_integrator import GateIntegrator
        from src.protocols.runtime.witness.observer import WitnessObserver

        observer = WitnessObserver()
        integrator = GateIntegrator(
            witness_observer=observer, transport="in_process"
        )
        result = integrator.run_gate(_manifest(), {"field": "value"})
        assert result.verdict == GateVerdict.PASS

    def test_ipc_with_observer_warns_and_ignores(
        self, caplog, monkeypatch: pytest.MonkeyPatch
    ):
        import logging

        from src.protocols.runtime.substrate.gate_integrator import GateIntegrator
        from src.protocols.runtime.substrate.witness_client import WitnessClient
        from src.protocols.runtime.witness.observer import WitnessObserver

        # Stub WitnessClient.observe to a deterministic PASS so we don't hit
        # the network.
        from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation

        def stub_observe(self, velocity_class="HUMAN_READABLE"):
            return WitnessObservation(
                verdict=GateVerdict.PASS,
                observed_at=_now(),
                source="witness_client_stub",
            )

        monkeypatch.setattr(WitnessClient, "observe", stub_observe)
        with caplog.at_level(logging.WARNING):
            integrator = GateIntegrator(
                witness_observer=WitnessObserver(),
                transport="ipc",
            )
        assert any(
            "ignoring in-process witness_observer" in rec.message
            for rec in caplog.records
        )
        result = integrator.run_gate(_manifest(), {"field": "value"})
        assert result.verdict == GateVerdict.PASS

    def test_ipc_default_constructs_witness_client(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from src.protocols.runtime.substrate.gate_integrator import GateIntegrator
        from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
        from src.protocols.runtime.substrate.witness_client import WitnessClient

        seen: dict[str, str] = {}

        def stub_observe(self, velocity_class="HUMAN_READABLE"):
            seen["velocity"] = velocity_class
            return WitnessObservation(
                verdict=GateVerdict.PASS,
                observed_at=_now(),
                source="witness_client_stub",
            )

        monkeypatch.setattr(WitnessClient, "observe", stub_observe)
        integrator = GateIntegrator(transport="ipc")
        result = integrator.run_gate(
            _manifest(), {"field": "value"}, velocity_class="SUB_SECOND"
        )
        assert result.verdict == GateVerdict.PASS
        assert seen["velocity"] == "SUB_SECOND"

    def test_ipc_block_propagates(self, monkeypatch: pytest.MonkeyPatch):
        from src.protocols.runtime.substrate.gate_integrator import GateIntegrator
        from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
        from src.protocols.runtime.substrate.witness_client import WitnessClient

        def stub_observe(self, velocity_class="HUMAN_READABLE"):
            return WitnessObservation(
                verdict=GateVerdict.BLOCK,
                observed_at=_now(),
                reasons=("witness_daemon_unreachable",),
                source="witness_client",
            )

        monkeypatch.setattr(WitnessClient, "observe", stub_observe)
        integrator = GateIntegrator(transport="ipc")
        result = integrator.run_gate(_manifest(), {"field": "value"})
        # Witness BLOCK must drive the gate verdict to BLOCK.
        assert result.verdict == GateVerdict.BLOCK

    def test_in_process_no_observer_no_witness(self):
        from src.protocols.runtime.substrate.gate_integrator import GateIntegrator

        integrator = GateIntegrator(transport="in_process")
        result = integrator.run_gate(_manifest(), {"field": "value"})
        assert result.verdict == GateVerdict.PASS

    def test_run_gate_reraises_non_integrity_error(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        import pytest

        from src.protocols.runtime.substrate.gate_integrator import GateIntegrator

        integrator = GateIntegrator(transport="in_process")

        def boom(**kw):  # noqa: ANN001
            raise RuntimeError("unexpected")

        monkeypatch.setattr(integrator._gate, "evaluate", boom)
        with pytest.raises(RuntimeError):
            integrator.run_gate(_manifest(), {"field": "value"})

    def test_witness_client_constructor_arg_used(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from src.protocols.runtime.substrate.gate_integrator import GateIntegrator
        from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
        from src.protocols.runtime.substrate.witness_client import WitnessClient

        class StubClient:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def observe(self, velocity_class: str = "HUMAN_READABLE"):
                self.calls.append(velocity_class)
                return WitnessObservation(
                    verdict=GateVerdict.PASS,
                    observed_at=_now(),
                    source="stub",
                )

        stub = StubClient()
        integrator = GateIntegrator(witness_client=stub, transport="ipc")  # type: ignore[arg-type]
        result = integrator.run_gate(
            _manifest(), {"field": "value"}, velocity_class="BATCH"
        )
        assert result.verdict == GateVerdict.PASS
        assert stub.calls == ["BATCH"]
