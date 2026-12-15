"""WQ-UNI-3206: Supabase-backed Reflect artefact persistence.

Simple append+query adapter for the ``reflect_artefacts`` table.
Uses direct PostgREST calls (no supabase-py dependency), matching the
pattern in ``runtime/witness/supabase_persistence.py``.

Artefact types: drift_signal, trust_score, reviewer_drift, incident_retrospective,
policy_feedback, model_refresh_event, intelligence_pattern.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import requests

logger = logging.getLogger(__name__)


class SupabaseReflectPersistence:
    """Persist and query Reflect artefacts from the ``reflect_artefacts`` table.

    Append-only: the table has no UPDATE / DELETE paths in Reflect's
    asymmetric-coupling contract.
    """

    def __init__(
        self,
        url: str,
        service_key: str,
        *,
        table: str = "reflect_artefacts",
    ) -> None:
        self._url = url.rstrip("/")
        self._key = service_key
        self._table = table

    # -- HTTP helpers ---------------------------------------------------------

    def _headers(self, *, prefer: str = "return=representation") -> dict[str, str]:
        return {
            "apikey": self._key,
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "Prefer": prefer,
        }

    def _read_headers(self) -> dict[str, str]:
        return {
            "apikey": self._key,
            "Authorization": f"Bearer {self._key}",
        }

    # -- append ----------------------------------------------------------------

    def append_artefact(
        self,
        artefact_type: str,
        agent_id: str,
        payload: dict[str, Any],
        detected_at: str | None = None,
    ) -> dict[str, Any] | None:
        """Insert one Reflect artefact row.

        Returns the created row dict, or ``None`` on failure (caller logs).
        """
        detected = detected_at or datetime.utcnow().isoformat()
        row = {
            "artefact_type": artefact_type,
            "agent_id": agent_id,
            "payload": payload,
            "detected_at": detected,
        }
        endpoint = f"{self._url}/rest/v1/{self._table}"
        try:
            resp = requests.post(
                endpoint,
                headers=self._headers(),
                json=row,
                timeout=10,
            )
            resp.raise_for_status()
            created = resp.json()
            if isinstance(created, list) and created:
                return created[0]
            return created
        except requests.RequestException as exc:
            logger.error(
                "[reflect] Supabase append failed: %s", exc,
            )
            return None

    # -- query -----------------------------------------------------------------

    def query_artefacts(
        self,
        artefact_type: str | None = None,
        agent_id: str | None = None,
        since: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Query Reflect artefacts with optional filters.

        Returns list of row dicts ordered by ``detected_at`` descending.
        """
        params: list[str] = [
            f"select=id,artefact_type,agent_id,payload,detected_at,created_at",
            "order=detected_at.desc",
            f"limit={limit}",
        ]
        if artefact_type:
            params.append(f"artefact_type=eq.{artefact_type}")
        if agent_id:
            params.append(f"agent_id=eq.{agent_id}")
        if since:
            params.append(f"detected_at=gte.{since}")

        endpoint = f"{self._url}/rest/v1/{self._table}?" + "&".join(params)
        try:
            resp = requests.get(endpoint, headers=self._read_headers(), timeout=15)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            logger.error(
                "[reflect] Supabase query failed: %s", exc,
            )
            return []

    # -- convenience: latest by type -----------------------------------------

    def latest_by_type(
        self,
        artefact_type: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Return the *limit* most recent artefacts of a given type."""
        return self.query_artefacts(artefact_type=artefact_type, limit=limit)
