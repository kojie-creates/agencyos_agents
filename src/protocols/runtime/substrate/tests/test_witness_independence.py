"""Tests for Witness independence — present-state proof channel.

Validates Jake Macdonald's three criteria:
1. Fully present-state — WitnessObservation reflects current system state
2. Independently materialized — Observer reads system, not gate output
3. Complete for decision surface — Observer covers all required deps

PASS test: withhold required dep -> observe() -> gate() -> BLOCK
"""

from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.substrate.gate import SubstrateGate
from src.protocols.runtime.substrate.gate_integrator import GateIntegrator
from src.protocols.runtime.substrate.schema import (
    GateVerdict,
    SubstrateIntegrityError,
    SubstrateManifest,
    WitnessObservation,
)
from src.protocols.runtime.witness.observer import WitnessObserver


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _manifest(**kw: str | None) -> SubstrateManifest:
    return SubstrateManifest(
        source_channel=kw.get("channel", "test-channel"),
        source_id=kw.get("id", "test-id"),
        submitted_at=kw.get("ts", _now()),
        checksum_sha256=kw.get("checksum"),
    )


class TestWitnessIndependence:
    """Jake's three criteria: present-state, independent, complete."""

    def test_witness_observer_pass_when_all_deps_present(self):
        """Observer returns PASS when all required files exist."""
        with tempfile.TemporaryDirectory() as tmp:
            dep = Path(tmp) / "required_config.yaml"
            dep.write_text("key: value")
            observer = WitnessObserver.from_legacy(dep_paths=(dep,))
            obs = observer.observe()
            assert obs.verdict == GateVerdict.PASS
            assert len(obs.reasons) == 0
            assert obs.source == "witness_observer"

    def test_witness_observer_block_when_dep_missing(self):
        """Observer returns BLOCK when required file is missing."""
        observer = WitnessObserver.from_legacy(dep_paths=(Path("/tmp/nonexistent_dep_file_xyz"),))
        obs = observer.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert len(obs.reasons) >= 1

    def test_gate_blocks_on_witness_observation_block(self):
        """Gate raises SubstrateIntegrityError when WitnessObservation says
        BLOCK, even with valid manifest and data. This is Jake's PASS test."""
        obs = WitnessObservation(
            verdict=GateVerdict.BLOCK,
            observed_at=_now(),
            reasons=("Missing required dependency: config.yaml",),
            source="witness_observer",
        )
        gate = SubstrateGate()
        m = _manifest()
        with pytest.raises(SubstrateIntegrityError) as excinfo:
            gate.evaluate(m, {"field": "value"}, witness_observation=obs)
        assert excinfo.value.report.verdict == GateVerdict.BLOCK
        assert excinfo.value.report.blocked_at == "witness_precheck"

    def test_gate_passes_with_witness_observation_pass(self):
        """Gate returns PASS when both gate and WitnessObservation agree."""
        obs = WitnessObservation(
            verdict=GateVerdict.PASS,
            observed_at=_now(),
            source="witness_observer",
        )
        gate = SubstrateGate()
        m = _manifest()
        result = gate.evaluate(m, {"field": "value"}, witness_observation=obs)
        assert result.verdict == GateVerdict.PASS

    def test_gate_backwards_compatible_no_observation(self):
        """Gate works without WitnessObservation (backwards compat)."""
        gate = SubstrateGate()
        m = _manifest()
        result = gate.evaluate(m, {"field": "value"})
        assert result.verdict == GateVerdict.PASS

    def test_gate_still_blocks_on_fidelity_with_witness_pass(self):
        """Gate fidelity check still works even with WitnessObservation PASS."""
        obs = WitnessObservation(
            verdict=GateVerdict.PASS,
            observed_at=_now(),
            source="witness_observer",
        )
        gate = SubstrateGate()
        m = _manifest()
        with pytest.raises(SubstrateIntegrityError) as excinfo:
            gate.evaluate(m, {"field": "valid\x00null"}, witness_observation=obs)
        assert excinfo.value.report.verdict == GateVerdict.BLOCK
        assert excinfo.value.report.blocked_at == "fidelity"

    def test_integrator_with_observer_pass(self):
        """GateIntegrator wires observer -> gate, PASS when all good."""
        with tempfile.TemporaryDirectory() as tmp:
            dep = Path(tmp) / "config.yaml"
            dep.write_text("ok")
            observer = WitnessObserver.from_legacy(dep_paths=(dep,))
            integrator = GateIntegrator(witness_observer=observer)
            m = _manifest()
            result = integrator.run_gate(m, {"field": "value"})
            # Integrator may FLAG or PASS depending on gate config
            assert result.verdict in (GateVerdict.PASS, GateVerdict.FLAG)

    def test_integrator_block_on_missing_dep(self):
        """GateIntegrator BLOCKs when observer sees missing dep.
        This is Jake's decisive PASS test."""
        observer = WitnessObserver.from_legacy(dep_paths=(Path("/tmp/missing_dep_xyz_3115"),))
        integrator = GateIntegrator(witness_observer=observer)
        m = _manifest()
        result = integrator.run_gate(m, {"field": "value"})
        assert result.verdict == GateVerdict.BLOCK
        assert result.blocked_at == "witness_precheck"

    def test_witness_observer_env_var_check(self):
        """Observer checks environment variables independently."""
        observer = WitnessObserver.from_legacy(required_env_vars=("PATH",))
        obs = observer.observe()
        assert obs.verdict == GateVerdict.PASS

    def test_witness_observer_env_var_missing(self):
        """Observer BLOCKs on missing env var."""
        observer = WitnessObserver.from_legacy(required_env_vars=("ORIN_NONEXISTENT_VAR_3115",))
        obs = observer.observe()
        assert obs.verdict == GateVerdict.BLOCK
