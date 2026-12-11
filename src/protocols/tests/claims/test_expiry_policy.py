"""WQ-UNI-3358 — tests for expiry policy + sweeper."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import List

import pytest
import yaml

from src.protocols.runtime.claims.expiry_policy import (
    ExpiryPolicy,
    ExpiryPolicyStore,
    ExpiryRule,
    UnknownClaimKindError,
    ValidationError,
    load_policy,
)
from src.protocols.runtime.claims.expiry_sweeper import (
    Claim,
    ClaimEscalatedEvent,
    ClaimExpiredEvent,
    ExpirySweeper,
    _escalate,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write(tmp_path, payload) -> str:
    p = tmp_path / "expiry_policy.yaml"
    p.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return str(p)


def _valid_payload(**rule_overrides):
    rule = {
        "window_days": 7,
        "severity_on_expiry": "medium",
        "grace_period_days": 2,
        "escalation_step": 1,
    }
    rule.update(rule_overrides)
    return {"version": "v1", "rules": {"regulation": rule}}


class _MemStore:
    def __init__(self, claims: List[Claim]) -> None:
        self.claims = claims

    def iter_active_claims(self):
        return list(self.claims)


# ---------------------------------------------------------------------------
# REQ-1: loader validation
# ---------------------------------------------------------------------------


def test_load_policy_happy_path(tmp_path):
    path = _write(tmp_path, _valid_payload())
    policy = load_policy(path)
    assert isinstance(policy, ExpiryPolicy)
    assert policy.version == "v1"
    assert policy.rules["regulation"].window_days == 7


def test_default_policy_path_resolves_to_repo_root():
    from src.protocols.runtime.claims.expiry_policy import _default_policy_path
    p = _default_policy_path()
    assert p.endswith(os.path.join("context", "governance", "expiry_policy.yaml"))


def test_load_policy_uses_default_path(monkeypatch, tmp_path):
    path = _write(tmp_path, _valid_payload())
    monkeypatch.setattr(
        "runtime.claims.expiry_policy._default_policy_path",
        lambda: path,
    )
    policy = load_policy()
    assert policy.version == "v1"


def test_load_real_governance_file():
    # Confirms the shipped context/governance/expiry_policy.yaml is valid.
    here = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(os.path.dirname(here))
    real = os.path.join(repo_root, "context", "governance", "expiry_policy.yaml")
    policy = load_policy(real)
    assert policy.version
    for kind in ("regulation", "competitor", "model_behavior", "deployment_status",
                 "engine_count", "pricing", "coverage"):
        assert kind in policy.rules


def test_load_policy_rejects_non_mapping_root(tmp_path):
    p = tmp_path / "policy.yaml"
    p.write_text("- a\n- b\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="root must be a mapping"):
        load_policy(str(p))


def test_load_policy_rejects_missing_version(tmp_path):
    payload = _valid_payload()
    del payload["version"]
    with pytest.raises(ValidationError, match="version"):
        load_policy(_write(tmp_path, payload))


def test_load_policy_rejects_empty_version(tmp_path):
    payload = _valid_payload()
    payload["version"] = ""
    with pytest.raises(ValidationError, match="version"):
        load_policy(_write(tmp_path, payload))


def test_load_policy_rejects_missing_rules(tmp_path):
    with pytest.raises(ValidationError, match="rules"):
        load_policy(_write(tmp_path, {"version": "v1"}))


def test_load_policy_rejects_empty_rules(tmp_path):
    with pytest.raises(ValidationError, match="rules"):
        load_policy(_write(tmp_path, {"version": "v1", "rules": {}}))


def test_load_policy_rejects_non_string_claim_kind(tmp_path):
    p = tmp_path / "policy.yaml"
    # YAML int key
    p.write_text("version: v1\nrules:\n  1: {window_days: 1, severity_on_expiry: low, grace_period_days: 0, escalation_step: 0}\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="claim_kind keys"):
        load_policy(str(p))


def test_load_policy_rejects_non_dict_rule(tmp_path):
    payload = {"version": "v1", "rules": {"regulation": "not-a-dict"}}
    with pytest.raises(ValidationError, match="must be a mapping"):
        load_policy(_write(tmp_path, payload))


def test_load_policy_rejects_missing_rule_keys(tmp_path):
    payload = {"version": "v1", "rules": {"regulation": {"window_days": 1}}}
    with pytest.raises(ValidationError, match="missing keys"):
        load_policy(_write(tmp_path, payload))


@pytest.mark.parametrize("bad", [0, -1, "7", 1.5, True])
def test_load_policy_rejects_bad_window(tmp_path, bad):
    payload = _valid_payload(window_days=bad)
    with pytest.raises(ValidationError, match="window_days"):
        load_policy(_write(tmp_path, payload))


@pytest.mark.parametrize("bad", [-1, "0", 1.0, False])
def test_load_policy_rejects_bad_grace(tmp_path, bad):
    # bool=False is int subclass so we explicitly reject; -1 negative; non-int rejected.
    payload = _valid_payload(grace_period_days=bad)
    with pytest.raises(ValidationError, match="grace_period_days"):
        load_policy(_write(tmp_path, payload))


@pytest.mark.parametrize("bad", [-1, 4, "1", True])
def test_load_policy_rejects_bad_step(tmp_path, bad):
    payload = _valid_payload(escalation_step=bad)
    with pytest.raises(ValidationError, match="escalation_step"):
        load_policy(_write(tmp_path, payload))


def test_load_policy_rejects_unknown_severity(tmp_path):
    payload = _valid_payload(severity_on_expiry="catastrophic")
    with pytest.raises(ValidationError, match="severity_on_expiry"):
        load_policy(_write(tmp_path, payload))


# ---------------------------------------------------------------------------
# REQ-2: ExpiryPolicyStore lookups
# ---------------------------------------------------------------------------


def _store(tmp_path) -> ExpiryPolicyStore:
    return ExpiryPolicyStore.from_file(_write(tmp_path, _valid_payload()))


def test_store_lookups(tmp_path):
    s = _store(tmp_path)
    assert s.window_for("regulation") == 7
    assert s.severity_for("regulation") == "medium"
    assert s.grace_for("regulation") == 2
    assert s.escalation_step_for("regulation") == 1
    assert s.version == "v1"
    assert s.known_kinds() == ("regulation",)


def test_store_unknown_kind_raises(tmp_path):
    s = _store(tmp_path)
    with pytest.raises(UnknownClaimKindError) as exc:
        s.window_for("nope")
    assert exc.value.claim_kind == "nope"


def test_store_direct_construction():
    policy = ExpiryPolicy(
        version="x",
        rules={"k": ExpiryRule(window_days=1, severity_on_expiry="low",
                                grace_period_days=0, escalation_step=0)},
    )
    s = ExpiryPolicyStore(policy)
    assert s.window_for("k") == 1


# ---------------------------------------------------------------------------
# Severity escalation helper
# ---------------------------------------------------------------------------


def test_escalate_caps_at_critical():
    assert _escalate("high", 1) == "critical"
    assert _escalate("critical", 5) == "critical"
    assert _escalate("low", 2) == "high"
    assert _escalate("medium", 0) == "medium"
    assert _escalate("low", -5) == "low"  # negative notches treated as zero


# ---------------------------------------------------------------------------
# REQ-3: Sweeper idempotence + fake clock
# ---------------------------------------------------------------------------


def _fake_clock(seq):
    it = iter(seq)
    return lambda: next(it)


def test_sweeper_emits_expired_when_window_exceeded(tmp_path):
    store_p = _store(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    claim = Claim("c1", "regulation", base)
    store = _MemStore([claim])
    # Window=7, grace=2 → 8 days places claim in expired-but-not-escalated zone.
    sw = ExpirySweeper(store, store_p, clock=_fake_clock([base + timedelta(days=8)]))
    events = sw.sweep()
    assert len(events) == 1
    e = events[0]
    assert isinstance(e, ClaimExpiredEvent)
    assert e.claim_id == "c1"
    assert e.severity == "medium"
    assert e.policy_version == "v1"


def test_sweeper_no_event_when_within_window(tmp_path):
    store_p = _store(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    claim = Claim("c1", "regulation", base)
    store = _MemStore([claim])
    sw = ExpirySweeper(store, store_p, clock=_fake_clock([base + timedelta(days=5)]))
    assert sw.sweep() == []


def test_sweeper_idempotent_until_reverification(tmp_path):
    store_p = _store(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    claim = Claim("c1", "regulation", base)
    store = _MemStore([claim])
    clock_times = iter([
        base + timedelta(days=8),   # first sweep — expires (no escalation yet)
        base + timedelta(days=8, hours=12),  # second sweep — silent (idempotent)
        base + timedelta(days=8, hours=18),  # third sweep — silent (still no reverify)
    ])
    sw = ExpirySweeper(store, store_p, clock=lambda: next(clock_times))
    assert len(sw.sweep()) == 1
    assert sw.sweep() == []
    assert sw.sweep() == []


def test_sweeper_reemits_after_reverification(tmp_path):
    store_p = _store(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    claim = Claim("c1", "regulation", base)
    store = _MemStore([claim])
    times = iter([
        base + timedelta(days=8),                 # expire #1 (no escalation)
        base + timedelta(days=11, hours=12),      # silent (within window after reverify)
        base + timedelta(days=19, hours=12),      # expire #2 (no escalation)
    ])
    sw = ExpirySweeper(store, store_p, clock=lambda: next(times))
    first = sw.sweep()
    assert len(first) == 1 and isinstance(first[0], ClaimExpiredEvent)
    # Re-verify the claim — bump last_verified_at forward.
    claim.last_verified_at = base + timedelta(days=11)
    assert sw.sweep() == []  # memo reset, age below window
    # Now days pass again past window (age = 8.5d > 7d, ≤ 9d → no escalation).
    second = sw.sweep()
    assert len(second) == 1 and isinstance(second[0], ClaimExpiredEvent)


# ---------------------------------------------------------------------------
# REQ-4: Escalation past grace
# ---------------------------------------------------------------------------


def test_sweeper_escalates_past_grace(tmp_path):
    store_p = _store(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    claim = Claim("c1", "regulation", base)
    store = _MemStore([claim])
    # window=7, grace=2 → escalate when age > 9 days.
    sw = ExpirySweeper(store, store_p, clock=_fake_clock([base + timedelta(days=10)]))
    events = sw.sweep()
    assert len(events) == 2
    expired, escalated = events
    assert isinstance(expired, ClaimExpiredEvent)
    assert isinstance(escalated, ClaimEscalatedEvent)
    assert escalated.prior_severity == "medium"
    assert escalated.new_severity == "high"
    assert escalated.policy_version == "v1"


def test_sweeper_escalation_idempotent(tmp_path):
    store_p = _store(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    claim = Claim("c1", "regulation", base)
    store = _MemStore([claim])
    times = iter([base + timedelta(days=10), base + timedelta(days=12)])
    sw = ExpirySweeper(store, store_p, clock=lambda: next(times))
    assert len(sw.sweep()) == 2
    assert sw.sweep() == []  # second sweep — both already emitted


def test_sweeper_escalation_capped_at_critical(tmp_path):
    payload = _valid_payload(severity_on_expiry="critical", escalation_step=2)
    store_p = ExpiryPolicyStore.from_file(_write(tmp_path, payload))
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store = _MemStore([Claim("c1", "regulation", base)])
    sw = ExpirySweeper(store, store_p, clock=_fake_clock([base + timedelta(days=20)]))
    events = sw.sweep()
    # Only expired event — escalation produces no event (already at critical).
    assert len(events) == 1
    assert isinstance(events[0], ClaimExpiredEvent)
    assert events[0].severity == "critical"


def test_sweeper_no_escalation_when_step_zero(tmp_path):
    payload = _valid_payload(escalation_step=0)
    store_p = ExpiryPolicyStore.from_file(_write(tmp_path, payload))
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store = _MemStore([Claim("c1", "regulation", base)])
    sw = ExpirySweeper(store, store_p, clock=_fake_clock([base + timedelta(days=20)]))
    events = sw.sweep()
    assert len(events) == 1
    assert isinstance(events[0], ClaimExpiredEvent)


# ---------------------------------------------------------------------------
# Unknown claim_kind handling in sweeper
# ---------------------------------------------------------------------------


def test_sweeper_skips_unknown_kind_by_default(tmp_path):
    store_p = _store(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store = _MemStore([Claim("c1", "unknown_kind", base)])
    sw = ExpirySweeper(store, store_p, clock=_fake_clock([base + timedelta(days=99)]))
    assert sw.sweep() == []


def test_sweeper_strict_unknown_raises(tmp_path):
    store_p = _store(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store = _MemStore([Claim("c1", "unknown_kind", base)])
    sw = ExpirySweeper(
        store, store_p,
        clock=_fake_clock([base + timedelta(days=99)]),
        strict_unknown=True,
    )
    with pytest.raises(UnknownClaimKindError):
        sw.sweep()


def test_sweeper_default_clock(tmp_path):
    """Construct without explicit clock; relies on datetime.now."""
    store_p = _store(tmp_path)
    very_old = datetime(2000, 1, 1, tzinfo=timezone.utc)
    store = _MemStore([Claim("c1", "regulation", very_old)])
    sw = ExpirySweeper(store, store_p)
    events = sw.sweep()
    assert len(events) >= 1


# ---------------------------------------------------------------------------
# REQ-5: Policy versioning round-trip
# ---------------------------------------------------------------------------


def test_policy_version_round_trip(tmp_path):
    payload = _valid_payload()
    payload["version"] = "2026-05-17.42"
    store_p = ExpiryPolicyStore.from_file(_write(tmp_path, payload))
    assert store_p.version == "2026-05-17.42"
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store = _MemStore([Claim("c1", "regulation", base)])
    sw = ExpirySweeper(store, store_p, clock=_fake_clock([base + timedelta(days=20)]))
    events = sw.sweep()
    for ev in events:
        assert ev.policy_version == "2026-05-17.42"
