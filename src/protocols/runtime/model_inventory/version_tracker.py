"""
Model Version Tracker — WQ-UNI-004.

Records version history for registered models and provides currency
checks without coupling to the inventory store.
"""
# WQ-UNI-004
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class _VersionEntry:
    """Internal record of a single version event."""

    model_id: str
    version: str
    timestamp: str          # ISO8601 datetime string
    hash: Optional[str] = None  # WQ-UNI-3151 — content digest of this version


class ModelVersionTracker:
    """
    Tracks version history for AI models.

    Each call to :meth:`record_version` appends a new entry.  The
    *current* version for a model is defined as the most-recently
    recorded version.

    Thread-safety: not guaranteed — single-process use only.

    Methods
    -------
    record_version(model_id, version, timestamp)
        Append a version event for *model_id*.
    get_history(model_id) → list[str]
        Return all recorded version strings for *model_id*, oldest first.
    is_current(model_id, version) → bool
        Return ``True`` if *version* matches the most-recently recorded
        version for *model_id*.
    """

    def __init__(self) -> None:
        self._history: dict[str, list[_VersionEntry]] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def record_version(
        self,
        model_id: str,
        version: str,
        timestamp: str,
        *,
        hash: Optional[str] = None,
    ) -> None:
        """
        Append a version event.

        Parameters
        ----------
        model_id : str
            Identifier of the model being versioned.
        version : str
            Version string to record.
        timestamp : str
            ISO 8601 datetime string for when this version was recorded.
        hash : Optional[str]
            Content digest identifying this version. WQ-UNI-3151. Optional
            for backward compatibility.
        """
        entry = _VersionEntry(
            model_id=model_id, version=version, timestamp=timestamp, hash=hash,
        )
        if model_id not in self._history:
            self._history[model_id] = []
        self._history[model_id].append(entry)

    def get_history(self, model_id: str) -> list[str]:
        """
        Return all recorded version strings for *model_id*, oldest first.

        Returns an empty list if no versions have been recorded.
        """
        return [e.version for e in self._history.get(model_id, [])]

    def is_current(self, model_id: str, version: str) -> bool:
        """
        Return ``True`` if *version* is the most-recently recorded version.

        Returns ``False`` if no history exists for *model_id*.
        """
        entries = self._history.get(model_id)
        if not entries:
            return False
        return entries[-1].version == version

    def is_current_hash(self, model_id: str, hash: str) -> bool:
        """Return ``True`` if *hash* matches the most-recent entry.

        WQ-UNI-3151. Returns ``False`` if no history exists, the latest
        entry has no hash, or the hash differs.
        """
        entries = self._history.get(model_id)
        if not entries:
            return False
        latest_hash = entries[-1].hash
        if latest_hash is None:
            return False
        return latest_hash == hash
