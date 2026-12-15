"""
memory_core.embedding_pipeline — Embedding generation pipeline for derived projections.

Pipeline contract:
  - Embeddings are generated ONLY from derived projections, never from raw events.
  - The pipeline reads projection content from derived_store, generates embeddings,
    and writes them to vector_manifest.
  - Rebuild of a source projection triggers invalidation of associated embeddings.
  - Re-embedding reads the new projection content and generates fresh embeddings.
  - Invalid embeddings are never used for retrieval.
  - No circular embedding: retrieval_use / derived_injection events are excluded.

Embedding model:
  The pipeline accepts a pluggable embed_fn (callable that takes text and returns
  a list of floats). This allows swapping embedding models without changing the
  pipeline. A default deterministic hasher is provided for testing.

Public API:
  embed_projection(projection_id, embed_fn=None, ...) -> dict
  re_embed_projection(projection_id, embed_fn=None, ...) -> dict
  invalidate_and_re_embed(projection_id, embed_fn=None, ...) -> dict
  embed_user_projections(user_id, projection_type=None, embed_fn=None, ...) -> list[dict]
"""

from __future__ import annotations

import hashlib
import json
import struct
import uuid
from pathlib import Path
from typing import Any, Callable

from knowledge.memory import derived_store, vector_manifest
from knowledge.memory.event_filter import FILTER_VERSION as _FILTER_VERSION


# ---------------------------------------------------------------------------
# Circular embedding guard
# ---------------------------------------------------------------------------

_EXCLUDED_PROJECTION_TYPES: frozenset[str] = frozenset({
    "retrieval_use",
    "derived_injection",
})


class CircularEmbeddingError(Exception):
    """Raised when attempting to embed a retrieval view or causality projection."""


def _guard_circular(projection_type: str) -> None:
    """Prevent circular embedding of retrieval/causality projections."""
    if projection_type in _EXCLUDED_PROJECTION_TYPES:
        raise CircularEmbeddingError(
            f"embedding_pipeline: cannot embed projection_type {projection_type!r} — "
            f"circular embedding of retrieval views is not permitted"
        )


# ---------------------------------------------------------------------------
# Default embedding function (deterministic hash-based, for testing)
# ---------------------------------------------------------------------------

_DEFAULT_DIMENSION = 64
_DEFAULT_MODEL_ID = "deterministic-hash-64d"


def _default_embed_fn(text: str) -> list[float]:
    """
    Deterministic hash-based embedding for testing.

    Produces a 64-dimensional vector from SHA-256 of the input text.
    Same input always produces the same vector. NOT suitable for
    semantic similarity — use a real embedding model in production.
    """
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    # Unpack 32 bytes as 8 floats (each 4 bytes, little-endian)
    floats_from_hash = list(struct.unpack("<8f", digest))
    # Extend to 64 dimensions by hashing progressively
    vectors = floats_from_hash
    for i in range(7):
        chunk_digest = hashlib.sha256(digest + str(i).encode()).digest()
        vectors.extend(struct.unpack("<8f", chunk_digest))
    return vectors[:_DEFAULT_DIMENSION]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def embed_projection(
    projection_id: str,
    embed_fn: Callable[[str], list[float]] | None = None,
    model_id: str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Generate an embedding for a single derived projection.

    Reads the projection content from derived_store, generates an embedding
    vector via embed_fn, and writes the result to vector_manifest.

    Args:
        projection_id:   The projection to embed.
        embed_fn:        Callable that takes text and returns list[float].
                         Defaults to deterministic hash embedder (testing only).
        model_id:        Identifier for the embedding model. Defaults to
                         the default test model ID if embed_fn is None.
        derived_db_path: Override for DB path.

    Returns:
        Dict with embedding_id, projection_id, state, model_id, created_at.

    Raises:
        KeyError:               If projection_id not found in derived_store.
        CircularEmbeddingError: If projection_type is a retrieval view.
        vector_manifest errors: If write fails.
    """
    if embed_fn is None:
        embed_fn = _default_embed_fn
        model_id = model_id or _DEFAULT_MODEL_ID
    else:
        model_id = model_id or "custom"

    # Read projection from derived store
    projection = derived_store.read_projection(
        projection_id=projection_id,
        derived_db_path=derived_db_path,
    )
    if projection is None:
        raise KeyError(
            f"embedding_pipeline: projection {projection_id!r} not found in derived_store"
        )

    # Guard against circular embedding
    _guard_circular(projection["projection_type"])

    # Generate embedding from projection content
    content = projection["content"]
    vector = embed_fn(content)

    # Write to vector manifest
    embedding_id = str(uuid.uuid4())
    result = vector_manifest.write_embedding(
        embedding_id=embedding_id,
        projection_id=projection_id,
        user_id=projection["user_id"],
        projection_type=projection["projection_type"],
        source_content_hash=projection["content_hash"],
        embedding_vector=vector,
        model_id=model_id,
        derived_db_path=derived_db_path,
    )
    result["model_id"] = model_id
    return result


def re_embed_projection(
    projection_id: str,
    embed_fn: Callable[[str], list[float]] | None = None,
    model_id: str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Re-embed a projection after its content has been rebuilt.

    Invalidates existing embeddings for this projection, then generates
    a fresh embedding from the current projection content.

    Args:
        projection_id:   The projection to re-embed.
        embed_fn:        Embedding function.
        model_id:        Model identifier.
        derived_db_path: Override for DB path.

    Returns:
        Dict with embedding result plus invalidated_count.
    """
    # Invalidate old embeddings
    invalidated = vector_manifest.invalidate_by_projection(
        projection_id=projection_id,
        derived_db_path=derived_db_path,
    )

    # Generate fresh embedding
    result = embed_projection(
        projection_id=projection_id,
        embed_fn=embed_fn,
        model_id=model_id,
        derived_db_path=derived_db_path,
    )
    result["invalidated_count"] = invalidated
    return result


def invalidate_and_re_embed(
    projection_id: str,
    embed_fn: Callable[[str], list[float]] | None = None,
    model_id: str | None = None,
    derived_db_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Full invalidation + re-embedding workflow.

    Convenience wrapper that ensures the complete cycle:
      1. Invalidate all embeddings for the projection
      2. Generate a new embedding from current content
      3. Return the combined result

    This is the primary entry point for post-rebuild re-embedding.

    Args:
        projection_id:   The rebuilt projection to re-embed.
        embed_fn:        Embedding function.
        model_id:        Model identifier.
        derived_db_path: Override for DB path.

    Returns:
        Dict with new embedding details and invalidation count.
    """
    return re_embed_projection(
        projection_id=projection_id,
        embed_fn=embed_fn,
        model_id=model_id,
        derived_db_path=derived_db_path,
    )


def embed_user_projections(
    user_id: str,
    projection_type: str | None = None,
    embed_fn: Callable[[str], list[float]] | None = None,
    model_id: str | None = None,
    derived_db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """
    Embed all projections for a user, optionally filtered by type.

    Skips projections that are excluded from embedding (retrieval views).
    Skips projections that already have valid embeddings with matching
    content_hash (avoids redundant re-embedding).

    Args:
        user_id:         User whose projections to embed.
        projection_type: Optional filter.
        embed_fn:        Embedding function.
        model_id:        Model identifier.
        derived_db_path: Override for DB path.

    Returns:
        List of embedding result dicts (one per projection embedded).
    """
    # Get existing valid embeddings to check for duplicates
    existing = vector_manifest.get_valid_embeddings(
        user_id=user_id,
        projection_type=projection_type,
        derived_db_path=derived_db_path,
    )
    existing_hashes: dict[str, str] = {
        e["projection_id"]: e["source_content_hash"] for e in existing
    }

    # Query derived_store for all user projections
    # We need to check all sessions — use a direct DB query
    db_path = (
        Path(derived_db_path) if derived_db_path is not None
        else derived_store._default_derived_db_path()
    )

    if not db_path.exists():
        return []

    conn = derived_store._get_connection(db_path)
    try:
        if projection_type is not None:
            rows = conn.execute(
                """
                SELECT projection_id, projection_type, content_hash
                FROM derived_projections
                WHERE user_id = ? AND projection_type = ?
                """,
                (user_id, projection_type),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT projection_id, projection_type, content_hash
                FROM derived_projections
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchall()
    finally:
        conn.close()

    results = []
    for row in rows:
        pid = row["projection_id"]
        ptype = row["projection_type"]
        chash = row["content_hash"]

        # Skip excluded types (circular embedding guard)
        if ptype in _EXCLUDED_PROJECTION_TYPES:
            continue

        # Skip if already embedded with same content
        if pid in existing_hashes and existing_hashes[pid] == chash:
            continue

        # Skip projections with empty derived_from — these were built entirely
        # from operational events (filtered out by semantic filter). Embedding
        # an empty or zero-signal projection provides no retrieval value.
        proj = derived_store.read_projection(pid, derived_db_path=derived_db_path)
        if proj is None:
            continue
        if not proj.get("derived_from"):
            continue

        try:
            result = embed_projection(
                projection_id=pid,
                embed_fn=embed_fn,
                model_id=model_id,
                derived_db_path=derived_db_path,
            )
            results.append(result)
        except (KeyError, CircularEmbeddingError):
            continue

    return results
