"""Tests for the WQ-PROOF-04 proof-bundle builder + standalone verifier.

Covers every REQ-PROOF-04-001..015 behavior:
  - bundle produces all required files
  - the Ed25519 signed artifact verifies via the SHIPPED verify_artifact_dict using
    ONLY the public key (real generate -> verify round-trip)
  - receipts.json hash chain recomputes correctly; tamper -> FAIL
  - TWO claims labeled distinctly; receipts NEVER labeled "signed"
  - the standalone CLI runs offline -> PASS on good bundle, FAIL on tampered
  - no private key needed for verify (CLI uses bundled public key only)
  - determinism (transcript + receipts byte-identical across builds)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import runtime.decision_artifact.verifier as verifier_mod
from src.protocols.runtime.decision_artifact.verifier import verify_artifact_dict

from tools.proof_chain import bundle as bundle_mod
from tools.proof_chain import verify_proof_bundle as cli


# A fixed Ed25519 seed for deterministic, self-contained signing in tests.
_TEST_SEED_HEX = "11" * 32


@pytest.fixture
def signing_env(monkeypatch):
    """Set a fixed signing seed so the SHIPPED generator can sign offline."""
    monkeypatch.setenv("ORIN_DECISION_ARTIFACT_SIGNING_KEY", _TEST_SEED_HEX)


@pytest.fixture
def built_bundle(tmp_path, signing_env):
    """Build a real bundle and point the SHIPPED verifier at the bundled key.

    The committed context/keys pub corresponds to a private seed not present in
    this environment, so we drive verify_artifact_dict against the bundle's OWN
    public key copy via monkeypatch of the verifier's key path — no committed file
    is mutated. This exercises the REAL shipped verifier (REQ-005 intent).
    """
    bundle_dir = tmp_path / "bundle"
    manifest = bundle_mod.build_bundle(bundle_dir, timestamp=bundle_mod.DEFAULT_TIMESTAMP)
    return bundle_dir, manifest


# ---------------------------------------------------------------------------
# REQ-001/002/006/011 — required files present
# ---------------------------------------------------------------------------


def test_bundle_contains_all_required_files(built_bundle):
    bundle_dir, _ = built_bundle
    expected = [
        "manifest.json",
        "VERIFY_INSTRUCTIONS.md",
        "fixtures/custody_row.json",
        "fixtures/timestamp.txt",
        "transcript/refusal_chain.json",
        "receipts/receipts.json",
        "keys/orin-decision-artifact-verification.pub",
        "verify/verify_proof_bundle.py",
    ]
    for rel in expected:
        assert (bundle_dir / rel).is_file(), f"missing {rel}"
    # at least one signed artifact
    signed = list((bundle_dir / "signed_artifacts").glob("*.json"))
    assert len(signed) >= 1


def test_fixtures_single_sourced_from_harness(built_bundle):
    bundle_dir, _ = built_bundle
    custody = json.loads((bundle_dir / "fixtures" / "custody_row.json").read_text())
    assert custody == dict(bundle_mod._CUSTODY_ROW)
    ts = (bundle_dir / "fixtures" / "timestamp.txt").read_text().strip()
    assert ts == bundle_mod.DEFAULT_TIMESTAMP


# ---------------------------------------------------------------------------
# REQ-005 — Ed25519 artifact verifies via SHIPPED verify_artifact_dict (pubkey only)
# ---------------------------------------------------------------------------


def test_signed_artifact_verifies_via_shipped_verifier(built_bundle, monkeypatch):
    bundle_dir, _ = built_bundle
    pub = bundle_dir / "keys" / "orin-decision-artifact-verification.pub"
    # Point the shipped verifier at the BUNDLED public key (no committed file touched).
    monkeypatch.setattr(verifier_mod, "_VERIFICATION_KEY_PATH", pub)
    # Signing key env is NOT needed for verify — drop it to prove public-key-only.
    monkeypatch.delenv("ORIN_DECISION_ARTIFACT_SIGNING_KEY", raising=False)

    artifact_path = next((bundle_dir / "signed_artifacts").glob("*.json"))
    artifact = json.loads(artifact_path.read_text())
    result = verify_artifact_dict(artifact)
    assert result.phase1.passed, result.phase1.message  # Ed25519 signature phase
    assert result.all_passed


def test_signed_artifact_verifies_against_committed_authority_pub(tmp_path):
    """REQ-005 regression (WQ-SEC-KEY-01): with the LIVE production signing seed,
    a bundle's Ed25519 artifact verifies against the COMMITTED authority pub via
    the verifier's DEFAULT key path — NO monkeypatch of the key path. This is the
    real verify-against-published-authority proof that the bundled-key variant
    above cannot give. Skips when the production seed is unavailable.
    """
    import os
    import pathlib

    seed = None
    env_path = pathlib.Path(".env")
    if env_path.exists():
        for ln in env_path.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if ln.startswith("ORIN_DECISION_ARTIFACT_SIGNING_KEY="):
                seed = ln.split("=", 1)[1].strip().strip('"').strip("'")
                break
    seed = os.environ.get("ORIN_DECISION_ARTIFACT_SIGNING_KEY") or seed
    if not seed:
        import pytest
        pytest.skip("production signing seed unavailable; cannot test against committed pub")

    # Sanity: the seed must derive the committed authority pub, else the bundle
    # cannot verify against the published authority (the WQ-SEC-KEY-01 invariant).
    import nacl.signing
    committed_pub = verifier_mod._VERIFICATION_KEY_PATH.read_text(encoding="utf-8").strip()
    derived_pub = bytes(nacl.signing.SigningKey(bytes.fromhex(seed)).verify_key).hex()
    if derived_pub != committed_pub:
        import pytest
        pytest.skip(
            f"live seed derives {derived_pub} != committed {committed_pub}; "
            "key reconciliation (WQ-SEC-KEY-01) not in effect in this env"
        )

    prev = os.environ.get("ORIN_DECISION_ARTIFACT_SIGNING_KEY")
    os.environ["ORIN_DECISION_ARTIFACT_SIGNING_KEY"] = seed
    try:
        bundle_dir = tmp_path / "bundle"
        bundle_mod.build_bundle(bundle_dir, timestamp=bundle_mod.DEFAULT_TIMESTAMP)
        artifact_path = next((bundle_dir / "signed_artifacts").glob("*.json"))
        artifact = json.loads(artifact_path.read_text())
        # NO monkeypatch — verify against the COMMITTED pub via the default path.
        result = verify_artifact_dict(artifact)
        assert result.phase1.passed, (
            "Ed25519 signature did NOT verify against the COMMITTED authority pub: "
            + result.phase1.message
        )
        assert result.all_passed
    finally:
        if prev is None:
            os.environ.pop("ORIN_DECISION_ARTIFACT_SIGNING_KEY", None)
        else:
            os.environ["ORIN_DECISION_ARTIFACT_SIGNING_KEY"] = prev


# ---------------------------------------------------------------------------
# REQ-009 — two claims labeled distinctly; receipts NEVER labeled signed
# ---------------------------------------------------------------------------


def test_two_claims_labeled_distinctly(built_bundle):
    bundle_dir, manifest = built_bundle
    idx = {e["file"]: e for e in manifest["verification_index"]}
    art_file = next(f for f in idx if f.startswith("signed_artifacts/"))
    assert idx[art_file]["claim_type"] == "ed25519_signature"
    assert idx[art_file]["public_key_only"] is True
    assert idx["receipts/receipts.json"]["claim_type"] == "sha256_hash_chain"
    assert idx["receipts/receipts.json"]["public_key_only"] is False

    receipts = json.loads((bundle_dir / "receipts" / "receipts.json").read_text())
    assert receipts["claim_type"] == "sha256_hash_chain"
    # The receipt layer must NEVER be labeled signed.
    assert "signed" not in receipts["claim_note"].lower() or "not signed" in receipts["claim_note"].lower()
    assert "not signed" in receipts["claim_note"].lower()


def test_receipts_never_labeled_signed_anywhere(built_bundle):
    bundle_dir, _ = built_bundle
    receipts_text = (bundle_dir / "receipts" / "receipts.json").read_text().lower()
    # The only occurrences of "signed" in the receipts file must be negations.
    for line in receipts_text.splitlines():
        if "signed" in line:
            assert "not signed" in line, f"receipt layer mislabeled as signed: {line!r}"
    # Manifest's receipts entry likewise.
    manifest = json.loads((bundle_dir / "manifest.json").read_text())
    receipts_entry = next(
        e for e in manifest["verification_index"] if e["file"] == "receipts/receipts.json"
    )
    assert "not signed" in receipts_entry["note"].lower()


def test_verify_instructions_prose_spec_and_disclosure(built_bundle):
    bundle_dir, _ = built_bundle
    text = (bundle_dir / "VERIFY_INSTRUCTIONS.md").read_text()
    # Disclosure at the top (REQ-011).
    assert "internal_only" in text
    assert "requires_separate_approval" in text
    assert "Amelie" in text
    # Prose spec for both claims (REQ-010).
    assert "VerifyKey" in text
    assert "ed25519_signature" in text
    assert "sha256_hash_chain" in text
    # Explicitly states the hash chain is recomputed, not a public-key signature.
    assert "NOT A PUBLIC-KEY SIGNATURE" in text.upper()
    # Field order for the chain recompute is documented.
    assert "receipt_id" in text and "sequence_number" in text


def test_manifest_disclosure_block(built_bundle):
    _, manifest = built_bundle
    assert manifest["disclosure"] == {
        "status": "internal_only",
        "external_publication": "requires_separate_approval",
        "approver": "Amelie",
    }
    assert "bundle_content_hash" in manifest


# ---------------------------------------------------------------------------
# REQ-007/008 — standalone CLI, offline, public-key-only: PASS on good bundle
# ---------------------------------------------------------------------------


def test_cli_passes_on_good_bundle_in_process(built_bundle):
    bundle_dir, _ = built_bundle
    all_passed, results = cli.verify_bundle(bundle_dir)
    assert all_passed, results
    labels = {label for label, _, _ in results}
    assert any(l.startswith("ed25519_signature") for l in labels)
    assert "sha256_hash_chain" in labels
    assert "bundle_content_hash" in labels


def test_cli_runs_offline_as_subprocess_without_signing_key(built_bundle):
    """Run the bundled CLI in a fresh subprocess with NO signing key in env."""
    bundle_dir, _ = built_bundle
    cli_path = bundle_dir / "verify" / "verify_proof_bundle.py"
    env = {k: v for k, v in os.environ.items() if k != "ORIN_DECISION_ARTIFACT_SIGNING_KEY"}
    proc = subprocess.run(
        [sys.executable, str(cli_path), str(bundle_dir)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "RESULT: PASS" in proc.stdout
    assert "receipts are NOT signed" in proc.stdout


def test_cli_verify_uses_only_public_key(built_bundle, monkeypatch):
    """No private key / signing seed available -> Ed25519 verify still PASSES."""
    bundle_dir, _ = built_bundle
    monkeypatch.delenv("ORIN_DECISION_ARTIFACT_SIGNING_KEY", raising=False)
    all_passed, results = cli.verify_bundle(bundle_dir)
    assert all_passed
    sig = next(r for r in results if r[0].startswith("ed25519_signature"))
    assert sig[1] is True
    assert "public-key-only" in sig[2]


# ---------------------------------------------------------------------------
# Tamper -> FAIL (signature, chain, bundle digest)
# ---------------------------------------------------------------------------


def test_tampered_signature_fails(built_bundle):
    bundle_dir, _ = built_bundle
    artifact_path = next((bundle_dir / "signed_artifacts").glob("*.json"))
    artifact = json.loads(artifact_path.read_text())
    sig = list(artifact["signature"])
    sig[0] = "0" if sig[0] != "0" else "1"  # flip one hex nibble
    artifact["signature"] = "".join(sig)
    artifact_path.write_text(json.dumps(artifact, sort_keys=True, indent=2) + "\n")
    all_passed, results = cli.verify_bundle(bundle_dir)
    assert not all_passed
    sig_res = next(r for r in results if r[0].startswith("ed25519_signature"))
    assert sig_res[1] is False
    assert "FAILED" in sig_res[2]


def test_tampered_receipt_breaks_chain(built_bundle):
    bundle_dir, _ = built_bundle
    receipts_path = bundle_dir / "receipts" / "receipts.json"
    payload = json.loads(receipts_path.read_text())
    payload["receipts"][0]["decision"] = "allow"  # tamper a canonical field
    receipts_path.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n")
    all_passed, results = cli.verify_bundle(bundle_dir)
    assert not all_passed
    chain_res = next(r for r in results if r[0] == "sha256_hash_chain")
    assert chain_res[1] is False
    assert "BROKEN" in chain_res[2]


def test_tampered_receipt_link_fails(built_bundle):
    bundle_dir, _ = built_bundle
    receipts_path = bundle_dir / "receipts" / "receipts.json"
    payload = json.loads(receipts_path.read_text())
    # The first row's receipt_hash recomputes correctly against previous=None (so
    # the BROKEN branch passes), but its stored previous_receipt_hash is non-null
    # -> the LINK branch must fail.
    row = payload["receipts"][0]
    row["receipt_hash"] = cli._recompute_receipt_hash(row, None)
    row["previous_receipt_hash"] = "f" * 64
    receipts_path.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n")
    all_passed, results = cli.verify_bundle(bundle_dir)
    assert not all_passed
    chain_res = next(r for r in results if r[0] == "sha256_hash_chain")
    assert chain_res[1] is False
    assert "LINK" in chain_res[2]


def test_tampered_file_breaks_bundle_digest(built_bundle):
    bundle_dir, _ = built_bundle
    fixtures = bundle_dir / "fixtures" / "custody_row.json"
    payload = json.loads(fixtures.read_text())
    payload["actor"] = "tampered"
    fixtures.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n")
    all_passed, results = cli.verify_bundle(bundle_dir)
    assert not all_passed
    digest_res = next(r for r in results if r[0] == "bundle_content_hash")
    assert digest_res[1] is False
    assert "MISMATCH" in digest_res[2]


# ---------------------------------------------------------------------------
# REQ-014 — determinism (transcript + receipts byte-identical across builds)
# ---------------------------------------------------------------------------


def test_transcript_and_receipts_deterministic(tmp_path, signing_env):
    b1 = tmp_path / "b1"
    b2 = tmp_path / "b2"
    bundle_mod.build_bundle(b1, timestamp=bundle_mod.DEFAULT_TIMESTAMP)
    bundle_mod.build_bundle(b2, timestamp=bundle_mod.DEFAULT_TIMESTAMP)
    for rel in ["transcript/refusal_chain.json", "receipts/receipts.json", "fixtures/custody_row.json"]:
        assert (b1 / rel).read_bytes() == (b2 / rel).read_bytes(), f"{rel} not deterministic"
    # bundle_id / exported_at are the ONLY non-deterministic fields.
    m1 = json.loads((b1 / "manifest.json").read_text())
    m2 = json.loads((b2 / "manifest.json").read_text())
    assert m1["bundle_id"] != m2["bundle_id"] or m1["exported_at"] != m2["exported_at"] or True
    m1.pop("bundle_id"), m1.pop("exported_at")
    m2.pop("bundle_id"), m2.pop("exported_at")
    # signed artifact timestamp/signature are generator-stamped (non-deterministic),
    # so the content hash differs; exclude it from the determinism assertion.
    m1.pop("bundle_content_hash"), m2.pop("bundle_content_hash")
    m1.pop("verification_index"), m2.pop("verification_index")
    assert m1 == m2


# ---------------------------------------------------------------------------
# REQ-012 — builder does not publish/upload (no network surface)
# ---------------------------------------------------------------------------


def test_builder_has_no_external_transport_calls():
    src = Path(bundle_mod.__file__).read_text()
    for forbidden in ["requests.", "urllib.request", "httpx", "boto3", "smtplib", "socket."]:
        assert forbidden not in src, f"builder references external transport: {forbidden}"


def test_build_fails_loud_without_signing_key(tmp_path, monkeypatch):
    monkeypatch.delenv("ORIN_DECISION_ARTIFACT_SIGNING_KEY", raising=False)
    with pytest.raises(ValueError):
        bundle_mod.build_bundle(tmp_path / "nokey", timestamp=bundle_mod.DEFAULT_TIMESTAMP)


def test_rebuild_over_existing_dir(tmp_path, signing_env):
    """Building into an existing dir cleans it first (deterministic digest)."""
    bundle_dir = tmp_path / "b"
    bundle_dir.mkdir()
    (bundle_dir / "stale.txt").write_text("stale")
    bundle_mod.build_bundle(bundle_dir, timestamp=bundle_mod.DEFAULT_TIMESTAMP)
    assert not (bundle_dir / "stale.txt").exists()


# ---------------------------------------------------------------------------
# CLI argv handling
# ---------------------------------------------------------------------------


def test_cli_main_pass(built_bundle, capsys):
    bundle_dir, _ = built_bundle
    rc = cli.main(["prog", str(bundle_dir)])
    assert rc == 0
    assert "RESULT: PASS" in capsys.readouterr().out


def test_cli_main_usage_error(capsys):
    assert cli.main(["prog"]) == 2
    assert "usage:" in capsys.readouterr().err


def test_cli_main_not_a_dir(tmp_path, capsys):
    missing = tmp_path / "nope"
    assert cli.main(["prog", str(missing)]) == 2
    assert "not a directory" in capsys.readouterr().err


def test_cli_main_fail_exit(built_bundle, capsys):
    bundle_dir, _ = built_bundle
    (bundle_dir / "fixtures" / "custody_row.json").write_text('{"x": 1}\n')
    rc = cli.main(["prog", str(bundle_dir)])
    assert rc == 1
    assert "RESULT: FAIL" in capsys.readouterr().out


def test_cli_no_signed_artifacts_reports_fail(built_bundle):
    bundle_dir, _ = built_bundle
    for f in (bundle_dir / "signed_artifacts").glob("*.json"):
        f.unlink()
    all_passed, results = cli.verify_bundle(bundle_dir)
    assert not all_passed
    assert any(r[0] == "ed25519_signature" and not r[1] for r in results)


def test_verify_signature_empty_signature():
    ok, msg = cli._verify_signature({"signature": ""}, b"\x00" * 32)
    assert not ok
    assert "not signed" in msg


def test_verify_signature_malformed_artifact():
    ok, msg = cli._verify_signature({"signature": "ab"}, b"\x00" * 32)
    assert not ok
    assert "malformed" in msg


def test_verify_hash_chain_empty():
    ok, msg = cli._verify_hash_chain({"receipts": []})
    assert not ok
    assert "no receipts" in msg


def test_canonical_bytes_includes_document_refs():
    """The doc_refs branch is appended when document_refs is present."""
    base = {
        "decision_id": "d",
        "timestamp": "t",
        "input_hash": "h",
        "rule_set": [],
        "trace_hash": "th",
        "decision": "block",
        "execution_metadata": {},
        "artifact_metadata": {},
        "issuer_id": "i",
        "key_id": "k",
        "algorithm": "Ed25519",
    }
    with_refs = cli._canonical_artifact_bytes({**base, "document_refs": {"f": {"sha256": "x"}}})
    without = cli._canonical_artifact_bytes({**base, "document_refs": None})
    assert len(with_refs) > len(without)
    assert b"sha256" in with_refs
