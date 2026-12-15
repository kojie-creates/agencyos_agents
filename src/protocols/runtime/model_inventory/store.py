"""
Model Inventory Store — WQ-UNI-004.

Provides an in-process, dict-backed store for ModelRecord objects.
Supports registration, retrieval, active-model listing, and lifecycle
transitions (active → deprecated → retired).
"""
# WQ-UNI-004
from __future__ import annotations

from .schema import ModelRecord, ModelStatus


class ModelInventoryStore:
    """
    In-process store for registered AI models.

    Thread-safety: not guaranteed — single-process use only.

    Methods
    -------
    register(record)
        Add a new ModelRecord.  Raises ValueError if the model_id is
        already registered.
    get(model_id) → ModelRecord | None
        Return the record for *model_id*, or ``None`` if absent.
    list_active() → list[ModelRecord]
        Return all records whose status is ACTIVE.
    deprecate(model_id)
        Transition an ACTIVE model to DEPRECATED.
    retire(model_id)
        Transition an ACTIVE or DEPRECATED model to RETIRED.
    """

    def __init__(self) -> None:
        self._records: dict[str, ModelRecord] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def register(self, record: ModelRecord) -> None:
        """
        Register a new model.

        Raises
        ------
        ValueError
            If a record with the same *model_id* already exists.
        """
        if record.model_id in self._records:
            raise ValueError(
                f"Model '{record.model_id}' is already registered. "
                "Use deprecate() or retire() to change its status."
            )
        self._records[record.model_id] = record

    def get(self, model_id: str) -> ModelRecord | None:
        """Return the record for *model_id*, or ``None`` if absent."""
        return self._records.get(model_id)

    def lookup_by_hash(self, version_hash: str | None) -> ModelRecord | None:
        """Return the first record whose ``version_hash`` matches.

        WQ-UNI-3151. Returns ``None`` if *version_hash* is falsy or if no
        record matches. Records whose ``version_hash`` is ``None`` are
        never matched (a search for ``None`` returns ``None``).
        """
        if not version_hash:
            return None
        for record in self._records.values():
            if record.version_hash == version_hash:
                return record
        return None

    def update_version_hash(self, model_id: str, version_hash: str) -> ModelRecord:
        """Replace *model_id*'s record with a new ``version_hash``.

        WQ-UNI-3151. Used by the model-refresh writer to record the new
        digest after attestation. Raises ``KeyError`` if *model_id* is not
        registered.
        """
        record = self._require(model_id)
        from dataclasses import replace
        new_record = replace(record, version_hash=version_hash)
        self._records[model_id] = new_record
        return new_record

    def list_active(self) -> list[ModelRecord]:
        """Return all records whose status is ACTIVE, in insertion order."""
        return [r for r in self._records.values() if r.status is ModelStatus.ACTIVE]

    def deprecate(self, model_id: str) -> None:
        """
        Mark *model_id* as DEPRECATED.

        Raises
        ------
        KeyError
            If *model_id* is not registered.
        ValueError
            If the model is not currently ACTIVE.
        """
        record = self._require(model_id)
        if record.status is not ModelStatus.ACTIVE:
            raise ValueError(
                f"Cannot deprecate model '{model_id}': "
                f"current status is '{record.status.value}', expected 'active'."
            )
        # frozen dataclass — replace via object.__setattr__ is forbidden;
        # store a new instance instead.
        self._records[model_id] = _with_status(record, ModelStatus.DEPRECATED)

    def retire(self, model_id: str) -> None:
        """
        Mark *model_id* as RETIRED.

        Raises
        ------
        KeyError
            If *model_id* is not registered.
        ValueError
            If the model is not DEPRECATED (must transition ACTIVE→DEPRECATED first),
            or if the model is already RETIRED.
        """
        record = self._require(model_id)
        if record.status is ModelStatus.ACTIVE:
            raise ValueError(
                f"Cannot retire model '{model_id}': "
                f"current status is 'active'. Must deprecate first."
            )
        if record.status is ModelStatus.RETIRED:
            raise ValueError(
                f"Model '{model_id}' is already retired."
            )
        self._records[model_id] = _with_status(record, ModelStatus.RETIRED)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _require(self, model_id: str) -> ModelRecord:
        record = self._records.get(model_id)
        if record is None:
            raise KeyError(f"Model '{model_id}' is not registered.")
        return record


# ---------------------------------------------------------------------------
# Module-level helper (not part of public API)
# ---------------------------------------------------------------------------

def _with_status(record: ModelRecord, status: ModelStatus) -> ModelRecord:
    """Return a copy of *record* with a new *status* (frozen dataclass safe)."""
    from dataclasses import replace
    return replace(record, status=status)
