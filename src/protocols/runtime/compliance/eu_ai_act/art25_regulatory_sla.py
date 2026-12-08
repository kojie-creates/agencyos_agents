# coding: utf-8
# WQ-UNI-3449
"""
runtime/compliance/eu_ai_act/art25_regulatory_sla.py -- WQ-UNI-3449

Per-tenant SLA contract dataclass + in-memory TenantSLARegistry with optional
JSON file boot persistence in runtime_state/.

Authority: WQ-UNI-3449 architect design (2026-05-20)
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# RegulatorySLA frozen dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegulatorySLA:
    """Per-tenant regulatory response SLA contract.

    Fields:
        tenant_id:                      Tenant identifier string.
        response_deadline_days:         Days to respond after trigger (default 30).
        registered_assessments_to_review: Tuple of assessment IDs requiring review.
        operational_response_plan:      Free-text operational response description.
    """

    tenant_id: str
    response_deadline_days: int = 30
    registered_assessments_to_review: tuple[str, ...] = ()
    operational_response_plan: str = ""


# ---------------------------------------------------------------------------
# TenantSLARegistry -- in-memory with optional JSON boot persistence
# ---------------------------------------------------------------------------

class TenantSLARegistry:
    """Thread-safe in-memory SLA registry with optional JSON file persistence.

    When *state_path* is provided, SLAs are loaded from the JSON file on init
    and written back on every register() / deregister() call.  When None
    (default), the registry is purely in-memory.
    """

    def __init__(self, state_path: Optional[str] = None) -> None:
        self._slas: dict[str, RegulatorySLA] = {}
        self._lock = threading.RLock()
        self._state_path: Optional[Path] = Path(state_path) if state_path else None

        if self._state_path is not None:
            self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get(self, tenant_id: str) -> RegulatorySLA:
        """Return the SLA for *tenant_id*, or a default SLA if not registered."""
        with self._lock:
            return self._slas.get(
                tenant_id, RegulatorySLA(tenant_id=tenant_id)
            )

    def register(self, sla: RegulatorySLA) -> None:
        """Register or update an SLA for a tenant."""
        with self._lock:
            self._slas[sla.tenant_id] = sla
        self._persist()

    def deregister(self, tenant_id: str) -> None:
        """Remove an SLA entry."""
        with self._lock:
            self._slas.pop(tenant_id, None)
        self._persist()

    def all_tenants(self) -> tuple[str, ...]:
        """Return all registered tenant IDs."""
        with self._lock:
            return tuple(self._slas.keys())

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if self._state_path is None or not self._state_path.exists():
            return
        try:
            raw = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return

        if not isinstance(raw, dict):
            return

        for tenant_id, sla_dict in raw.items():
            if not isinstance(sla_dict, dict):
                continue
            self._slas[tenant_id] = RegulatorySLA(
                tenant_id=tenant_id,
                response_deadline_days=sla_dict.get("response_deadline_days", 30),
                registered_assessments_to_review=tuple(
                    sla_dict.get("registered_assessments_to_review", ())
                ),
                operational_response_plan=sla_dict.get(
                    "operational_response_plan", ""
                ),
            )

    def _persist(self) -> None:
        if self._state_path is None:
            return
        data: dict[str, dict] = {}
        with self._lock:
            for tenant_id, sla in self._slas.items():
                data[tenant_id] = {
                    "response_deadline_days": sla.response_deadline_days,
                    "registered_assessments_to_review": list(
                        sla.registered_assessments_to_review
                    ),
                    "operational_response_plan": sla.operational_response_plan,
                }
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            self._state_path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass
