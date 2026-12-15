"""
runtime/retention/policy_store.py

In-memory store for ``RetentionPolicy`` objects (WQ-273).

Design constraints:
- One policy per ``DataCategory``; adding a second policy for the same
  category replaces the first.
- Initialised with default policies for every ``DataCategory`` defined in
  ``schema.py``.  Default retention periods align with regulatory minimums:
  all categories except ``snapshot`` retain for 7 years.  ``snapshot``
  retains for 3 years.
- No persistence layer — the store is rebuilt from defaults (and any
  programmatic overrides) at process start.  Engineering may add a file-
  backed loader in a follow-up work item.
- Constructor injection only: no global singletons inside this module.
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.retention.schema import DataCategory, RetentionPolicy, RetentionUnit


# ---------------------------------------------------------------------------
# Default policies
# ---------------------------------------------------------------------------

_DEFAULT_POLICIES: list[RetentionPolicy] = [
    RetentionPolicy(
        policy_id="default-audit_log",
        category=DataCategory.audit_log,
        retain_for=7,
        unit=RetentionUnit.years,
        legal_hold_override=True,
    ),
    RetentionPolicy(
        policy_id="default-causal_trace",
        category=DataCategory.causal_trace,
        retain_for=7,
        unit=RetentionUnit.years,
        legal_hold_override=True,
    ),
    RetentionPolicy(
        policy_id="default-report",
        category=DataCategory.report,
        retain_for=7,
        unit=RetentionUnit.years,
        legal_hold_override=True,
    ),
    RetentionPolicy(
        policy_id="default-decision_chain",
        category=DataCategory.decision_chain,
        retain_for=7,
        unit=RetentionUnit.years,
        legal_hold_override=True,
    ),
    RetentionPolicy(
        policy_id="default-snapshot",
        category=DataCategory.snapshot,
        retain_for=3,
        unit=RetentionUnit.years,
        legal_hold_override=True,
    ),
    RetentionPolicy(
        policy_id="default-attribution",
        category=DataCategory.attribution,
        retain_for=7,
        unit=RetentionUnit.years,
        legal_hold_override=True,
    ),
    RetentionPolicy(
        policy_id="default-client_evidence_document",
        category=DataCategory.client_evidence_document,
        retain_for=7,
        unit=RetentionUnit.years,
        legal_hold_override=True,
    ),
]


# ---------------------------------------------------------------------------
# RetentionPolicyStore
# ---------------------------------------------------------------------------


class RetentionPolicyStore:
    """In-memory registry of ``RetentionPolicy`` objects keyed by ``DataCategory``.

    Instantiated with default policies for every ``DataCategory``.  Callers may
    call ``add_policy`` to override individual categories at runtime.

    Usage::

        store = RetentionPolicyStore()
        policy = store.get_policy(DataCategory.audit_log)
    """

    def __init__(self) -> None:
        """Initialise the store and seed with default retention policies."""
        self._policies: dict[DataCategory, RetentionPolicy] = {}
        for policy in _DEFAULT_POLICIES:
            self._policies[policy.category] = policy

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------

    def add_policy(self, policy: RetentionPolicy) -> None:
        """Register or replace the retention policy for a category.

        Args:
            policy: A fully constructed ``RetentionPolicy``.  If a policy for
                    ``policy.category`` already exists it is replaced.
        """
        self._policies[policy.category] = policy

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def get_policy(self, category: DataCategory) -> Optional[RetentionPolicy]:
        """Return the active policy for ``category``, or None if absent.

        Args:
            category: The ``DataCategory`` to look up.

        Returns:
            The matching ``RetentionPolicy``, or ``None``.
        """
        return self._policies.get(category)

    def list_policies(self) -> list[RetentionPolicy]:
        """Return all registered policies as a list.

        Returns:
            List of ``RetentionPolicy`` instances in unspecified order.
        """
        return list(self._policies.values())
