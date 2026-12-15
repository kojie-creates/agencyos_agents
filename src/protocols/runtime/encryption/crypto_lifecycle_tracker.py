"""Cryptographic Lifecycle Tracker — WQ-UNI-018.

A read-only tracking layer that records algorithm deprecation state
and produces machine-readable signals for WQ-UNI-019 and WQ-UNI-020.
Does not enforce or block — purely informs.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class AlgorithmStatus(str, Enum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    HYBRID = "hybrid"
    RETIRED = "retired"


@dataclass(frozen=True)
class AlgorithmProfile:
    name: str
    status: AlgorithmStatus
    deprecation_date: Optional[str] = None
    successor_algorithm: Optional[str] = None
    rollover_deadline: Optional[str] = None
    registered_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    flagged_at: Optional[str] = None


@dataclass(frozen=True)
class KeyProfile:
    key_id: str
    algorithm: str
    created_at: str
    expires_at: str
    status: str = "active"


@dataclass(frozen=True)
class DeprecationSignal:
    algorithm: str
    status: AlgorithmStatus
    successor_algorithm: Optional[str]
    rollover_deadline: Optional[str]
    flagged_at: str


_global_registry: dict[str, AlgorithmProfile] = {}
_key_registry: dict[str, KeyProfile] = {}
_lock = threading.RLock()


def register_algorithm(
    name: str,
    status: AlgorithmStatus = AlgorithmStatus.ACTIVE,
    successor: Optional[str] = None,
    rollover_deadline: Optional[str] = None,
) -> AlgorithmProfile:
    """Register a new algorithm in the lifecycle tracker."""
    with _lock:
        profile = AlgorithmProfile(
            name=name,
            status=status,
            successor_algorithm=successor,
            rollover_deadline=rollover_deadline,
        )
        _global_registry[name] = profile
        return profile


def deprecate_algorithm(
    name: str,
    successor: str,
    rollover_deadline: str,
) -> DeprecationSignal:
    """Mark an algorithm as deprecated and return a DeprecationSignal."""
    with _lock:
        now = datetime.now(timezone.utc).isoformat()
        if name not in _global_registry:
            profile = AlgorithmProfile(name=name, status=AlgorithmStatus.ACTIVE)
            _global_registry[name] = profile

        old = _global_registry[name]
        profile = AlgorithmProfile(
            name=name,
            status=AlgorithmStatus.DEPRECATED,
            deprecation_date=now,
            successor_algorithm=successor,
            rollover_deadline=rollover_deadline,
            registered_at=old.registered_at,
            flagged_at=now,
        )
        _global_registry[name] = profile

        return DeprecationSignal(
            algorithm=name,
            status=AlgorithmStatus.DEPRECATED,
            successor_algorithm=successor,
            rollover_deadline=rollover_deadline,
            flagged_at=now,
        )


def get_algorithm_status(name: str) -> Optional[dict]:
    """Return status dict for a tracked algorithm, or None if not found."""
    with _lock:
        p = _global_registry.get(name)
        if p is None:
            return None
        return {
            "algorithm": p.name,
            "status": p.status.value,
            "successor_algorithm": p.successor_algorithm,
            "rollover_deadline": p.rollover_deadline,
            "flagged_at": p.flagged_at,
        }


def list_deprecated_algorithms() -> list[dict]:
    """Return all algorithms with status 'deprecated' or 'retired'."""
    with _lock:
        return [
            {
                "algorithm": p.name,
                "status": p.status.value,
                "successor_algorithm": p.successor_algorithm,
                "rollover_deadline": p.rollover_deadline,
                "flagged_at": p.flagged_at,
            }
            for p in _global_registry.values()
            if p.status in (AlgorithmStatus.DEPRECATED, AlgorithmStatus.RETIRED)
        ]


def get_key_profile(key_id: str) -> Optional[dict]:
    """Return key profile for a tracked key_id, or None if not found."""
    with _lock:
        p = _key_registry.get(key_id)
        if p is None:
            return None
        return {
            "key_id": p.key_id,
            "algorithm": p.algorithm,
            "created_at": p.created_at,
            "expires_at": p.expires_at,
            "status": p.status,
        }


def register_key(
    key_id: str,
    algorithm: str,
    expires_at: str,
    created_at: Optional[str] = None,
) -> KeyProfile:
    """Register a key in the lifecycle tracker."""
    with _lock:
        if created_at is None:
            created_at = datetime.now(timezone.utc).isoformat()
        profile = KeyProfile(
            key_id=key_id,
            algorithm=algorithm,
            created_at=created_at,
            expires_at=expires_at,
        )
        _key_registry[key_id] = profile
        return profile
