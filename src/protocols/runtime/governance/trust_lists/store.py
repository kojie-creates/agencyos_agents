"""
WQ-UNI-2956 -- Trust list stores.

Two stores:

  * DiskCacheStore   -- production; reads active_snapshot.json under
                        knowledge/derived/trust_lists/eu_lotl/
  * InMemoryStore    -- tests only; constructed directly from a TrustList.

Both satisfy the TrustListStore Protocol consumed by TrustListLookup.

Paths are fenced: DiskCacheStore refuses any base that is not under
knowledge/derived/trust_lists/. This is a guardrail against accidental
writes to runtime_state/ (volatile per CLAUDE.md).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Protocol, runtime_checkable

from src.protocols.runtime.governance.trust_lists.schema import (
    ServiceStatus,
    ServiceType,
    TrustAnchor,
    TrustList,
)


@runtime_checkable
class TrustListStore(Protocol):
    """Minimal store surface consumed by TrustListLookup."""

    def load(self) -> TrustList: ...
    def is_stale(self) -> bool: ...
    def staleness_seconds(self) -> float: ...


@dataclass
class InMemoryStore:
    """Test-only store backed by a pre-built TrustList."""

    trust_list: TrustList
    ttl_seconds: float = 24 * 3600.0
    _now_override: Optional[datetime] = None

    def load(self) -> TrustList:
        return self.trust_list

    def _now(self) -> datetime:
        return self._now_override or datetime.now(timezone.utc)

    def staleness_seconds(self) -> float:
        last = datetime.fromisoformat(self.trust_list.last_fetch.replace("Z", "+00:00"))
        return max(0.0, (self._now() - last).total_seconds())

    def is_stale(self) -> bool:
        return self.staleness_seconds() > self.ttl_seconds


_ALLOWED_BASE_SUFFIX = Path("knowledge") / "derived" / "trust_lists"


@dataclass
class DiskCacheStore:
    """
    Reads the operator-confirmed active snapshot from disk.

    Layout (under base_dir):
        active_snapshot.json    -- {"source_url", "last_fetch",
                                    "signature_verified", "tl_sequence_number",
                                    "scheme_territory", "anchors": [...]}

    The fetcher writes fetched snapshots to a separate path; only the
    operator-confirmation action rewrites active_snapshot.json.
    """

    base_dir: Path
    ttl_seconds: float = 24 * 3600.0

    def __post_init__(self) -> None:
        self.base_dir = Path(self.base_dir).resolve()
        # Guardrail: refuse any base not under knowledge/derived/trust_lists/.
        parts = self.base_dir.as_posix()
        if "/knowledge/derived/trust_lists" not in parts:
            raise ValueError(
                f"DiskCacheStore base_dir must be under "
                f"knowledge/derived/trust_lists/, got: {self.base_dir}"
            )

    @property
    def active_path(self) -> Path:
        return self.base_dir / "active_snapshot.json"

    def load(self) -> TrustList:
        with self.active_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        anchors = tuple(
            TrustAnchor(
                country_code=a["country_code"],
                operator_name=a["operator_name"],
                service_type=ServiceType(a["service_type"]),
                service_identifier=a["service_identifier"],
                subject_dn=a["subject_dn"],
                valid_from=a["valid_from"],
                valid_to=a.get("valid_to"),
                status=ServiceStatus(a["status"]),
                tl_source_url=a["tl_source_url"],
            )
            for a in data.get("anchors", [])
        )
        return TrustList(
            source_url=data["source_url"],
            anchors=anchors,
            last_fetch=data["last_fetch"],
            signature_verified=bool(data["signature_verified"]),
            tl_sequence_number=int(data["tl_sequence_number"]),
            scheme_territory=data.get("scheme_territory"),
        )

    def staleness_seconds(self) -> float:
        tl = self.load()
        last = datetime.fromisoformat(tl.last_fetch.replace("Z", "+00:00"))
        return max(0.0, (datetime.now(timezone.utc) - last).total_seconds())

    def is_stale(self) -> bool:
        return self.staleness_seconds() > self.ttl_seconds
