"""
Regulation Binding Stamp — WQ-ARCH-14.

Stamps the current ``RegulationVersionBinding`` for an EXPLICIT, caller-supplied
``framework_id`` onto a fresh ``EnforcementDecision`` so PRISM
``_derive_regulatory_basis`` (runtime/prism/enforcement_explainer.py) can produce a
non-empty ``regulatory_basis``.

Architect contract (team/handoffs/WQ-ARCH-14_architect_design.md):
  - ``framework_id`` is supplied by the calling context that already knows its
    regulation. It is NEVER derived from ``control_id`` — the control -> framework
    relation is one-to-many (ControlEntry.framework_refs is a list) and partly
    ucl-dead (UCL controls key framework_id="ucl", which no engine binds). Reversing
    framework from control_id would fabricate a regulatory_basis. (Rejected Option 3.)
  - No-op when no current binding exists for ``framework_id`` (unbound framework, or
    a ucl-only path with no caller framework). Empty basis is the truthful answer
    there, not a defect.
  - The frozen ``EnforcementDecision`` is stamped via ``object.__setattr__`` — the
    same pattern the gate uses for its own post-evaluation attributes
    (runtime/compliance/invariant/enforcement_gate.py:755).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.invariant.enforcement_gate import EnforcementDecision
    from src.protocols.runtime.compliance.regulation_version_binding import (
        RegulationVersionBindingStore,
    )


def stamp_regulation_binding(
    decision: "EnforcementDecision",
    framework_id: str,
    store: "RegulationVersionBindingStore",
) -> "EnforcementDecision":
    """Stamp the current binding for ``framework_id`` onto a fresh decision.

    No-op (returns decision unchanged) when no current binding exists.
    ``framework_id`` is supplied by the calling context — NEVER derived from
    ``control_id``.

    Parameters
    ----------
    decision:
        The freshly produced (frozen) EnforcementDecision to stamp.
    framework_id:
        The regulation framework the CALLER knows it is enforcing, e.g.
        "EU_AI_ACT", "HIPAA", "NIS2". Looked up verbatim against the store.
    store:
        The RegulationVersionBindingStore to resolve the current binding from.

    Returns
    -------
    EnforcementDecision
        The same decision instance. When a current binding exists for
        ``framework_id`` its ``regulation_binding`` field is set to that binding;
        otherwise the decision is returned unchanged (``regulation_binding`` stays
        whatever it already was, i.e. ``None`` for a fresh decision).
    """
    binding = store.get_current(framework_id)
    if binding is not None:
        object.__setattr__(decision, "regulation_binding", binding)
    return decision
