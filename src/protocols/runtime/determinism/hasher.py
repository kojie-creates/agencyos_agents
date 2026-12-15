"""
Stateless SHA-256 canonical hasher — WQ-261.

Normalizes input via json.dumps(sort_keys=True, ensure_ascii=True, separators=(',', ':'))
before hashing. Returns lowercase hex digest.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


class ExecutionHasher:
    """Stateless canonical SHA-256 hasher for execution inputs and outputs."""

    def hash(self, data: Any) -> str:
        """
        Compute the SHA-256 hash of data after canonical JSON serialization.

        Serialization: json.dumps(sort_keys=True, ensure_ascii=True, separators=(',', ':'))
        Returns lowercase hex digest.
        """
        canonical = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
