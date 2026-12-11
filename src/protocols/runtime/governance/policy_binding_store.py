"""
Append-only policy-to-rule binding store.

Persists to runtime/data/policy_bindings.json relative to the package root.
All binding records are immutable after creation — no updates or deletes.
New bindings are added when mappings change; existing bindings are preserved
for full audit traceability.

Design constraints:
    - Append-only: no mutation of existing bindings.
    - No I/O in this module.
    - All entries are frozen dataclasses.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict
from typing import Dict, List, Optional

from .policy_schema import PolicyBinding

# Resolve persistence path relative to the runtime/ package root.
_RUNTIME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_BINDINGS_PATH = os.path.join(_RUNTIME_DIR, "data", "policy_bindings.json")

# WQ-UNI-2993 — super-admin cross-org sentinel. Only honored when caller
# is admin AND caller org_id == "system". Enforcement is at the caller.
ALL_ORGS_SENTINEL = "__all__"


class PolicyBindingCorruption(Exception):
    """Raised when a persisted binding record is missing required fields
    (e.g. org_id after the WQ-UNI-2993 migration) and no backfill env is
    set."""


class PolicyBindingStore:
    """
    Append-only store for rule-to-policy binding records.

    Thread-safe. Loads existing bindings from disk on construction.

    Lookup strategies:
        get_bindings_for_rule(rule_id)     — all bindings for a rule (by rule_id)
        get_bindings_for_policy(policy_id) — all bindings for a policy (by policy_id)
        get_current_binding(rule_id)       — binding with ACTIVE rule version (if any)
    """

    def __init__(self, bindings_path: Optional[str] = None) -> None:
        self._path = bindings_path or _DEFAULT_BINDINGS_PATH
        self._lock = threading.Lock()
        self._entries: List[PolicyBinding] = []
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_binding(self, binding: PolicyBinding) -> None:
        """
        Append a new binding record.

        Bindings are immutable once added — this operation is append-only.
        """
        with self._lock:
            self._entries.append(binding)
            self._persist()

    def submit(self, envelope, *, sod_enforcer=None) -> None:
        """
        WQ-325 — Gated entry point.

        Admit the envelope through the governance isolation gate, construct a
        PolicyBinding from the payload, and append it via add_binding().
        """
        from src.protocols.runtime.isolation.input_gate import admit
        payload = admit(envelope, sod_enforcer=sod_enforcer)
        binding = PolicyBinding(**payload)
        return self.add_binding(binding)

    def get_bindings_for_rule(self, rule_id: str) -> List[PolicyBinding]:
        """Return all bindings for a given rule_id."""
        with self._lock:
            return [b for b in self._entries if b.rule_id == rule_id]

    def get_bindings_for_policy(self, policy_id: str) -> List[PolicyBinding]:
        """Return all bindings for a given policy_id."""
        with self._lock:
            return [b for b in self._entries if b.policy_id == policy_id]

    def get_current_binding(self, rule_id: str) -> Optional[PolicyBinding]:
        """
        Return the active binding for a rule_id, supersession-aware.

        A binding is "active" iff:
          - no later binding references it via supersedes_binding_id, AND
          - it is not itself a retirement marker.

        Returns None if no bindings exist for rule_id, or if every binding
        for this rule has been retired or superseded (edge case — typically
        the superseder itself is active). If multiple active bindings exist
        (should be rare — only when the same rule enforces multiple policies)
        the last-inserted one is returned.
        """
        with self._lock:
            rule_bindings = [b for b in self._entries if b.rule_id == rule_id]
            if not rule_bindings:
                return None
            superseded_ids = {
                b.supersedes_binding_id for b in self._entries
                if b.supersedes_binding_id
            }
            active = [
                b for b in rule_bindings
                if b.binding_id not in superseded_ids and not b.is_retirement
            ]
            return active[-1] if active else None

    def get_current_bindings_for_rule(self, rule_id: str) -> List[PolicyBinding]:
        """Return all active bindings for a rule — the same rule can enforce multiple policies."""
        with self._lock:
            superseded_ids = {
                b.supersedes_binding_id for b in self._entries
                if b.supersedes_binding_id
            }
            return [
                b for b in self._entries
                if b.rule_id == rule_id
                and b.binding_id not in superseded_ids
                and not b.is_retirement
            ]

    def list_all_bindings(self, org_id: Optional[str] = None) -> List[PolicyBinding]:
        """Return bindings in insertion order.

        WQ-UNI-2993: ``org_id`` is now required for tenant callers. The
        legacy zero-arg form remains available for super-admin code paths
        that pass ``org_id=None`` (internal callers with caller org_id
        ``"system"`` and admin role — enforcement is at the caller).
        The sentinel ``"__all__"`` returns every binding across tenants.
        """
        with self._lock:
            if org_id is None or org_id == ALL_ORGS_SENTINEL:
                return list(self._entries)
            return [b for b in self._entries if b.org_id == org_id]

    def get_policy_map(
        self, org_id: Optional[str] = None
    ) -> Dict[str, List[PolicyBinding]]:
        """
        Return a policy_id -> [bindings] map for the full policy map API.

        WQ-UNI-2993: filtered by ``org_id``. The sentinel ``"__all__"``
        returns every tenant's bindings; reserved for super-admin callers
        (admin role AND caller org_id == "system"). Non-admin callers
        MUST pass a concrete org_id.
        """
        with self._lock:
            scoped = (
                self._entries
                if org_id is None or org_id == ALL_ORGS_SENTINEL
                else [b for b in self._entries if b.org_id == org_id]
            )
            result: Dict[str, List[PolicyBinding]] = {}
            for b in scoped:
                result.setdefault(b.policy_id, []).append(b)
            return result

    def get_rule_map(
        self, org_id: Optional[str] = None
    ) -> Dict[str, List[PolicyBinding]]:
        """
        Return a rule_id -> [bindings] map for traceability.

        WQ-UNI-2993: same tenant semantics as ``get_policy_map``.
        """
        with self._lock:
            scoped = (
                self._entries
                if org_id is None or org_id == ALL_ORGS_SENTINEL
                else [b for b in self._entries if b.org_id == org_id]
            )
            result: Dict[str, List[PolicyBinding]] = {}
            for b in scoped:
                result.setdefault(b.rule_id, []).append(b)
            return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _persist(self) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        payload = [asdict(b) for b in self._entries]
        with open(self._path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)

    def _load(self) -> None:
        if not os.path.exists(self._path):
            return
        with open(self._path, "r", encoding="utf-8") as fh:
            try:
                raw = json.load(fh)
            except json.JSONDecodeError:
                raw = []
        self._entries = []
        backfill_org = os.environ.get("OBEXGATE_BACKFILL_ORG_ID")
        needs_rewrite = False
        for d in raw:
            # Tolerate pre-supersession records by defaulting new fields.
            d.setdefault("supersedes_binding_id", None)
            d.setdefault("is_retirement", False)
            # WQ-UNI-2993: org_id is required. Missing => corruption unless
            # the one-shot backfill env var is set.
            if "org_id" not in d or d.get("org_id") in (None, ""):
                if backfill_org:
                    d["org_id"] = backfill_org
                    needs_rewrite = True
                else:
                    raise PolicyBindingCorruption(
                        f"PolicyBinding missing required org_id: binding_id="
                        f"{d.get('binding_id')!r}. Set OBEXGATE_BACKFILL_ORG_ID "
                        f"to perform a one-shot backfill."
                    )
            self._entries.append(PolicyBinding(**d))
        if needs_rewrite:
            # One-shot backfill rewrite so subsequent loads do not need the env.
            self._persist()