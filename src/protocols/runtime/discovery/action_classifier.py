"""Action-Boundary Classifier (WQ-HARNESS-06, roadmap D1.2).

Populates ActionProfile from scan data. Deterministic-only v1 — no AI
anywhere. Directly-observed signals yield ``deterministic`` assessments;
weak/partial signals yield ``unconfirmed``; an unfired class yields **no
assessment** (absence of signal is not evidence of absence).

Evidence contract (per agent_id):
    evidence[agent_id] = {
        "signals":      {signal_text: observed_value},  # directly observed
        "weak_signals": {signal_text: observed_value},  # partial/suggestive
    }
Scanners/adapters may also embed direct observations in
``DiscoveredAgent.metadata["observed_signals"]`` (same shape as "signals").

Signal texts MUST come from ACTION_CLASS_SIGNALS (WQ-HARNESS-01); an
unknown signal string raises — fail-loud, no silent typo swallowing.

Confidence = (direct + 0.5 * weak) / total_signals_for_class, capped 1.0.
Status: any direct signal -> deterministic; weak-only -> unconfirmed.

Harness profiler slot: ``run_harness(profiler=lambda sr: classify_agents(
sr, evidence=...))``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

from src.protocols.runtime.discovery.action_profile import ActionAssessment, ActionProfile
from src.protocols.runtime.discovery.action_taxonomy import ACTION_CLASS_SIGNALS, ActionClass
from src.protocols.runtime.discovery.schema import DiscoveredAgent, ScanResult


PROFILER_VERSION = "action_classifier.v1"

# signal text -> owning action class (derived once from the taxonomy table)
_SIGNAL_TO_CLASS: dict[str, ActionClass] = {
    signal: spec.action_class
    for spec in ACTION_CLASS_SIGNALS.values()
    for signal in spec.inference_signals
}


def _gather_observations(
    agent: DiscoveredAgent,
    agent_evidence: Mapping[str, Any],
) -> tuple[dict[str, str], dict[str, str]]:
    """Merge direct + weak observations for one agent; validate signal texts."""
    direct: dict[str, str] = {}
    weak: dict[str, str] = {}
    direct.update(agent_evidence.get("signals", {}))
    direct.update(agent.metadata.get("observed_signals", {}))
    weak.update(agent_evidence.get("weak_signals", {}))
    for signal in (*direct, *weak):
        if signal not in _SIGNAL_TO_CLASS:
            raise ValueError(
                f"unknown signal for agent {agent.agent_id!r}: {signal!r} — "
                "signal texts must come from ACTION_CLASS_SIGNALS"
            )
    return direct, weak


def classify_agents(
    scan_result: ScanResult,
    *,
    evidence: Mapping[str, Mapping[str, Any]],
) -> tuple[ActionProfile, ...]:
    """Build one ActionProfile per discovered agent from observed signals.

    Deterministic and order-stable: agents sorted by agent_id, assessments
    in taxonomy enum order. See module docstring for the evidence contract.
    """
    profiled_at = datetime.now(timezone.utc).isoformat()
    profiles: list[ActionProfile] = []

    for agent in sorted(scan_result.discovered_agents, key=lambda a: a.agent_id):
        direct, weak = _gather_observations(agent, evidence.get(agent.agent_id, {}))

        assessments: list[ActionAssessment] = []
        for action_class in ActionClass:
            spec = ACTION_CLASS_SIGNALS[action_class]
            fired_direct = [s for s in spec.inference_signals if s in direct]
            fired_weak = [s for s in spec.inference_signals if s in weak]
            if not fired_direct and not fired_weak:
                continue  # no assessment — absence is not evidence of absence

            confidence = min(
                1.0,
                (len(fired_direct) + 0.5 * len(fired_weak))
                / len(spec.inference_signals),
            )
            refs = tuple(
                f"{s} :: observed={direct[s]}" for s in fired_direct
            ) + tuple(
                f"{s} :: weak={weak[s]}" for s in fired_weak
            )
            assessments.append(ActionAssessment(
                action_class=action_class,
                present=True,
                confidence=confidence,
                evidence_refs=refs,
                verification_status=(
                    "deterministic" if fired_direct else "unconfirmed"
                ),
            ))

        profiles.append(ActionProfile(
            agent_id=agent.agent_id,
            actions=tuple(assessments),
            profiled_at=profiled_at,
            profiler_version=PROFILER_VERSION,
        ))

    return tuple(profiles)
