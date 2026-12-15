# WQ-UNI-3545
"""
IngestionEngine — register frameworks and ingest versioned controls.

Manages an in-memory registry of frameworks, versions, and controls.
All state lives in plain dicts.  No persistence, no threading.

Usage::

    engine = IngestionEngine()
    engine.register_framework(framework)
    report = engine.ingest_version(version)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.regulatory_framework.schema import (
    Control,
    ControlCategory,
    FrameworkDefinition,
    FrameworkVersion,
    IngestionReport,
    VersionDiff,
)


def _dict_controls(ctrls: tuple[Control, ...], key: str = "control_id") -> dict[str, Control]:
    """Index controls by the given field."""
    return {getattr(c, key): c for c in ctrls}


def _mk_ts() -> str:
    return datetime.now(timezone.utc).isoformat()


class IngestionEngine:
    """
    Manages framework definitions and version ingestion.

    In-memory storage.  Single-threaded design — compliance modules are
    invoked serially via the orchestrator.
    """

    def __init__(self) -> None:
        self._frameworks: dict[str, FrameworkDefinition] = {}
        self._versions: dict[str, FrameworkVersion] = {}
        # framework_id → list[version_id]  (ingestion order, oldest first)
        self._version_chain: dict[str, list[str]] = {}
        self._controls: dict[str, Control] = {}

    # -- Framework lifecycle ------------------------------------------------

    def register_framework(
        self, framework: FrameworkDefinition
    ) -> FrameworkDefinition:
        """Register a new regulatory framework.

        Raises ValueError if framework_id already exists.
        """
        if framework.framework_id in self._frameworks:
            raise ValueError(
                f"Framework '{framework.framework_id}' is already registered."
            )
        self._frameworks[framework.framework_id] = framework
        self._version_chain[framework.framework_id] = []
        return framework

    def get_framework(self, framework_id: str) -> FrameworkDefinition:
        """Retrieve a registered framework. Raises KeyError if not found."""
        if framework_id not in self._frameworks:
            raise KeyError(f"Framework '{framework_id}' not found.")
        return self._frameworks[framework_id]

    def list_frameworks(
        self, jurisdiction: str | None = None
    ) -> tuple[FrameworkDefinition, ...]:
        """List all frameworks, optionally filtered by jurisdiction."""
        if jurisdiction is None:
            return tuple(self._frameworks.values())
        return tuple(
            fw
            for fw in self._frameworks.values()
            if fw.jurisdiction == jurisdiction
        )

    # -- Version lifecycle --------------------------------------------------

    def ingest_version(
        self, version: FrameworkVersion
    ) -> IngestionReport:
        """Ingest a framework version with its controls.

        - Sets is_latest=True, demotes prior latest to is_latest=False.
        - Computes diff from the prior latest version if one exists.
        - Returns an IngestionReport.

        Raises ValueError if framework_id is not registered.
        Raises ValueError if version_id already exists.
        """
        if version.framework_id not in self._frameworks:
            raise ValueError(
                f"Framework '{version.framework_id}' is not registered. "
                f"Call register_framework() first."
            )
        if version.version_id in self._versions:
            raise ValueError(
                f"Version '{version.version_id}' already exists."
            )

        chain = self._version_chain[version.framework_id]
        is_new_framework = len(chain) == 0
        prior_version_id: str | None = None
        diff_from_prior: VersionDiff | None = None

        if not is_new_framework:
            # Demote the current latest
            prior_latest_id = chain[-1]
            prior_latest = self._versions[prior_latest_id]
            prior_version_id = prior_latest.version_id
            # Demote: create a new FrameworkVersion with is_latest=False
            self._versions[prior_latest_id] = FrameworkVersion(
                version_id=prior_latest.version_id,
                framework_id=prior_latest.framework_id,
                version_label=prior_latest.version_label,
                published_date=prior_latest.published_date,
                effective_date=prior_latest.effective_date,
                controls=prior_latest.controls,
                change_summary=prior_latest.change_summary,
                source_ref=prior_latest.source_ref,
                is_latest=False,
                ingested_at=prior_latest.ingested_at,
            )

            # Compute diff
            diff_from_prior = self._compute_diff(
                prior_latest, version
            )

        # Store the new version (must be is_latest=True)
        if not version.is_latest:
            # Force is_latest=True on newly ingested version
            stored = FrameworkVersion(
                version_id=version.version_id,
                framework_id=version.framework_id,
                version_label=version.version_label,
                published_date=version.published_date,
                effective_date=version.effective_date,
                controls=version.controls,
                change_summary=version.change_summary,
                source_ref=version.source_ref,
                is_latest=True,
                ingested_at=version.ingested_at,
            )
        else:
            stored = version

        self._versions[stored.version_id] = stored
        chain.append(stored.version_id)

        # Index controls
        for ctrl in stored.controls:
            self._controls[ctrl.control_id] = ctrl

        return IngestionReport(
            report_id=_mk_report_id("INGEST"),
            generated_at=_mk_ts(),
            framework_id=stored.framework_id,
            version_id=stored.version_id,
            controls_ingested=len(stored.controls),
            is_new_framework=is_new_framework,
            is_new_version=not is_new_framework,
            prior_version_id=prior_version_id,
            diff_from_prior=diff_from_prior,
        )

    def get_version(self, version_id: str) -> FrameworkVersion:
        """Retrieve a specific version. Raises KeyError if not found."""
        if version_id not in self._versions:
            raise KeyError(f"Version '{version_id}' not found.")
        return self._versions[version_id]

    def get_latest_version(self, framework_id: str) -> FrameworkVersion:
        """Retrieve the latest version for a framework.

        Raises KeyError if no version ingested.
        """
        chain = self._version_chain.get(framework_id)
        if not chain:
            raise KeyError(
                f"No versions ingested for framework '{framework_id}'."
            )
        return self._versions[chain[-1]]

    def list_versions(
        self, framework_id: str
    ) -> tuple[FrameworkVersion, ...]:
        """List all ingested versions for a framework, oldest first."""
        chain = self._version_chain.get(framework_id, [])
        return tuple(self._versions[vid] for vid in chain)

    def get_diff(
        self, version_id_a: str, version_id_b: str
    ) -> VersionDiff:
        """Compute structural diff between two versions of the same framework.

        Raises ValueError if versions belong to different frameworks.
        """
        va = self._versions[version_id_a]
        vb = self._versions[version_id_b]
        if va.framework_id != vb.framework_id:
            raise ValueError(
                f"Versions belong to different frameworks: "
                f"'{va.framework_id}' vs '{vb.framework_id}'."
            )
        return self._compute_diff(va, vb)

    # -- Control access -----------------------------------------------------

    def get_controls(
        self,
        version_id: str,
        category: ControlCategory | None = None,
    ) -> tuple[Control, ...]:
        """List controls for a version, optionally filtered by category."""
        version = self._versions[version_id]
        if category is None:
            return version.controls
        return tuple(c for c in version.controls if c.category == category)

    def get_control(self, control_id: str) -> Control:
        """Retrieve a single control. Raises KeyError if not found."""
        if control_id not in self._controls:
            raise KeyError(f"Control '{control_id}' not found.")
        return self._controls[control_id]

    # -- Internal helpers ---------------------------------------------------

    def _compute_diff(
        self,
        older: FrameworkVersion,
        newer: FrameworkVersion,
    ) -> VersionDiff:
        """Compute which controls were added, removed, or modified."""
        old_index = _dict_controls(older.controls)
        new_index = _dict_controls(newer.controls)

        old_ids = set(old_index)
        new_ids = set(new_index)

        added = tuple(
            new_index[cid]
            for cid in sorted(new_ids - old_ids)
        )
        removed = tuple(
            old_index[cid]
            for cid in sorted(old_ids - new_ids)
        )

        # Modified = same control_id but different description or category
        modified: list[Control] = []
        for cid in sorted(old_ids & new_ids):
            oc = old_index[cid]
            nc = new_index[cid]
            if (
                oc.description != nc.description
                or oc.category != nc.category
                or oc.title != nc.title
            ):
                modified.append(nc)
        modified_t = tuple(modified)

        parts: list[str] = []
        if added:
            parts.append(f"{len(added)} control(s) added")
        if removed:
            parts.append(f"{len(removed)} control(s) removed")
        if modified_t:
            parts.append(f"{len(modified_t)} control(s) modified")
        summary = "; ".join(parts) if parts else "No changes detected"

        return VersionDiff(
            framework_id=older.framework_id,
            version_id_a=older.version_id,
            version_id_b=newer.version_id,
            controls_added=added,
            controls_removed=removed,
            controls_modified=modified_t,
            summary=summary,
        )


_counter: dict[str, int] = {}


def _mk_report_id(prefix: str) -> str:
    c = _counter.get(prefix, 0) + 1
    _counter[prefix] = c
    return f"{prefix}-{c:04d}"
