"""Tests for the Witness independent verifier (WQ-ARCH-01).

The whole point of this component is *independent* re-verification, so the
tests must prove it actually re-checks (tamper -> BLOCK), not stub-returns True,
and that the independence invariant (no enforcement_gate import) holds.
"""

from __future__ import annotations

import ast
import dataclasses
import json
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.admissibility.witness_keys import (
    WITNESS_KEY_ID,
    canonicalise,
    payload_hash,
    sign,
)
from src.protocols.runtime.pilot.receipt import (
    PilotEnforcementState,
    build_pilot_receipt,
)
from src.protocols.runtime.substrate.schema import GateVerdict
from src.protocols.runtime.witness import verifier as V
from src.protocols.runtime.witness.verifier import (
    WitnessVerdict,
    emit_witness_verdict,
    verify_chain_independently,
    verify_receipt,
)

from cryptography.hazmat.primitives.asymmetric import ed25519

VERIFIER_PATH = Path(V.__file__)


def _make_receipt(**overrides):
    """Build a real, hash-consistent receipt via the producer (anchor case)."""
    kwargs = dict(
        enforcement_state=PilotEnforcementState.BLOCK,
        receipt_id="rcpt-001",
        ai_action_id="act-001",
        encounter_id="enc-001",
        record_id="rec-001",
        scenario=1,
        decision_point="pre-write",
        actor="ai-agent",
        org="org-x",
        authority_source="UNDRIP",
        authority_state="Absent",
        sovereignty_class="Āku",
        rule_invoked="rule-7.4",
        lineage_ref="dbt:col:abc123",
        prior_evidence_hash=None,
    )
    kwargs.update(overrides)
    return build_pilot_receipt(**kwargs)


# ── REQ-ARCH01-001: WitnessVerdict shape ───────────────────────────────────


def test_witness_verdict_is_frozen_and_typed():
    v = WitnessVerdict(
        verdict=GateVerdict.PASS,
        receipt_id="r1",
        checks=(("evidence_hash", True),),
        reasons=(),
        verified_at="2026-01-01T00:00:00+00:00",
    )
    assert isinstance(v.verdict, GateVerdict)
    assert v.verifier_authority == WITNESS_KEY_ID
    assert dataclasses.is_dataclass(v)
    with pytest.raises(dataclasses.FrozenInstanceError):
        v.receipt_id = "mutated"  # type: ignore[misc]


# ── REQ-ARCH01-002 / 003 / 005: untampered PASS ────────────────────────────


def test_untampered_receipt_passes():
    r = _make_receipt()
    v = verify_receipt(r)
    assert v.verdict == GateVerdict.PASS
    assert dict(v.checks)["evidence_hash"] is True
    assert dict(v.checks)["lineage_hash"] is True
    assert v.reasons == ()


# ── REQ-ARCH01-002 / 005: TAMPER PATH — content mutation -> BLOCK ───────────


def test_tampered_content_field_blocks():
    """Mutate a content field -> evidence_hash recompute must FAIL -> BLOCK.

    This is the structural proof the verifier is not a stub returning True.
    """
    r = _make_receipt()
    tampered = dataclasses.replace(r, outcome="allowed-INJECTED")
    v = verify_receipt(tampered)
    assert v.verdict == GateVerdict.BLOCK
    assert dict(v.checks)["evidence_hash"] is False
    assert any("evidence_hash mismatch" in reason for reason in v.reasons)


# ── REQ-ARCH01-003: lineage tamper / wrong prior -> BLOCK ───────────────────


def test_wrong_prior_evidence_hash_blocks_lineage():
    r = _make_receipt()  # anchor: lineage_hash = sha256(lineage_ref)
    # Supplying a non-None prior turns it into a chained-link expectation.
    v = verify_receipt(r, prior_evidence_hash="sha256:deadbeef")
    assert v.verdict == GateVerdict.BLOCK
    assert dict(v.checks)["lineage_hash"] is False
    assert any("lineage_hash mismatch" in reason for reason in v.reasons)


def test_tampered_lineage_hash_field_blocks():
    r = _make_receipt()
    tampered = dataclasses.replace(r, lineage_hash="sha256:0000")
    v = verify_receipt(tampered)
    assert v.verdict == GateVerdict.BLOCK
    assert dict(v.checks)["lineage_hash"] is False


# ── REQ-ARCH01-004: authority signature under WITNESS key ───────────────────


def _sign_receipt(receipt, priv: ed25519.Ed25519PrivateKey) -> str:
    signed_payload = payload_hash(canonicalise(receipt.to_dict())).encode("utf-8")
    # sign() base64url-encodes the raw signature with padding stripped.
    return sign(priv, signed_payload)


def test_valid_witness_signature_passes():
    r = _make_receipt()
    priv = ed25519.Ed25519PrivateKey.generate()
    pub = priv.public_key()
    sig = _sign_receipt(r, priv)
    v = verify_receipt(r, witness_public_key=pub, signature_b64=sig)
    assert v.verdict == GateVerdict.PASS
    assert dict(v.checks)["authority_signature"] is True


def test_signature_over_tampered_payload_fails():
    r = _make_receipt()
    priv = ed25519.Ed25519PrivateKey.generate()
    pub = priv.public_key()
    sig = _sign_receipt(r, priv)
    # Sign the clean receipt, then verify against a tampered receipt: the
    # payload differs -> signature invalid -> authority check False -> BLOCK.
    tampered = dataclasses.replace(r, actor="impostor")
    v = verify_receipt(tampered, witness_public_key=pub, signature_b64=sig)
    assert v.verdict == GateVerdict.BLOCK
    assert dict(v.checks)["authority_signature"] is False
    assert any("invalid" in reason for reason in v.reasons)


def test_signature_supplied_without_public_key_fails_closed():
    r = _make_receipt()
    v = verify_receipt(r, witness_public_key=None, signature_b64="AAAA")
    assert v.verdict == GateVerdict.BLOCK
    assert dict(v.checks)["authority_signature"] is False
    assert any("no witness_public_key" in reason for reason in v.reasons)


# ── REQ-ARCH01-006: independence invariant (static, no enforcement_gate) ────


def test_verifier_does_not_import_enforcement_gate_or_call_producer():
    tree = ast.parse(VERIFIER_PATH.read_text(encoding="utf-8"))
    imported_modules: list[str] = []
    imported_names: list[str] = []
    called_names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported_modules.append(node.module or "")
            imported_names += [a.name for a in node.names]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called_names.append(node.func.id)

    assert not any(
        "enforcement_gate" in m for m in imported_modules
    ), f"verifier must NOT import enforcement_gate; got {imported_modules}"
    assert "build_pilot_receipt" not in imported_names
    assert "build_pilot_receipt" not in called_names


# ── REQ-ARCH01-007: chain-level verifier ────────────────────────────────────


class _FakeStore:
    def __init__(self, mismatches):
        self._mismatches = mismatches

    def verify_chain(self):
        return list(self._mismatches)


def test_chain_intact_passes():
    v = verify_chain_independently(_FakeStore([]))
    assert v.verdict == GateVerdict.PASS
    assert dict(v.checks)["chain_integrity"] is True


def test_chain_tampered_blocks_with_receipt_ids():
    v = verify_chain_independently(_FakeStore(["rcpt-009", "rcpt-010"]))
    assert v.verdict == GateVerdict.BLOCK
    assert dict(v.checks)["chain_integrity"] is False
    assert any("rcpt-009" in reason for reason in v.reasons)
    assert any("rcpt-010" in reason for reason in v.reasons)


# ── REQ-ARCH01-008: emit_witness_verdict (additive, fail-soft) ──────────────


def test_emit_witness_verdict_appends_one_jsonl_line(tmp_path):
    v = verify_receipt(_make_receipt())
    event_id = emit_witness_verdict(v, project_root=tmp_path)
    log = tmp_path / "runtime_state" / "witness_events.jsonl"
    lines = log.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["event_type"] == "witness.verdict"
    assert rec["verdict"] == v.verdict.value
    assert rec["receipt_id"] == v.receipt_id
    assert rec["event_id"] == event_id


def test_emit_witness_verdict_fail_soft_does_not_raise(monkeypatch, tmp_path):
    v = verify_receipt(_make_receipt())

    def _boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr("builtins.open", _boom)
    # Must not raise even though the write fails.
    event_id = emit_witness_verdict(v, project_root=tmp_path)
    assert isinstance(event_id, str)
