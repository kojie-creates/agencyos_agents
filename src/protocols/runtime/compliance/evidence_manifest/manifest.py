"""Manifest engine — WQ-UNI-283.

Core types and ManifestEngine that accepts a framework identifier and returns
a structured EvidenceManifest with per-requirement artifact lists.

Each artifact is cited by path + sha256 + timestamp + owner.
Requirements with no artifacts are flagged as MISSING.
Artifacts older than staleness_days are flagged as STALE.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from src.protocols.runtime.compliance.evidence_manifest.frameworks import (
    FRAMEWORK_REGISTRY,
    FrameworkRequirement,
)
from src.protocols.runtime.compliance.evidence_manifest import collector as _collector


@dataclass
class ArtifactRecord:
    """A single evidence artifact cited for a requirement."""

    path: str
    sha256: str
    timestamp: str
    owner: str
    kind: str
    source: str
    stale: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "timestamp": self.timestamp,
            "owner": self.owner,
            "kind": self.kind,
            "source": self.source,
            "stale": self.stale,
        }


@dataclass
class RequirementEvidence:
    """Evidence state for a single framework requirement."""

    req_id: str
    title: str
    status: str  # "satisfied" | "missing" | "stale"
    artifacts: list[ArtifactRecord] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "req_id": self.req_id,
            "title": self.title,
            "status": self.status,
            "artifacts": [a.as_dict() for a in self.artifacts],
        }


@dataclass
class EvidenceManifest:
    """Full evidence manifest for a compliance framework."""

    framework_id: str
    generated_at: str
    requirements: list[RequirementEvidence] = field(default_factory=list)

    @property
    def missing_count(self) -> int:
        return sum(1 for r in self.requirements if r.status == "missing")

    @property
    def stale_count(self) -> int:
        return sum(1 for r in self.requirements if r.status == "stale")

    @property
    def satisfied_count(self) -> int:
        return sum(1 for r in self.requirements if r.status == "satisfied")

    def as_dict(self) -> dict[str, Any]:
        return {
            "framework_id": self.framework_id,
            "generated_at": self.generated_at,
            "summary": {
                "total": len(self.requirements),
                "satisfied": self.satisfied_count,
                "missing": self.missing_count,
                "stale": self.stale_count,
            },
            "requirements": [r.as_dict() for r in self.requirements],
        }

    def to_export_dict(self) -> dict[str, Any]:
        """Simplified dict for audit-ready export.

        Adds auditor-friendly labels and removes internal fields.
        Requirements are collapsed into a compliance statement per artifact kind.
        """
        satisfied_reqs = [
            r for r in self.requirements if r.status == "satisfied"
        ]
        total_reqs = len(self.requirements)
        compliance_pct = round(
            (len(satisfied_reqs) / total_reqs * 100) if total_reqs else 0
        )

        return {
            "framework_id": self.framework_id,
            "generated_at": self.generated_at,
            "compliance_score": f"{compliance_pct}%",
            "compliance_statement": (
                f"{len(satisfied_reqs)} of {total_reqs} requirements satisfied"
                if total_reqs
                else "No requirements defined for framework"
            ),
            "evidence_summary": {
                "total_requirements": total_reqs,
                "satisfied": self.satisfied_count,
                "missing": self.missing_count,
                "stale": self.stale_count,
            },
            "requirements": [r.as_dict() for r in self.requirements],
        }


def _parse_timestamp(ts: str) -> datetime | None:
    """Parse an ISO8601 timestamp string to a timezone-aware datetime."""
    if not ts:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%SZ",
    ):
        try:
            dt = datetime.strptime(ts, fmt)
            if dt.tzinfo is None:  # pragma: no cover — %z handles Z on Py 3.7+
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def _artifact_is_stale(ts: str, staleness_days: int) -> bool:
    """Return True if artifact timestamp is older than staleness_days."""
    dt = _parse_timestamp(ts)
    if dt is None:
        return False
    cutoff = datetime.now(timezone.utc) - timedelta(days=staleness_days)
    return dt < cutoff


class ManifestEngine:
    """Generates EvidenceManifest for a named compliance framework.

    Usage::

        engine = ManifestEngine()
        manifest = engine.generate("SOC2_TSC")
    """

    def __init__(self, artifacts: list[dict[str, Any]] | None = None) -> None:
        """
        Parameters
        ----------
        artifacts:
            Pre-loaded artifact list. If None, collectors are invoked at
            generate() time. Pass an explicit list for testing / isolation.
        """
        self._preloaded: list[dict[str, Any]] | None = artifacts

    def _load_artifacts(self) -> list[dict[str, Any]]:
        if self._preloaded is not None:
            return self._preloaded
        return _collector.collect_all()

    def generate(self, framework_id: str) -> EvidenceManifest:
        """Generate an EvidenceManifest for the named framework.

        Parameters
        ----------
        framework_id:
            One of the keys in FRAMEWORK_REGISTRY, e.g. "SOC2_TSC".

        Raises
        ------
        ValueError
            If framework_id is not registered.
        """
        if framework_id not in FRAMEWORK_REGISTRY:
            raise ValueError(
                f"Unknown framework '{framework_id}'. "
                f"Available: {sorted(FRAMEWORK_REGISTRY)}"
            )

        requirements = FRAMEWORK_REGISTRY[framework_id]
        artifacts = self._load_artifacts()
        generated_at = datetime.now(timezone.utc).isoformat()

        req_evidences: list[RequirementEvidence] = []
        for req in requirements:
            matched = _match_artifacts(req, artifacts)
            if not matched:
                status = "missing"
            else:
                any_stale = any(a.stale for a in matched)
                status = "stale" if any_stale else "satisfied"
            req_evidences.append(
                RequirementEvidence(
                    req_id=req.req_id,
                    title=req.title,
                    status=status,
                    artifacts=matched,
                )
            )

        return EvidenceManifest(
            framework_id=framework_id,
            generated_at=generated_at,
            requirements=req_evidences,
        )

    def supported_frameworks(self) -> list[str]:
        """Return sorted list of supported framework IDs."""
        return sorted(FRAMEWORK_REGISTRY.keys())


def _match_artifacts(
    req: FrameworkRequirement,
    artifacts: list[dict[str, Any]],
) -> list[ArtifactRecord]:
    """Return ArtifactRecord list for artifacts matching the requirement."""
    matched: list[ArtifactRecord] = []
    for a in artifacts:
        kind = a.get("kind", "")
        source = a.get("source", "")
        # Match if kind is in artifact_kinds, or source matches
        if kind in req.artifact_kinds or source in req.artifact_kinds:
            ts = a.get("timestamp", "")
            stale = _artifact_is_stale(ts, req.staleness_days)
            matched.append(
                ArtifactRecord(
                    path=a.get("path", ""),
                    sha256=a.get("sha256", "unavailable"),
                    timestamp=ts,
                    owner=a.get("owner", "unknown"),
                    kind=kind,
                    source=source,
                    stale=stale,
                )
            )
    return matched
