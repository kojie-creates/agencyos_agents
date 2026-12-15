"""WQ-SEC-017 — authority_drift covered by the receipt integrity hash (versioned).

v2 receipts cover authority_drift; the hash moves when drift changes. v1
receipts (historical, no hash_rule_version) still verify exactly as before
(authority_drift + the version marker excluded).
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    compute_receipt_hash,
    generate_trust_receipt,
)


def _receipt(**overrides):
    base = dict(
        receipt_id="r-1", decision_id="d-1", action_id="a-1", trace_id="t-1",
        boundary_state=BoundaryState.deny, production_event=True, simulated=False,
        action_type="claim", reason_code="rc", decision_outcome="denied",
        artifact_content_hash="h" * 64,
    )
    base.update(overrides)
    return generate_trust_receipt(**base)


DRIFT_A = [{"scope": "billing", "severity": "high"}]
DRIFT_B = [{"scope": "billing", "severity": "critical"}]


class TestV2CoversDrift:
    def test_new_receipts_seal_as_v2(self):
        assert _receipt().hash_rule_version == "v2"

    def test_hash_moves_when_authority_drift_changes(self):
        h_none = _receipt(authority_drift=None).receipt_hash
        h_a = _receipt(authority_drift=DRIFT_A).receipt_hash
        h_b = _receipt(authority_drift=DRIFT_B).receipt_hash
        assert h_none != h_a != h_b
        assert h_none != h_b

    def test_v2_recompute_matches_stored(self):
        r = _receipt(authority_drift=DRIFT_A)
        assert compute_receipt_hash(r.to_dict()) == r.receipt_hash

    def test_tampering_drift_breaks_v2_hash(self):
        r = _receipt(authority_drift=DRIFT_A)
        tampered = {**r.to_dict(), "authority_drift": DRIFT_B}
        assert compute_receipt_hash(tampered) != r.receipt_hash


class TestV1BackCompat:
    def test_v1_dict_hashes_as_legacy(self):
        # A historical receipt: no hash_rule_version, authority_drift present.
        # Legacy rule excluded receipt_hash + authority_drift; v1 must also
        # exclude the (absent) version marker so the digest is unchanged.
        legacy = {
            "receipt_id": "r-old", "decision_id": "d", "action_id": "a",
            "trace_id": "t", "boundary_state": "deny", "production_event": True,
            "simulated": False, "action_type": "x", "reason_code": "rc",
            "decision_outcome": "denied", "artifact_content_hash": "h" * 64,
            "generated_at": "2026-01-01T00:00:00+00:00",
            "authority_drift": DRIFT_A,
        }
        # Reference digest under the original rule (drop receipt_hash + authority_drift).
        import hashlib, json
        ref_content = {k: v for k, v in legacy.items()
                       if k not in ("receipt_hash", "authority_drift")}
        ref = hashlib.sha256(
            json.dumps(ref_content, sort_keys=True, ensure_ascii=True).encode()
        ).hexdigest()
        assert compute_receipt_hash(legacy) == ref

    def test_v1_drift_change_does_not_move_hash(self):
        # Under v1 the historical guarantee holds: drift was never covered.
        base = {
            "receipt_id": "r", "decision_id": "d", "action_id": "a", "trace_id": "t",
            "boundary_state": "deny", "production_event": True, "simulated": False,
            "action_type": "x", "reason_code": "rc", "decision_outcome": "denied",
            "artifact_content_hash": "h" * 64,
            "generated_at": "2026-01-01T00:00:00+00:00",
        }
        h_a = compute_receipt_hash({**base, "authority_drift": DRIFT_A})
        h_b = compute_receipt_hash({**base, "authority_drift": DRIFT_B})
        assert h_a == h_b  # v1 unchanged behaviour


class TestValidation:
    def test_invalid_hash_rule_version_rejected(self):
        with pytest.raises(ValueError, match="hash_rule_version"):
            _receipt(hash_rule_version="v9")
