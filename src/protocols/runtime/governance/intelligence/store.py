"""Cluster 5a JSONL append-only assessment store.

See team/handoffs/cluster_5a_governance_intelligence_unified_architect_design.md section 2.2.

Mirrors the policy_version_store + failure_log_store pattern: one record per line,
UTC-ordered by assessed_at, no in-place mutation.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Iterable, Iterator

from .envelope import GovernedActionAssessment


_DEFAULT_PATH = Path("runtime_state/governance_intelligence/assessments.jsonl")
_LOCK = threading.Lock()


class AssessmentStore:
    """Append-only JSONL writer / reader for GovernedActionAssessment."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else _DEFAULT_PATH

    def _ensure_parent(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, assessment: GovernedActionAssessment) -> None:
        self._ensure_parent()
        line = json.dumps(assessment.to_dict(), sort_keys=True, separators=(",", ":"))
        with _LOCK:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    def _iter_all(self) -> Iterator[GovernedActionAssessment]:
        if not self.path.exists():
            return
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                yield GovernedActionAssessment.from_dict(json.loads(line))

    def get_latest(self, action_id: str) -> GovernedActionAssessment | None:
        latest: GovernedActionAssessment | None = None
        for rec in self._iter_all():
            if rec.action_id == action_id:
                if latest is None or rec.assessed_at >= latest.assessed_at:
                    latest = rec
        return latest

    def iter_since(self, timestamp: str) -> Iterable[GovernedActionAssessment]:
        for rec in self._iter_all():
            if rec.assessed_at >= timestamp:
                yield rec

    def iter_by_org(self, org_id: str | None) -> Iterable[GovernedActionAssessment]:
        """WQ-INTEL-B3: yield assessments for a tenant. org_id=None selects the
        un-tenanted bucket (records written before producers thread TenantContext)."""
        for rec in self._iter_all():
            if rec.org_id == org_id:
                yield rec


def get_default_store() -> AssessmentStore:
    return AssessmentStore()
