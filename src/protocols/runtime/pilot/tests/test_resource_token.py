"""WQ-PILOT-10 — resource-side capability token: fail-closed at the asset."""
import pytest

from src.protocols.runtime.pilot.resource_token import (
    CapabilityToken,
    ResourceDenied,
    ResourceGuard,
    hmac_signer,
    hmac_verifier,
    issue_token,
)

KEY = b"pilot-secret-key"
SIGN = hmac_signer(KEY)
VERIFY = hmac_verifier(KEY)
ISSUED = "2026-06-10T00:00:00+00:00"
NOW_OK = "2026-06-10T00:00:30+00:00"      # within ttl
NOW_LATE = "2026-06-10T00:10:00+00:00"    # past ttl


def _row(**over):
    d = dict(
        ai_action_id="aa-1", encounter_id="enc-1", record_id="rec-1", scenario=5,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:rec-1",
        actor="system:bot", org="org-test", decision_point="lab_order", rule_invoked="R-5@v1",
    )
    d.update(over)
    return d


def _issue(**over):
    return issue_token(_row(**over), nonce="n-1", issued_at=ISSUED, ttl_seconds=60,
                       sign=SIGN, timestamp=ISSUED)


class Resource:
    """A stand-in protected asset (a DB/API write). Side-effecting."""
    def __init__(self):
        self.writes = 0

    def write(self):
        self.writes += 1
        return "written"


# --- issuance: token only when permitted ------------------------------------

def test_issue_token_on_allow():
    tok = _issue()
    assert isinstance(tok, CapabilityToken)
    assert tok.ai_action_id == "aa-1"
    assert tok.evidence_hash.startswith("sha256:")
    assert tok.signature


def test_issue_token_on_warn():
    # scenario 3 + partial consent -> Warn (proceeds with oversight) -> token minted
    tok = _issue(scenario=3, decision_point="ambient", consent_status="Partial")
    assert isinstance(tok, CapabilityToken)


def test_no_token_on_block_hold_escalate():
    assert _issue(scenario=3, decision_point="ambient", vendor_location="Offshore-Blocked") is None  # Block
    assert _issue(scenario=3, decision_point="ambient", vendor_location="Domestic-Pending") is None   # Hold
    assert _issue(scenario=1, decision_point="triage", failure_mode_id="F-06") is None                # Escalate


# --- admission: resource acts ONLY with a valid token -----------------------

def _guard():
    return ResourceGuard(verify=VERIFY)


def _admit(guard, tok, res, *, now=NOW_OK):
    return guard.admit(tok, res.write, expected_action_id="aa-1",
                       expected_evidence_hash=tok.evidence_hash if tok else "x", now=now)


def test_valid_token_admits_action_once():
    tok = _issue(); res = Resource()
    out = _admit(_guard(), tok, res)
    assert out == "written"
    assert res.writes == 1


def test_no_token_is_refused_bypass():
    # caller bypassed OBEXGATE entirely -> no token -> resource refuses
    res = Resource()
    with pytest.raises(ResourceDenied) as ei:
        _guard().admit(None, res.write, expected_action_id="aa-1",
                       expected_evidence_hash="x", now=NOW_OK)
    assert ei.value.reason == "no_token"
    assert res.writes == 0


def test_forged_signature_refused():
    tok = _issue(); res = Resource()
    forged = CapabilityToken(tok.ai_action_id, tok.evidence_hash, tok.nonce,
                             tok.issued_at, tok.expires_at, "sha256:forged")
    with pytest.raises(ResourceDenied) as ei:
        _admit(_guard(), forged, res)
    assert ei.value.reason == "bad_signature"
    assert res.writes == 0


def test_wrong_key_refused():
    tok = _issue(); res = Resource()
    guard = ResourceGuard(verify=hmac_verifier(b"different-key"))
    with pytest.raises(ResourceDenied) as ei:
        _admit(guard, tok, res)
    assert ei.value.reason == "bad_signature"
    assert res.writes == 0


def test_action_id_mismatch_refused():
    tok = _issue(); res = Resource()
    with pytest.raises(ResourceDenied) as ei:
        _guard().admit(tok, res.write, expected_action_id="other",
                       expected_evidence_hash=tok.evidence_hash, now=NOW_OK)
    assert ei.value.reason == "action_mismatch"
    assert res.writes == 0


def test_content_mismatch_refused():
    # token minted for a different row's content
    tok = _issue(); res = Resource()
    with pytest.raises(ResourceDenied) as ei:
        _guard().admit(tok, res.write, expected_action_id="aa-1",
                       expected_evidence_hash="sha256:different-content", now=NOW_OK)
    assert ei.value.reason == "content_mismatch"
    assert res.writes == 0


def test_expired_token_refused():
    tok = _issue(); res = Resource()
    with pytest.raises(ResourceDenied) as ei:
        _admit(_guard(), tok, res, now=NOW_LATE)
    assert ei.value.reason == "expired"
    assert res.writes == 0


def test_replay_refused_single_use():
    tok = _issue(); res = Resource(); guard = _guard()
    assert _admit(guard, tok, res) == "written"      # first use ok
    with pytest.raises(ResourceDenied) as ei:
        _admit(guard, tok, res)                      # replay same token
    assert ei.value.reason == "replay"
    assert res.writes == 1                            # action ran exactly once


def test_token_to_dict_roundtrips_fields():
    tok = _issue()
    d = tok.to_dict()
    assert set(d) == {"ai_action_id", "evidence_hash", "nonce", "issued_at", "expires_at", "signature"}
