"""
WQ-UNI-3380 — HUMAN GUARDRAILS KNOWLEDGE ASSESSMENT.

Binds guardrails knowledge to AI User and Authority Holder records.
Tracks policy acknowledgement, training completion, role-specific knowledge
checks, last review date, recalibration triggers.

Stronger thresholds for approve/override authority holders.
Stale or missing knowledge blocks authority above declared threshold
or surfaces runtime finding.
Thresholds are role-class configurable with per-organization override.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# Threshold levels
# ---------------------------------------------------------------------------

class KnowledgeThreshold(str):
    """Threshold level for guardrails knowledge."""
    NONE = "none"               # No knowledge check required
    AWARENESS = "awareness"     # General awareness sufficient
    INFORMED = "informed"       # Must have completed training
    VERIFIED = "verified"       # Must have passed knowledge check
    EXPERT = "expert"           # Must have passed advanced knowledge check

    def __new__(cls, value: str) -> "KnowledgeThreshold":
        obj = str.__new__(cls, value)
        obj._value_ = value
        return obj

    @classmethod
    def values(cls) -> list[str]:
        return ["none", "awareness", "informed", "verified", "expert"]

    @classmethod
    def rank(cls, level: str) -> int:
        mapping = {"none": 0, "awareness": 1, "informed": 2, "verified": 3, "expert": 4}
        return mapping.get(level, 0)


# ---------------------------------------------------------------------------
# Knowledge record types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PolicyAcknowledgement:
    """Record of a policy being acknowledged by a person."""
    policy_id: str
    policy_name: str
    acknowledged_at: str        # ISO8601 UTC
    version: str                # Policy version acknowledged

    def to_dict(self) -> dict:
        return {
            "policy_id": self.policy_id,
            "policy_name": self.policy_name,
            "acknowledged_at": self.acknowledged_at,
            "version": self.version,
        }


@dataclass(frozen=True)
class TrainingCompletion:
    """Record of training completion."""
    training_id: str
    training_name: str
    completed_at: str            # ISO8601 UTC
    score: Optional[float] = None
    expires_at: Optional[str] = None  # ISO8601 UTC

    def to_dict(self) -> dict:
        return {
            "training_id": self.training_id,
            "training_name": self.training_name,
            "completed_at": self.completed_at,
            "score": self.score,
            "expires_at": self.expires_at,
        }


@dataclass(frozen=True)
class KnowledgeCheckResult:
    """Result of a role-specific knowledge check."""
    check_id: str
    check_name: str
    passed: bool
    completed_at: str
    score: float                 # 0.0 - 1.0
    expires_at: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "check_id": self.check_id,
            "check_name": self.check_name,
            "passed": self.passed,
            "completed_at": self.completed_at,
            "score": self.score,
            "expires_at": self.expires_at,
        }


# ---------------------------------------------------------------------------
# Knowledge threshold configuration
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class KnowledgeThresholdConfig:
    """Threshold configuration for a role class.

    per_org_overrides maps org_id -> KnowledgeThreshold level.
    """
    default_threshold: str                      # "none" | "awareness" | "informed" | "verified" | "expert"
    role_class: str                             # "general_user" | "approver" | "overrider" | "admin"
    per_org_overrides: dict[str, str] = field(default_factory=dict)

    def get_effective_threshold(self, org_id: str) -> str:
        return self.per_org_overrides.get(org_id, self.default_threshold)


# ---------------------------------------------------------------------------
# Knowledge threshold presets
# ---------------------------------------------------------------------------

_DEFAULT_THRESHOLDS: dict[str, KnowledgeThresholdConfig] = {
    "general_user": KnowledgeThresholdConfig(
        default_threshold=KnowledgeThreshold.AWARENESS,
        role_class="general_user",
    ),
    "approver": KnowledgeThresholdConfig(
        default_threshold=KnowledgeThreshold.VERIFIED,
        role_class="approver",
    ),
    "overrider": KnowledgeThresholdConfig(
        default_threshold=KnowledgeThreshold.EXPERT,
        role_class="overrider",
    ),
    "admin": KnowledgeThresholdConfig(
        default_threshold=KnowledgeThreshold.VERIFIED,
        role_class="admin",
    ),
}


# ---------------------------------------------------------------------------
# Knowledge assessment result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class KnowledgeAssessmentResult:
    """Result of a knowledge assessment for a person."""
    actor_id: str
    binding_type: str                           # "ai_user" | "authority_holder"
    meets_threshold: bool
    current_level: str
    required_threshold: str
    role_class: str
    stale_knowledge: bool
    missing_training: list[str]
    missing_policy_acks: list[str]
    failed_checks: list[str]

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "binding_type": self.binding_type,
            "meets_threshold": self.meets_threshold,
            "current_level": self.current_level,
            "required_threshold": self.required_threshold,
            "role_class": self.role_class,
            "stale_knowledge": self.stale_knowledge,
            "missing_training": list(self.missing_training),
            "missing_policy_acks": list(self.missing_policy_acks),
            "failed_checks": list(self.failed_checks),
        }


# ---------------------------------------------------------------------------
# GuardrailsKnowledgeRecord
# ---------------------------------------------------------------------------

@dataclass
class GuardrailsKnowledgeRecord:
    """Knowledge record for one person.

    Links to AI User inventory (WQ-UNI-3378) and Authority Holder
    registry (WQ-UNI-3379) via actor_id.
    """
    actor_id: str
    role_class: str                             # "general_user" | "approver" | "overrider" | "admin"
    org_id: str = "default"

    # Knowledge data
    policy_acknowledgements: list[PolicyAcknowledgement] = field(default_factory=list)
    training_completions: list[TrainingCompletion] = field(default_factory=list)
    knowledge_checks: list[KnowledgeCheckResult] = field(default_factory=list)

    # Metadata
    last_review_at: Optional[str] = None
    recalibration_trigger: Optional[str] = None  # "policy_change" | "role_change" | "expiry" | "failed_check" | "calendar"
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "role_class": self.role_class,
            "org_id": self.org_id,
            "policy_acknowledgements": [p.to_dict() for p in self.policy_acknowledgements],
            "training_completions": [t.to_dict() for t in self.training_completions],
            "knowledge_checks": [c.to_dict() for c in self.knowledge_checks],
            "last_review_at": self.last_review_at,
            "recalibration_trigger": self.recalibration_trigger,
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Knowledge level computation
# ---------------------------------------------------------------------------

def compute_knowledge_level(
    record: GuardrailsKnowledgeRecord,
    *,
    now_fn=None,
) -> str:
    """Compute the knowledge level for a record.

    Returns one of: "none", "awareness", "informed", "verified", "expert".

    Rules:
      - expert: all advanced checks passed, training current, policies acked
      - verified: all knowledge checks passed, training current
      - informed: training completed, policies acked
      - awareness: at least one policy acked
      - none: nothing
    """
    _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))

    has_policy = len(record.policy_acknowledgements) > 0
    has_training = len(record.training_completions) > 0

    # Check training expiry
    current_training = 0
    for t in record.training_completions:
        if t.expires_at:
            try:
                exp = datetime.fromisoformat(t.expires_at.replace("Z", "+00:00"))
                if _now() > exp:
                    continue
            except (ValueError, AttributeError):
                pass
        current_training += 1

    # Check passed knowledge checks
    passed_checks = [c for c in record.knowledge_checks if c.passed]
    expert_passed = any(
        c.score >= 0.9 for c in passed_checks
    )
    verified_passed = any(
        c.score >= 0.7 for c in passed_checks
    )

    if expert_passed and current_training > 0 and has_policy:
        return "expert"
    if verified_passed and current_training > 0:
        return "verified"
    if current_training > 0 and has_policy:
        return "informed"
    if has_policy:
        return "awareness"
    if has_training:
        return "awareness"
    return "none"


def assess_knowledge(
    record: GuardrailsKnowledgeRecord,
    threshold_config: KnowledgeThresholdConfig,
    *,
    now_fn=None,
) -> KnowledgeAssessmentResult:
    """Assess whether a person's knowledge meets the required threshold.

    Returns KnowledgeAssessmentResult with meets_threshold and details.
    """
    level = compute_knowledge_level(record, now_fn=now_fn)
    effective_threshold = threshold_config.get_effective_threshold(record.org_id)
    meets = KnowledgeThreshold.rank(level) >= KnowledgeThreshold.rank(effective_threshold)

    stale = False
    if record.last_review_at:
        try:
            review = datetime.fromisoformat(record.last_review_at.replace("Z", "+00:00"))
            _now = now_fn() if now_fn else datetime.now(timezone.utc)
            delta = (_now - review).days if hasattr(_now - review, "days") else 0
            if not hasattr(_now - review, "days"):
                delta = 365  # conservative default
            if delta > 365:
                stale = True
        except (ValueError, AttributeError):
            pass

    missing_training = []
    missing_acks = []
    failed_checks = []
    for c in record.knowledge_checks:
        if not c.passed:
            failed_checks.append(c.check_name)

    if threshold_config.role_class == "approver" and level in ("none", "awareness"):
        missing_training = ["approver_training"]

    return KnowledgeAssessmentResult(
        actor_id=record.actor_id,
        binding_type="authority_holder",
        meets_threshold=meets,
        current_level=level,
        required_threshold=effective_threshold,
        role_class=record.role_class,
        stale_knowledge=stale,
        missing_training=missing_training,
        missing_policy_acks=missing_acks,
        failed_checks=failed_checks,
    )


# ---------------------------------------------------------------------------
# GuardrailsKnowledgeStore
# ---------------------------------------------------------------------------

class GuardrailsKnowledgeStore:
    """Thread-safe store for guardrails knowledge records.

    Usage::

        store = GuardrailsKnowledgeStore(default_thresholds=_DEFAULT_THRESHOLDS)
        rec = store.create_record("user-1", role_class="approver")
        store.add_policy_ack("user-1", "pol-1", "AI Policy", "1.0")
        result = store.check_knowledge("user-1")
    """

    def __init__(
        self,
        default_thresholds: Optional[dict[str, KnowledgeThresholdConfig]] = None,
    ) -> None:
        self._records: dict[str, GuardrailsKnowledgeRecord] = {}
        self._thresholds: dict[str, KnowledgeThresholdConfig] = (
            default_thresholds or dict(_DEFAULT_THRESHOLDS)
        )
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Record management
    # ------------------------------------------------------------------ #

    def create_record(
        self,
        actor_id: str,
        role_class: str,
        org_id: str = "default",
    ) -> GuardrailsKnowledgeRecord:
        rec = GuardrailsKnowledgeRecord(
            actor_id=actor_id,
            role_class=role_class,
            org_id=org_id,
        )
        with self._lock:
            self._records[actor_id] = rec
        return rec

    def get_record(self, actor_id: str) -> Optional[GuardrailsKnowledgeRecord]:
        with self._lock:
            rec = self._records.get(actor_id)
            if rec is None:
                return None
            return GuardrailsKnowledgeRecord(
                actor_id=rec.actor_id, role_class=rec.role_class, org_id=rec.org_id,
                policy_acknowledgements=list(rec.policy_acknowledgements),
                training_completions=list(rec.training_completions),
                knowledge_checks=list(rec.knowledge_checks),
                last_review_at=rec.last_review_at,
                recalibration_trigger=rec.recalibration_trigger,
                notes=rec.notes,
            )

    # ------------------------------------------------------------------ #
    # Knowledge data ingestion
    # ------------------------------------------------------------------ #

    def add_policy_ack(
        self,
        actor_id: str,
        policy_id: str,
        policy_name: str,
        version: str,
        *,
        now_fn=None,
    ) -> Optional[GuardrailsKnowledgeRecord]:
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        ack = PolicyAcknowledgement(
            policy_id=policy_id,
            policy_name=policy_name,
            acknowledged_at=_now().isoformat(),
            version=version,
        )
        with self._lock:
            rec = self._records.get(actor_id)
            if rec is None:
                return None
            rec.policy_acknowledgements.append(ack)
            rec.last_review_at = _now().isoformat()
            return rec

    def add_training(
        self,
        actor_id: str,
        training_id: str,
        training_name: str,
        score: Optional[float] = None,
        expiry_days: Optional[int] = None,
        *,
        now_fn=None,
    ) -> Optional[GuardrailsKnowledgeRecord]:
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        expires = None
        if expiry_days:
            from datetime import timedelta
            expires = (_now() + timedelta(days=expiry_days)).isoformat()
        training = TrainingCompletion(
            training_id=training_id,
            training_name=training_name,
            completed_at=_now().isoformat(),
            score=score,
            expires_at=expires,
        )
        with self._lock:
            rec = self._records.get(actor_id)
            if rec is None:
                return None
            rec.training_completions.append(training)
            rec.last_review_at = _now().isoformat()
            return rec

    def add_knowledge_check(
        self,
        actor_id: str,
        check_name: str,
        passed: bool,
        score: float,
        *,
        now_fn=None,
    ) -> Optional[GuardrailsKnowledgeRecord]:
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        check = KnowledgeCheckResult(
            check_id=f"chk_{_now().strftime('%Y%m%d%H%M%S')}_{actor_id[:8]}",
            check_name=check_name,
            passed=passed,
            completed_at=_now().isoformat(),
            score=score,
        )
        with self._lock:
            rec = self._records.get(actor_id)
            if rec is None:
                return None
            rec.knowledge_checks.append(check)
            rec.last_review_at = _now().isoformat()
            return rec

    # ------------------------------------------------------------------ #
    # Threshold management
    # ------------------------------------------------------------------ #

    def set_org_override(self, role_class: str, org_id: str, threshold: str) -> None:
        with self._lock:
            config = self._thresholds.get(role_class)
            if config is None:
                config = KnowledgeThresholdConfig(
                    default_threshold=KnowledgeThreshold.NONE,
                    role_class=role_class,
                )
                self._thresholds[role_class] = config
            # Rebuild config with override
            overrides = dict(config.per_org_overrides)
            overrides[org_id] = threshold
            self._thresholds[role_class] = KnowledgeThresholdConfig(
                default_threshold=config.default_threshold,
                role_class=config.role_class,
                per_org_overrides=overrides,
            )

    def get_threshold_config(self, role_class: str) -> Optional[KnowledgeThresholdConfig]:
        return self._thresholds.get(role_class)

    # ------------------------------------------------------------------ #
    # Knowledge checks
    # ------------------------------------------------------------------ #

    def check_knowledge(
        self,
        actor_id: str,
        *,
        now_fn=None,
    ) -> Optional[KnowledgeAssessmentResult]:
        """Check whether an actor meets their role's knowledge threshold.

        Returns KnowledgeAssessmentResult or None if actor not found.
        """
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        with self._lock:
            rec = self._records.get(actor_id)
            if rec is None:
                return None

            # Copy record under lock
            rec_copy = GuardrailsKnowledgeRecord(
                actor_id=rec.actor_id, role_class=rec.role_class, org_id=rec.org_id,
                policy_acknowledgements=list(rec.policy_acknowledgements),
                training_completions=list(rec.training_completions),
                knowledge_checks=list(rec.knowledge_checks),
                last_review_at=rec.last_review_at,
                recalibration_trigger=rec.recalibration_trigger,
                notes=rec.notes,
            )

            config = self._thresholds.get(rec.role_class)

        if config is None:
            return KnowledgeAssessmentResult(
                actor_id=actor_id,
                binding_type="authority_holder",
                meets_threshold=False,
                current_level=compute_knowledge_level(rec_copy, now_fn=now_fn),
                required_threshold=KnowledgeThreshold.NONE,
                role_class=rec.role_class,
                stale_knowledge=False,
                missing_training=[],
                missing_policy_acks=[],
                failed_checks=[],
            )

        return assess_knowledge(rec_copy, config, now_fn=now_fn)

    def check_authority_block(
        self,
        actor_id: str,
        role_class: str,
        *,
        now_fn=None,
    ) -> Optional[dict]:
        """Check whether knowledge gaps should block authority.

        Returns dict with:
          blocked: bool
          reason: str
          result: dict | None
        """
        result = self.check_knowledge(actor_id, now_fn=now_fn)
        if result is None:
            return None

        blocked = not result.meets_threshold

        if role_class in ("approver", "overrider") and result.current_level in ("none",):
            blocked = True

        reasons = []
        if result.stale_knowledge:
            reasons.append("Knowledge review is stale (>365 days).")
        if result.failed_checks:
            reasons.append(f"Failed knowledge checks: {', '.join(result.failed_checks)}.")
        if result.missing_training:
            reasons.append(f"Missing required training: {', '.join(result.missing_training)}.")
        if not result.meets_threshold:
            reasons.append(
                f"Knowledge level '{result.current_level}' below "
                f"required '{result.required_threshold}'."
            )

        return {
            "blocked": blocked,
            "reason": " ".join(reasons) if reasons else "Knowledge meets threshold.",
            "result": result.to_dict(),
        }

    def list_all_records(self) -> list[GuardrailsKnowledgeRecord]:
        with self._lock:
            return [
                GuardrailsKnowledgeRecord(
                    actor_id=r.actor_id, role_class=r.role_class, org_id=r.org_id,
                    policy_acknowledgements=list(r.policy_acknowledgements),
                    training_completions=list(r.training_completions),
                    knowledge_checks=list(r.knowledge_checks),
                    last_review_at=r.last_review_at,
                    recalibration_trigger=r.recalibration_trigger,
                    notes=r.notes,
                )
                for r in self._records.values()
            ]

    def get_stale_records(self) -> list[GuardrailsKnowledgeRecord]:
        return [
            r for r in self.list_all_records()
            if r.last_review_at and _is_older_than(r.last_review_at, 365)
        ]


def _is_older_than(iso_str: str, days: int) -> bool:
    """Check if an ISO8601 timestamp is older than N days."""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        delta = datetime.now(timezone.utc) - dt
        return hasattr(delta, "days") and delta.days > days
    except (ValueError, AttributeError):
        return False
