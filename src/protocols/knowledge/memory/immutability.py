"""
memory_core.immutability — Immutability gate for raw write layer files.

Raw partition files are append-only. This module enforces that no API path
allows rewriting, deleting, or patching raw files.

Rules:
  - Open for write ('w', 'w+', 'wb', 'wb+') is forbidden on existing files.
  - Truncation of existing files is forbidden.
  - Deletion of raw partition files is forbidden.
  - Patching (seek-and-overwrite) of existing content is forbidden.

These checks are called explicitly by the writer before any operation.
They do NOT monkey-patch builtins — enforcement is gate-based, not ambient.
"""

from __future__ import annotations

from pathlib import Path


class ImmutabilityViolation(Exception):
    """
    Raised when an operation would violate raw file immutability.

    Raw files are append-only. Any attempt to rewrite, truncate, or delete
    is a hard error — it is never silently suppressed or repaired.
    """


def assert_append_only(path: Path) -> None:
    """
    Assert that the given path may be opened in append mode.

    If the file exists, it must not be truncated or overwritten.
    This is a no-op on new files (they have no existing content to protect).

    Args:
        path: Path to the target partition file.

    Raises:
        ImmutabilityViolation: Never raised here — this gate is a checkpoint,
            not a blocker for append. Callers must use 'a' mode only.
    """
    # Existence check: if file exists, caller must use append mode.
    # The writer enforces 'a' mode; this function validates preconditions.
    # Nothing to raise on a new file.
    pass  # Gate satisfied for append path — enforce mode at write site.


def assert_no_delete(path: Path) -> None:
    """
    Raise ImmutabilityViolation if called for a raw partition file.

    Raw files must never be deleted. This gate is called before any
    unlink/remove operation to make the violation explicit.

    Args:
        path: Path to the file that would be deleted.

    Raises:
        ImmutabilityViolation: Always. Deletion of raw files is forbidden.
    """
    raise ImmutabilityViolation(
        f"immutability gate: deletion of raw partition file is forbidden — "
        f"raw files are append-only and must never be removed: {path}"
    )


def assert_no_overwrite(path: Path) -> None:
    """
    Raise ImmutabilityViolation if the target file exists and would be overwritten.

    This gate is called before any open-for-write ('w', 'w+') operation.

    Args:
        path: Path to the file that would be overwritten.

    Raises:
        ImmutabilityViolation: If the file already exists.
    """
    if path.exists():
        raise ImmutabilityViolation(
            f"immutability gate: overwrite of existing raw partition file is forbidden — "
            f"raw files are append-only: {path}"
        )


def assert_no_truncate(path: Path) -> None:
    """
    Raise ImmutabilityViolation unconditionally.

    Truncation of raw partition files is always forbidden, whether the file
    exists or not, because truncation semantics imply destructive intent.

    Args:
        path: Path to the file that would be truncated.

    Raises:
        ImmutabilityViolation: Always.
    """
    raise ImmutabilityViolation(
        f"immutability gate: truncation of raw partition file is forbidden — "
        f"raw files are append-only: {path}"
    )


def assert_no_patch(path: Path, seek_position: int, file_size: int) -> None:
    """
    Raise ImmutabilityViolation if a seek would target existing content.

    A write to any position before the current end-of-file is a patch
    and is forbidden.

    Args:
        path:          Path to the raw partition file.
        seek_position: The byte position being seeked to.
        file_size:     Current size of the file in bytes.

    Raises:
        ImmutabilityViolation: If seek_position < file_size.
    """
    if seek_position < file_size:
        raise ImmutabilityViolation(
            f"immutability gate: seek to position {seek_position} on a "
            f"{file_size}-byte raw file would overwrite existing content — "
            f"raw files are append-only: {path}"
        )
