"""
Tests for WQ-356 — Feature Flags & Safe Rollout Mechanism.

Coverage:
    - FlagState enum values
    - RolloutRule.is_allowed
    - FeatureFlag.to_dict round-trip
    - FeatureFlagStore: register, update, set_rollout, disable, get, all_flags
    - evaluator.evaluate: ENABLED, DISABLED, ROLLOUT, missing-key paths
    - Instant disable: evaluate returns False immediately after disable()
    - Per-org rollout: only allowlisted orgs receive True
    - Disable cannot be bypassed via set_rollout
"""

import pytest

from src.protocols.runtime.feature_flags.schema import FeatureFlag, FlagState, RolloutRule
from src.protocols.runtime.feature_flags.store import FeatureFlagStore
from src.protocols.runtime.feature_flags.evaluator import evaluate


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------

class TestFlagState:
    def test_values(self):
        assert FlagState.ENABLED.value == "enabled"
        assert FlagState.DISABLED.value == "disabled"
        assert FlagState.ROLLOUT.value == "rollout"


class TestRolloutRule:
    def test_is_allowed_true(self):
        rule = RolloutRule(org_allowlist=frozenset({"org-1", "org-2"}))
        assert rule.is_allowed("org-1") is True

    def test_is_allowed_false(self):
        rule = RolloutRule(org_allowlist=frozenset({"org-1"}))
        assert rule.is_allowed("org-99") is False

    def test_empty_allowlist(self):
        rule = RolloutRule()
        assert rule.is_allowed("org-1") is False

    def test_to_dict_keys(self):
        rule = RolloutRule(org_allowlist=frozenset({"org-a"}), description="test")
        d = rule.to_dict()
        assert set(d.keys()) == {"org_allowlist", "description"}
        assert d["description"] == "test"
        assert "org-a" in d["org_allowlist"]


class TestFeatureFlag:
    def test_to_dict_enabled(self):
        flag = FeatureFlag(key="flag-x", state=FlagState.ENABLED, description="x")
        d = flag.to_dict()
        assert d["key"] == "flag-x"
        assert d["state"] == "enabled"
        assert d["rollout_rule"] is None

    def test_to_dict_rollout(self):
        rule = RolloutRule(org_allowlist=frozenset({"org-1"}))
        flag = FeatureFlag(key="flag-y", state=FlagState.ROLLOUT, rollout_rule=rule)
        d = flag.to_dict()
        assert d["state"] == "rollout"
        assert d["rollout_rule"] is not None
        assert "org-1" in d["rollout_rule"]["org_allowlist"]


# ---------------------------------------------------------------------------
# Store tests
# ---------------------------------------------------------------------------

class TestFeatureFlagStore:
    def _store_with(self, *flags: FeatureFlag) -> FeatureFlagStore:
        s = FeatureFlagStore()
        for f in flags:
            s.register(f)
        return s

    def test_register_and_get(self):
        flag = FeatureFlag(key="k1", state=FlagState.ENABLED)
        s = self._store_with(flag)
        assert s.get("k1") is flag

    def test_get_missing_returns_none(self):
        s = FeatureFlagStore()
        assert s.get("nonexistent") is None

    def test_register_duplicate_raises(self):
        flag = FeatureFlag(key="dup", state=FlagState.ENABLED)
        s = self._store_with(flag)
        with pytest.raises(ValueError, match="already registered"):
            s.register(FeatureFlag(key="dup", state=FlagState.DISABLED))

    def test_update_replaces_flag(self):
        flag = FeatureFlag(key="upd", state=FlagState.ENABLED)
        s = self._store_with(flag)
        updated = FeatureFlag(key="upd", state=FlagState.DISABLED)
        s.update(updated)
        assert s.get("upd").state == FlagState.DISABLED

    def test_update_unregistered_raises(self):
        s = FeatureFlagStore()
        with pytest.raises(KeyError):
            s.update(FeatureFlag(key="ghost", state=FlagState.ENABLED))

    def test_disable_sets_disabled_state(self):
        flag = FeatureFlag(key="d1", state=FlagState.ENABLED)
        s = self._store_with(flag)
        s.disable("d1")
        assert s.get("d1").state == FlagState.DISABLED

    def test_disable_clears_rollout_rule(self):
        rule = RolloutRule(org_allowlist=frozenset({"org-1"}))
        flag = FeatureFlag(key="d2", state=FlagState.ROLLOUT, rollout_rule=rule)
        s = self._store_with(flag)
        s.disable("d2")
        assert s.get("d2").rollout_rule is None

    def test_disable_missing_raises(self):
        s = FeatureFlagStore()
        with pytest.raises(KeyError):
            s.disable("ghost")

    def test_set_rollout_transitions_state(self):
        flag = FeatureFlag(key="r1", state=FlagState.ENABLED)
        s = self._store_with(flag)
        s.set_rollout("r1", frozenset({"org-5"}), description="pilot")
        f = s.get("r1")
        assert f.state == FlagState.ROLLOUT
        assert f.rollout_rule.is_allowed("org-5")
        assert not f.rollout_rule.is_allowed("org-9")

    def test_set_rollout_on_disabled_is_noop(self):
        flag = FeatureFlag(key="r2", state=FlagState.DISABLED)
        s = self._store_with(flag)
        s.set_rollout("r2", frozenset({"org-1"}))
        # Must remain DISABLED
        assert s.get("r2").state == FlagState.DISABLED

    def test_set_rollout_missing_raises(self):
        s = FeatureFlagStore()
        with pytest.raises(KeyError):
            s.set_rollout("ghost", frozenset())

    def test_all_flags_returns_all(self):
        flags = [
            FeatureFlag(key="a", state=FlagState.ENABLED),
            FeatureFlag(key="b", state=FlagState.DISABLED),
        ]
        s = FeatureFlagStore()
        for f in flags:
            s.register(f)
        keys = {f.key for f in s.all_flags()}
        assert keys == {"a", "b"}

    def test_to_dict_structure(self):
        flag = FeatureFlag(key="td", state=FlagState.ENABLED)
        s = self._store_with(flag)
        d = s.to_dict()
        assert "td" in d
        assert d["td"]["state"] == "enabled"


# ---------------------------------------------------------------------------
# Evaluator tests
# ---------------------------------------------------------------------------

class TestEvaluate:
    def _store_with(self, *flags: FeatureFlag) -> FeatureFlagStore:
        s = FeatureFlagStore()
        for f in flags:
            s.register(f)
        return s

    def test_enabled_returns_true_for_any_org(self):
        s = self._store_with(FeatureFlag(key="e1", state=FlagState.ENABLED))
        assert evaluate(s, "org-any", "e1") is True
        assert evaluate(s, "org-other", "e1") is True

    def test_disabled_returns_false_for_any_org(self):
        s = self._store_with(FeatureFlag(key="e2", state=FlagState.DISABLED))
        assert evaluate(s, "org-any", "e2") is False

    def test_missing_flag_returns_false(self):
        s = FeatureFlagStore()
        assert evaluate(s, "org-1", "nonexistent") is False

    def test_rollout_allowed_org(self):
        rule = RolloutRule(org_allowlist=frozenset({"org-alpha"}))
        flag = FeatureFlag(key="r1", state=FlagState.ROLLOUT, rollout_rule=rule)
        s = self._store_with(flag)
        assert evaluate(s, "org-alpha", "r1") is True

    def test_rollout_blocked_org(self):
        rule = RolloutRule(org_allowlist=frozenset({"org-alpha"}))
        flag = FeatureFlag(key="r1", state=FlagState.ROLLOUT, rollout_rule=rule)
        s = self._store_with(flag)
        assert evaluate(s, "org-beta", "r1") is False

    def test_rollout_no_rule_returns_false(self):
        # Misconfigured: ROLLOUT state but no rollout_rule
        flag = FeatureFlag(key="r2", state=FlagState.ROLLOUT, rollout_rule=None)
        s = self._store_with(flag)
        assert evaluate(s, "org-1", "r2") is False

    def test_instant_disable_takes_effect_immediately(self):
        """After disable(), evaluate() must return False on the very next call."""
        flag = FeatureFlag(key="snap", state=FlagState.ENABLED)
        s = self._store_with(flag)
        assert evaluate(s, "org-1", "snap") is True
        s.disable("snap")
        assert evaluate(s, "org-1", "snap") is False

    def test_instant_disable_after_rollout(self):
        """Disabling a ROLLOUT flag must block previously-allowed orgs."""
        rule = RolloutRule(org_allowlist=frozenset({"org-vip"}))
        flag = FeatureFlag(key="vip", state=FlagState.ROLLOUT, rollout_rule=rule)
        s = self._store_with(flag)
        assert evaluate(s, "org-vip", "vip") is True
        s.disable("vip")
        assert evaluate(s, "org-vip", "vip") is False

    def test_per_org_rollout_isolation(self):
        """Only allowlisted orgs should receive True; all others False."""
        rule = RolloutRule(org_allowlist=frozenset({"org-1", "org-2"}))
        flag = FeatureFlag(key="selective", state=FlagState.ROLLOUT, rollout_rule=rule)
        s = self._store_with(flag)
        assert evaluate(s, "org-1", "selective") is True
        assert evaluate(s, "org-2", "selective") is True
        assert evaluate(s, "org-3", "selective") is False
        assert evaluate(s, "org-4", "selective") is False
