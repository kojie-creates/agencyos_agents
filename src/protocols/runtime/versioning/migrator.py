"""
Artifact migration engine — WQ-323.

Holds a graph of migration edges per artifact family.  Plans a shortest
path from a source version to a target version via breadth-first search
and applies each registered step in order.
"""

from __future__ import annotations

from collections import deque
from typing import Callable

from src.protocols.runtime.versioning.registry import version_field


MigrationFn = Callable[[dict], dict]


class UnmigratableArtifactError(Exception):
    """Raised when no migration path exists from source to target version."""


class Migrator:
    """In-memory registry of migration edges keyed by (family, from, to)."""

    def __init__(self) -> None:
        self._edges: dict[str, dict[tuple[str, str], MigrationFn]] = {}

    def register(self, family: str, from_v: str, to_v: str, fn: MigrationFn) -> None:
        """Register a migration function for ``family`` from ``from_v`` to ``to_v``."""
        self._edges.setdefault(family, {})[(from_v, to_v)] = fn

    def plan(self, family: str, from_v: str, to_v: str) -> list[tuple[str, str]]:
        """Return the ordered list of edges from ``from_v`` to ``to_v``.

        Raises:
            UnmigratableArtifactError: if no path exists.
        """
        if from_v == to_v:
            return []

        edges = self._edges.get(family, {})
        # Adjacency map: version -> list of next versions
        adjacency: dict[str, list[str]] = {}
        for (src, dst) in edges.keys():
            adjacency.setdefault(src, []).append(dst)

        # BFS
        queue: deque[tuple[str, list[tuple[str, str]]]] = deque()
        queue.append((from_v, []))
        visited: set[str] = {from_v}
        while queue:
            current, path = queue.popleft()
            for nxt in adjacency.get(current, []):
                if nxt in visited:
                    continue
                new_path = path + [(current, nxt)]
                if nxt == to_v:
                    return new_path
                visited.add(nxt)
                queue.append((nxt, new_path))

        raise UnmigratableArtifactError(
            f"No migration path for family '{family}' from '{from_v}' to '{to_v}'"
        )

    def migrate(self, artifact: dict, family: str, target_version: str) -> dict:
        """Apply the planned migration edges and return the migrated dict.

        The version field on the returned dict is updated to ``target_version``.
        """
        field = version_field(family)
        source = artifact.get(field, "1.0")
        steps = self.plan(family, source, target_version)
        edges = self._edges.get(family, {})

        current = dict(artifact)
        for edge in steps:
            fn = edges[edge]
            current = fn(current)
        current[field] = target_version
        return current


MIGRATOR = Migrator()


def register_migration(
    family: str, from_v: str, to_v: str, fn: MigrationFn
) -> None:
    """Register a migration edge on the module-level singleton."""
    MIGRATOR.register(family, from_v, to_v, fn)
