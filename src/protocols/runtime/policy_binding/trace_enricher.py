"""
Trace Enricher — WQ-265.

Attaches PolicyControlMapping data to a TraceEvent's output_state so that every
decision record carries its originating policy and framework control references.

Design constraints:
    - TraceEvent is a frozen dataclass — enrichment is NOT done by mutating it.
      Instead, the enricher produces an enriched output_state dict that the caller
      passes to TraceEmitter.emit(). See usage pattern below.
    - Constructor injection only. Registry is injected; no module-level state.
    - Fire-and-forget on missing mapping: if the registry returns None for a rule_id,
      the enricher attaches {"policy_binding": null} to output_state and logs a
      warning. It never raises — enrichment failure must not block the turn.
    - The enricher does not know about the audit log or compliance report. Those
      layers read the "policy_binding" key from the trace record's output_state.

Trace record contract (enforced by this module):
    output_state["policy_binding"] is one of:
        - dict  — serialised PolicyControlMapping.to_dict() when binding resolved
        - None  — when rule_id has no governance mapping (unmapped rule)
        - absent — when event carries no rule_version_id (non-rule events)

Usage pattern (Engineering wires this at the call site in the rule evaluation path):

    enricher = TraceEnricher(registry=policy_binding_registry)

    enriched_output = enricher.enrich_output_state(
        rule_id="GOV-R004",
        policy_version="1.0.0",
        base_output_state={"decision": "block", ...},
    )
    emitter.emit(
        event_type=RULE_DECISION,
        actor="rule_engine",
        input_state={...},
        output_state=enriched_output,   # carries policy_binding
        verdict="block",
        rule_version_id="GOV-R004@1.0.0",
    )

    # Downstream: audit log and compliance report read output_state["policy_binding"]
    # to surface policy and control references without additional lookups.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from .registry import PolicyBindingRegistry
from .schema import PolicyControlMapping

logger = logging.getLogger(__name__)


class TraceEnricher:
    """
    Enriches TraceEvent output_state dicts with policy binding information.

    Args:
        registry: PolicyBindingRegistry instance. Must already be initialised
                  with a valid mappings_path.
    """

    def __init__(self, registry: PolicyBindingRegistry) -> None:
        self._registry = registry

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def enrich_output_state(
        self,
        rule_id: str,
        policy_version: str,
        base_output_state: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Return a copy of base_output_state with "policy_binding" injected.

        Args:
            rule_id:           Governance rule identifier (e.g. "GOV-R004").
            policy_version:    Semver string of the active rule version.
            base_output_state: The output_state dict that would normally be passed
                               to TraceEmitter.emit(). Not mutated in place.

        Returns:
            New dict = base_output_state | {"policy_binding": <dict or None>}
        """
        try:
            mapping = self._resolve_binding(rule_id, policy_version)
            binding_value = mapping.to_dict() if mapping is not None else None
            return {**base_output_state, "policy_binding": binding_value}
        except Exception:
            logger.exception(
                "TraceEnricher.enrich_output_state: unexpected error for rule_id=%s version=%s — returning base state with policy_binding=None",
                rule_id,
                policy_version,
            )
            return {**base_output_state, "policy_binding": None}

    def enrich_event_dict(self, event_dict: Dict[str, Any]) -> Dict[str, Any]:
        """
        Post-hoc enrichment path for events already serialised to dict.

        Used when re-hydrating existing CausalTraceRecord entries that predate
        WQ-265 and carry a rule_version_id but no policy_binding in output_state.

        Args:
            event_dict: A dict matching the CausalTraceRecord field layout.
                        Must contain "rule_version_id" to trigger enrichment.
                        If "rule_version_id" is absent or None, returned unchanged.

        Returns:
            event_dict with output_state["policy_binding"] injected, or the
            original dict unchanged if enrichment cannot proceed.

        Contract:
            - rule_version_id format expected: "<rule_id>@<version>"
              (e.g. "GOV-R004@1.0.0"). Engineering must document the canonical
              format in causal_trace_schema.md.
            - If format does not match, log a warning and return dict unchanged.
        """
        try:
            rule_version_id = event_dict.get("rule_version_id")
            if not rule_version_id:
                return event_dict

            # Parse "<rule_id>@<version>"
            if "@" not in rule_version_id:
                logger.warning(
                    "TraceEnricher.enrich_event_dict: malformed rule_version_id=%r — expected '<rule_id>@<version>'",
                    rule_version_id,
                )
                return event_dict

            rule_id, policy_version = rule_version_id.split("@", 1)
            if not rule_id or not policy_version:
                logger.warning(
                    "TraceEnricher.enrich_event_dict: malformed rule_version_id=%r — empty segment",
                    rule_version_id,
                )
                return event_dict

            # Check if already enriched
            output_state = event_dict.get("output_state") or {}
            if "policy_binding" in output_state:
                return event_dict

            # Enrich a copy — never mutate input
            mapping = self._resolve_binding(rule_id, policy_version)
            binding_value = mapping.to_dict() if mapping is not None else None

            new_output_state = {**output_state, "policy_binding": binding_value}
            return {**event_dict, "output_state": new_output_state}
        except Exception:
            logger.exception(
                "TraceEnricher.enrich_event_dict: unexpected error — returning event_dict unchanged"
            )
            return event_dict

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _resolve_binding(
        self, rule_id: str, policy_version: str
    ) -> Optional[PolicyControlMapping]:
        """
        Delegate to registry.resolve(). Log a warning on None return.

        Returns:
            PolicyControlMapping or None.
        """
        mapping = self._registry.resolve(rule_id, policy_version)
        if mapping is None:
            logger.warning(
                "TraceEnricher._resolve_binding: no policy mapping found for rule_id=%s version=%s",
                rule_id,
                policy_version,
            )
        return mapping
