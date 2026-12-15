"""WQ-UNI-3380 tests: GuardrailsKnowledgeAssessment."""
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.governance.guardrails_knowledge import (
    KnowledgeThreshold, KnowledgeThresholdConfig,
    PolicyAcknowledgement, TrainingCompletion, KnowledgeCheckResult,
    GuardrailsKnowledgeRecord, GuardrailsKnowledgeStore,
    compute_knowledge_level, assess_knowledge,
)


class TestKnowledgeThreshold:
    def test_rank_ordering(self):
        assert KnowledgeThreshold.rank("none") == 0
        assert KnowledgeThreshold.rank("awareness") == 1
        assert KnowledgeThreshold.rank("informed") == 2
        assert KnowledgeThreshold.rank("verified") == 3
        assert KnowledgeThreshold.rank("expert") == 4

    def test_values(self):
        vals = KnowledgeThreshold.values()
        assert "none" in vals
        assert "expert" in vals


class TestKnowledgeThresholdConfig:
    def test_default_threshold(self):
        cfg = KnowledgeThresholdConfig("verified", "approver")
        assert cfg.get_effective_threshold("org-1") == "verified"

    def test_org_override(self):
        cfg = KnowledgeThresholdConfig("verified", "approver",
                                       per_org_overrides={"org-1": "expert"})
        assert cfg.get_effective_threshold("org-1") == "expert"
        assert cfg.get_effective_threshold("org-2") == "verified"


class TestComputeKnowledgeLevel:
    def _now_fn(self):
        return datetime(2026, 5, 12, 12, 0, 0, tzinfo=timezone.utc)

    def test_none_when_no_data(self):
        rec = GuardrailsKnowledgeRecord(actor_id="u1", role_class="general_user")
        assert compute_knowledge_level(rec, now_fn=self._now_fn) == "none"

    def test_awareness_with_policy_only(self):
        rec = GuardrailsKnowledgeRecord(actor_id="u1", role_class="general_user")
        rec.policy_acknowledgements.append(
            PolicyAcknowledgement("pol-1", "AI Policy", "2026-01-01T00:00:00Z", "1.0")
        )
        assert compute_knowledge_level(rec, now_fn=self._now_fn) == "awareness"

    def test_informed_with_training_and_policy(self):
        rec = GuardrailsKnowledgeRecord(actor_id="u1", role_class="approver")
        rec.policy_acknowledgements.append(
            PolicyAcknowledgement("pol-1", "AI Policy", "2026-01-01T00:00:00Z", "1.0")
        )
        rec.training_completions.append(
            TrainingCompletion("tr-1", "AI Training", "2026-01-15T00:00:00Z")
        )
        assert compute_knowledge_level(rec, now_fn=self._now_fn) == "informed"

    def test_verified_with_checks(self):
        rec = GuardrailsKnowledgeRecord(actor_id="u1", role_class="approver")
        rec.policy_acknowledgements.append(
            PolicyAcknowledgement("pol-1", "AI Policy", "2026-01-01T00:00:00Z", "1.0")
        )
        rec.training_completions.append(
            TrainingCompletion("tr-1", "AI Training", "2026-01-15T00:00:00Z")
        )
        rec.knowledge_checks.append(
            KnowledgeCheckResult("chk-1", "Governance Check", True,
                                 "2026-02-01T00:00:00Z", 0.85)
        )
        assert compute_knowledge_level(rec, now_fn=self._now_fn) == "verified"

    def test_expert_with_high_score(self):
        rec = GuardrailsKnowledgeRecord(actor_id="u1", role_class="overrider")
        rec.policy_acknowledgements.append(
            PolicyAcknowledgement("pol-1", "AI Policy", "2026-01-01T00:00:00Z", "1.0")
        )
        rec.training_completions.append(
            TrainingCompletion("tr-1", "AI Training", "2026-01-15T00:00:00Z")
        )
        rec.knowledge_checks.append(
            KnowledgeCheckResult("chk-1", "Advanced Check", True,
                                 "2026-02-01T00:00:00Z", 0.95)
        )
        assert compute_knowledge_level(rec, now_fn=self._now_fn) == "expert"

    def test_expired_training_not_counted(self):
        rec = GuardrailsKnowledgeRecord(actor_id="u1", role_class="approver")
        rec.policy_acknowledgements.append(
            PolicyAcknowledgement("pol-1", "AI Policy", "2026-01-01T00:00:00Z", "1.0")
        )
        rec.training_completions.append(
            TrainingCompletion("tr-1", "AI Training", "2025-01-01T00:00:00Z",
                               expires_at="2025-06-01T00:00:00Z")
        )
        # Training expired, so counted as none
        assert compute_knowledge_level(rec, now_fn=self._now_fn) == "awareness"


class TestGuardrailsKnowledgeStore:
    def setup_method(self):
        self.store = GuardrailsKnowledgeStore()

    def _now_fn(self):
        return datetime(2026, 5, 12, 12, 0, 0, tzinfo=timezone.utc)

    def test_create_record(self):
        rec = self.store.create_record("user-1", "approver")
        assert rec.actor_id == "user-1"
        assert rec.role_class == "approver"

    def test_add_policy_ack(self):
        self.store.create_record("user-1", "general_user")
        rec = self.store.add_policy_ack(
            "user-1", "pol-1", "AI Policy", "1.0",
            now_fn=self._now_fn,
        )
        assert rec is not None
        assert len(rec.policy_acknowledgements) == 1

    def test_add_training(self):
        self.store.create_record("user-1", "approver")
        rec = self.store.add_training(
            "user-1", "tr-1", "AI Training", score=0.85,
            now_fn=self._now_fn,
        )
        assert rec is not None
        assert len(rec.training_completions) == 1

    def test_add_knowledge_check(self):
        self.store.create_record("user-1", "approver")
        rec = self.store.add_knowledge_check(
            "user-1", "Governance Check", True, 0.85,
            now_fn=self._now_fn,
        )
        assert rec is not None
        assert len(rec.knowledge_checks) == 1
        assert rec.knowledge_checks[0].passed is True

    def test_guardrails_current_permits_authority_above_threshold(self):
        self.store.create_record("user-1", "approver")
        self.store.add_policy_ack("user-1", "pol-1", "AI Policy", "1.0",
                                  now_fn=self._now_fn)
        self.store.add_training("user-1", "tr-1", "AI Training",
                                now_fn=self._now_fn)
        self.store.add_knowledge_check("user-1", "Gov Check", True, 0.85,
                                       now_fn=self._now_fn)
        result = self.store.check_knowledge("user-1", now_fn=self._now_fn)
        assert result is not None
        assert result.meets_threshold is True
        assert result.current_level == "verified"

    def test_stale_knowledge_blocks_or_creates_finding(self):
        # Create record with old policy ack to set last_review_at far in the past
        old_now = lambda: datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.store.create_record("user-1", "approver")
        self.store.add_policy_ack("user-1", "pol-1", "AI Policy", "1.0",
                                  now_fn=old_now)
        result = self.store.check_knowledge("user-1", now_fn=self._now_fn)
        assert result is not None
        assert result.stale_knowledge is True

    def test_missing_knowledge_blocks(self):
        self.store.create_record("user-2", "overrider")
        check = self.store.check_authority_block("user-2", "overrider",
                                                  now_fn=self._now_fn)
        assert check is not None
        assert check["blocked"] is True
        assert "below required" in check["reason"]

    def test_stronger_threshold_for_approver(self):
        self.store.create_record("user-3", "approver")
        # Only awareness level (policy ack but no training)
        self.store.add_policy_ack("user-3", "pol-1", "AI Policy", "1.0",
                                  now_fn=self._now_fn)
        result = self.store.check_knowledge("user-3", now_fn=self._now_fn)
        assert result is not None
        # Approver requires 'verified' but only has 'awareness'
        assert result.meets_threshold is False

    def test_stronger_threshold_for_overrider(self):
        self.store.create_record("user-4", "overrider")
        self.store.add_policy_ack("user-4", "pol-1", "AI Policy", "1.0",
                                  now_fn=self._now_fn)
        result = self.store.check_knowledge("user-4", now_fn=self._now_fn)
        assert result is not None
        # Overrider requires 'expert' but only has 'awareness'
        assert result.meets_threshold is False
        assert result.required_threshold == "expert"

    def test_per_org_threshold_override(self):
        self.store.create_record("user-5", "approver", org_id="org-1")
        # Override org-1 approver threshold to INFORMED (easier)
        self.store.set_org_override("approver", "org-1", "informed")
        self.store.add_policy_ack("user-5", "pol-1", "AI Policy", "1.0",
                                  now_fn=self._now_fn)
        self.store.add_training("user-5", "tr-1", "AI Training",
                                now_fn=self._now_fn)
        # informed level meets informed threshold
        result = self.store.check_knowledge("user-5", now_fn=self._now_fn)
        assert result is not None
        assert result.meets_threshold is True
        assert result.required_threshold == "informed"

    def test_general_user_lower_threshold(self):
        self.store.create_record("user-6", "general_user")
        self.store.add_policy_ack("user-6", "pol-1", "AI Policy", "1.0",
                                  now_fn=self._now_fn)
        result = self.store.check_knowledge("user-6", now_fn=self._now_fn)
        assert result is not None
        # General user requires 'awareness' — policy ack gives that
        assert result.meets_threshold is True
        assert result.required_threshold == "awareness"

    def test_get_stale_records(self):
        rec = self.store.create_record("user-1", "approver")
        rec.last_review_at = "2024-01-01T00:00:00Z"
        stale = self.store.get_stale_records()
        assert len(stale) >= 1

    def test_record_not_found_returns_none(self):
        result = self.store.check_knowledge("nonexistent")
        assert result is None

    def test_check_authority_block_returns_none_for_missing(self):
        result = self.store.check_authority_block("nonexistent", "approver")
        assert result is None
