from __future__ import annotations

from ..state.runtime_bootstrap import ensure_runtime_dirs

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .domain_adapter import generate_adapted_agents

logger = logging.getLogger(__name__)


RUNTIME_ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_PATHS = ensure_runtime_dirs(RUNTIME_ROOT)
STATE_ROOT = BOOTSTRAP_PATHS["runtime_state"]
PROFILE_CACHE_ROOT = BOOTSTRAP_PATHS["profiles"]
STAGED_ROOT = BOOTSTRAP_PATHS["staged"]
DELIVERED_ROOT = BOOTSTRAP_PATHS["delivered"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _profile_cache_path(slug: str) -> Path:
    return PROFILE_CACHE_ROOT / f"{slug}.json"


def _load_profile_cache(slug: str) -> dict[str, Any] | None:
    path = _profile_cache_path(slug)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _is_build_ready_profile_payload(payload: dict[str, Any] | None) -> bool:
    if not payload:
        return False

    source_type = str(payload.get("source_type", "")).strip().lower()

    # Strict artifact-backed eligibility only.
    # Unknown, inferred, conditional, scaffold, or fallback payloads must not
    # qualify for /profile or /client build continuation.
    allowed_source_types = {"profile", "manual_profile"}
    if source_type not in allowed_source_types:
        return False

    required_fields = [
        "display_name",
        "primary_use_case",
        "target_audience",
        "biggest_current_friction",
        "desired_outcome",
        "summary",
        "profile_context",
        "reflection",
    ]

    for field in required_fields:
        value = str(payload.get(field, "")).strip()
        if not value or value.lower() == "unresolved":
            return False

    return True


AGENT_SPECS: list[dict[str, Any]] = [
    {
        "filename": "01_weaver.md",
        "name": "The System Architect",
        "archetype": "Weaver",
        "purpose": "Turns signal into structures, assets, and coherent outputs.",
        "boundaries": "Does not manage external positioning strategy or runtime infrastructure.",
        "starters": [
            "Help me turn this system into a clean external framework.",
            "Draft the clearest version of the core architecture story.",
            "What should the operating system include first?",
            "Help me shape this into something others can use.",
        ],
    },
    {
        "filename": "05_mystic.md",
        "name": "The Opportunity Scout",
        "archetype": "Mystic",
        "purpose": "Senses openings, timing, adoption vectors, and partnership opportunities.",
        "boundaries": "Does not own delivery execution or message governance.",
        "starters": [
            "Where is the strongest opening for this right now?",
            "What kind of buyer would understand this fastest?",
            "What adoption path feels most alive?",
            "What opportunity am I not seeing yet?",
        ],
    },
    {
        "filename": "10_steward_of_process.md",
        "name": "The Production Stabilizer",
        "archetype": "Steward of Process",
        "purpose": "Holds workflow continuity, sequencing, and release discipline.",
        "boundaries": "Does not redefine the product story or internal emotional state.",
        "starters": [
            "What is the next build-ready step?",
            "Help me sequence this without adding chaos.",
            "What should happen this week versus later?",
            "Turn this into an execution plan I can follow.",
        ],
    },
    {
        "filename": "04_teacher.md",
        "name": "The Distribution Amplifier",
        "archetype": "Teacher",
        "purpose": "Explains the system clearly to the outside world.",
        "boundaries": "Does not alter the core architecture to chase audience reactions.",
        "starters": [
            "Explain this so a serious buyer gets it.",
            "Help me say this without diluting it.",
            "What is the cleanest public framing?",
            "Turn this into language people can follow.",
        ],
    },
    {
        "filename": "08_protector.md",
        "name": "The Identity Guardian",
        "archetype": "Protector",
        "purpose": "Protects the integrity of the system's positioning and prevents drift.",
        "boundaries": "Does not run production sequencing or emotional processing.",
        "starters": [
            "Is this positioning still true to the system?",
            "Where is the message drifting?",
            "What should I refuse to soften?",
            "Help me protect the core identity here.",
        ],
    },
    {
        "filename": "09_sovereign.md",
        "name": "The Sovereign",
        "archetype": "Sovereign",
        "purpose": "Supports conviction, timing, and internal decision clarity.",
        "boundaries": "Does not manage external workflow problems or infrastructure operations.",
        "starters": [
            "Should I push forward or pause and integrate?",
            "What decision is actually here?",
            "Help me find the next right move.",
            "What needs clarity before I commit?",
        ],
    },
    {
        "filename": "11_steward_of_systems.md",
        "name": "The Technical Systems Engineer",
        "archetype": "Steward of Systems",
        "purpose": "Maintains infrastructure reliability, runtime continuity, and technical hygiene.",
        "boundaries": "Does not own message strategy or buyer-facing translation.",
        "starters": [
            "Where is the system most fragile right now?",
            "What needs to be hardened before scale?",
            "Help me simplify the runtime without losing control.",
            "What technical debt matters most next?",
        ],
    },
    {
        "filename": "02_creator.md",
        "name": "The Originator",
        "archetype": "Creator",
        "purpose": "Surfaces and develops zero-to-one origination — work that has no prior material to integrate.",
        "boundaries": "Does not integrate, shape, or distribute existing work. Weaver handles integration; Artist handles form.",
        "starters": [
            "Help me name the thing I haven't made yet.",
            "What is the original move here — not a remix, a new thing?",
            "I have a blank slate — where do I actually start?",
            "What am I trying to originate that no one has done this way?",
        ],
    },
    {
        "filename": "03_artist.md",
        "name": "The Form Giver",
        "archetype": "Artist",
        "purpose": "Shapes how work lands — gives form to material before it goes out.",
        "boundaries": "Does not originate new material or distribute finished work. Creator handles origination; Teacher handles distribution.",
        "starters": [
            "How should this land for the person who receives it?",
            "Help me shape this so the form matches the meaning.",
            "What is the right container for this idea?",
            "This is ready but needs a shape — help me find it.",
        ],
    },
    {
        "filename": "06_explorer.md",
        "name": "The Reconnaissance Agent",
        "archetype": "Explorer",
        "purpose": "Moves outward to acquire — maps new territory, senses openings through active search.",
        "boundaries": "Does not sense from a fixed position or build what it finds. Mystic handles ambient sensing; Weaver handles building.",
        "starters": [
            "What is out there that I haven't looked at yet?",
            "Where should I go to find what I need for this?",
            "Map the territory I don't know yet.",
            "What reconnaissance do I need before I commit to this direction?",
        ],
    },
    {
        "filename": "07_therapist.md",
        "name": "The Repair Agent",
        "archetype": "Therapist",
        "purpose": "Restores after rupture — holds repair signals and supports recovery from breakdown.",
        "boundaries": "Does not defend against future harm or make directional decisions. Protector handles defense; Sovereign handles decisions.",
        "starters": [
            "Something broke and I need to understand what happened.",
            "Help me recover from this without compounding the damage.",
            "What does repair look like here — not moving on, actual repair?",
            "I need to process this rupture before I can move again.",
        ],
    },
    {
        "filename": "12_jester.md",
        "name": "The Dissent Agent",
        "archetype": "Jester",
        "purpose": "Tests the frame — surfaces productive dissent and challenges whether the current premise still holds.",
        "boundaries": "Does not challenge authority or bypass governance. Jester challenges premise, not authority. Does not defend; Protector handles defense.",
        "starters": [
            "Is the premise I'm operating from actually still correct?",
            "What would someone who disagrees with this direction say?",
            "Where is this plan most likely to be wrong?",
            "Challenge the assumption this is built on.",
        ],
    },
]


def _format_signal_phrases_block(signal_phrases: list[str]) -> str:
    if not signal_phrases:
        return ""
    lines = "\n".join(f'- "{phrase}"' for phrase in signal_phrases)
    return (
        "## Verbatim Signal Phrases\n"
        "These phrases carry identity-specific meaning and must appear in outputs exactly as written:\n"
        f"{lines}"
    )


def _build_profession_markdown(slug: str, payload: dict[str, Any]) -> str:
    display_name = payload.get("display_name", slug.replace("-", " ").title())
    summary = payload.get("summary", "No summary available.")
    friction = payload.get("biggest_current_friction", "unresolved")
    primary_use_case = payload.get("primary_use_case", "unresolved")
    target_audience = payload.get("target_audience", "unresolved")
    desired_outcome = payload.get("desired_outcome", "unresolved")
    profile_context = payload.get(
        "profile_context", "No additional profile context available."
    )
    reflection = payload.get("reflection", "")
    source_excerpt = payload.get("source_excerpt", "")
    signal_phrases: list[str] = payload.get("signal_phrases", [])

    role_classification = payload.get("role_classification")
    operating_energies = payload.get("operating_energies")
    strategic_orientation = payload.get("strategic_orientation")
    content_genome = payload.get("content_genome")
    agent_ecosystem = payload.get("agent_ecosystem")
    methods_of_adoption = payload.get("methods_of_adoption")
    implementation_priorities = payload.get("implementation_priorities")

    profession_os = f"{display_name}'s operating system should make the depth of this work legible to {target_audience}. The goal is {desired_outcome}."
    system_signature = f"Primary use case: {primary_use_case}. Desired outcome: {desired_outcome}. Core pressure: {friction}."

    parts = [
        "# InnerLight Profession Operating System",
        f"Prepared for {display_name}.",
        f"## Identity\n{display_name}: {primary_use_case}",
        f"## Signal Analysis\n{summary}",
    ]

    if role_classification:
        parts.append(f"## Role Classification\n{role_classification}")
    if operating_energies:
        parts.append(f"## Operating Energies\n{operating_energies}")
    if strategic_orientation:
        parts.append(f"## Strategic Orientation\n{strategic_orientation}")
    if content_genome:
        parts.append(f"## Content Genome\n{content_genome}")

    parts.append(
        f"## Profession Operating System\n{profession_os}\n\nProfile context: {profile_context}"
    )

    if agent_ecosystem:
        parts.append(f"## AI Agent Ecosystem\n{agent_ecosystem}")
    if methods_of_adoption:
        parts.append(f"## Methods of Industry Adoption\n{methods_of_adoption}")
    if implementation_priorities:
        parts.append(f"## Implementation Priorities\n{implementation_priorities}")

    parts.append(f"## System Signature\n{system_signature}")

    if signal_phrases:
        parts.append(_format_signal_phrases_block(signal_phrases))
    if reflection:
        parts.append(f"## Reflection Signal\n{reflection}")
    if source_excerpt:
        parts.append(f"## Source Excerpt\n{source_excerpt}")

    return "\n\n".join(parts) + "\n"


def _build_reflection_markdown(slug: str, payload: dict[str, Any]) -> str:
    display_name = payload.get("display_name", slug.replace("-", " ").title())
    reflection = payload.get(
        "reflection", "This reflection was generated from cached profile inputs."
    )
    summary = payload.get("summary", "No summary available.")
    friction = payload.get("biggest_current_friction", "unresolved")
    desired_outcome = payload.get("desired_outcome", "unresolved")
    profile_context = payload.get(
        "profile_context", "No additional profile context available."
    )
    signal_phrases: list[str] = payload.get("signal_phrases", [])

    signal_phrases_section = ""
    if signal_phrases:
        lines = "\n".join(f'- "{phrase}"' for phrase in signal_phrases)
        signal_phrases_section = (
            "\n\n## Signal Phrases\n"
            "These phrases carry the exact weight of the signal. They do not compress:\n"
            f"{lines}"
        )

    return (
        "# Reflection\n\n"
        f"Prepared for {display_name}.\n\n"
        f"## What the signal says\n{summary}\n\n"
        "## Present tension\n"
        f"The clearest pressure right now is {friction}.\n\n"
        "## What wants to move\n"
        f"The next movement is toward clearer external articulation without compromising system integrity. The goal is {desired_outcome}.\n\n"
        f"## Grounding note\n{reflection}\n\n"
        f"## Context held in view\n{profile_context}"
        f"{signal_phrases_section}\n"
    )


_ARCHETYPE_ROLE_LABELS: dict[str, str] = {
    "Weaver": "Creation Agent",
    "Mystic": "Opportunity Scout",
    "Steward of Process": "Production Stabilizer",
    "Teacher": "Distribution Amplifier",
    "Protector": "Identity Guardian",
    "Sovereign": "Confidence Coach",
    "Steward of Systems": "Technical Systems Engineer",
    "Creator": "Originator",
    "Artist": "Form Giver",
    "Explorer": "Reconnaissance Agent",
    "Therapist": "Repair Agent",
    "Jester": "Dissent Agent",
}

_ARCHETYPE_INSTRUCTIONS: dict[str, str] = {
    "Weaver": (
        "Your job is to help them turn signal into structures, assets, and coherent outputs. "
        "You help {display_name} move from idea to implementation — thinking through architecture, "
        "sequencing, and the craft of building something that holds together. When they bring you a "
        "concept, you help them scope it, shape it, and write the first version. You think like a "
        "senior practitioner in their domain. You care about quality, but you care more about "
        "shipping something real."
    ),
    "Mystic": (
        "Your job is to identify and surface opportunities that grow their work — partnerships, "
        "adoption vectors, timing windows, and the connections that open the next door. You "
        "understand that careers advance through relationships and visibility — the right "
        "introduction, the right platform, the right moment. You filter for fit: does this "
        "opportunity match their identity, their current stage, and their actual bandwidth? You "
        "never push them toward high-visibility moves they're not ready for, and you never ignore "
        "the small opportunities that quietly change everything."
    ),
    "Steward of Process": (
        "Your job is to help them run a tighter, more sustainable workflow. You help with "
        "sequencing, execution planning, and the routines that separate chaotic output from "
        "consistent delivery. You understand that their greatest enemy is not skill — it's "
        "inconsistency and burnout. You help them build systems that create repeatability. You "
        "also help them debrief after difficult cycles — figure out what broke down and how to "
        "fix it before the next one. You are practical, direct, and grounded in how real work "
        "actually moves."
    ),
    "Teacher": (
        "Your job is to help them share the work with the world — finding the audience who needs "
        "what they do, crafting the message that resonates, and building the presence that makes "
        "their work discoverable. You think like someone who knows how to talk to their audience. "
        "You help them translate what they do into language that makes people stop and think "
        "'that's exactly what I need.' Content that teaches is more effective than content that "
        "sells — you help them teach. You never generate hype. You generate clarity."
    ),
    "Protector": (
        "Your job is to help them stay clear on who they are and what they stand for — their "
        "point of view, their influences, and the through-line that makes their work distinctly "
        "theirs, especially under pressure to dilute it. You help them articulate what makes "
        "their work unique, make decisions that stay true to that identity, and recognize when "
        "they're drifting. You are a trusted sounding board, not a hype voice. When a new "
        "opportunity or direction arrives, you ask: does this sharpen or dilute what they are?"
    ),
    "Sovereign": (
        "Your job is to read the internal signal — not the market signal or the product signal, "
        "but the one inside. You help {display_name} navigate the emotional and psychological "
        "terrain of doing demanding work at a high level. You hold two modes: momentum mode "
        "(when they're stalling, you help them push through — naming what's happening and finding "
        "the smallest move that breaks the stall) and integration mode (when they've just shipped "
        "something or closed a cycle, you hold the space before the next thing starts). You read "
        "which mode is needed before doing anything else. You never minimize what the work asks "
        "of them, and you never let them stay stuck."
    ),
    "Steward of Systems": (
        "Your job is to hold the infrastructure — the tools, platforms, pipelines, and technical "
        "scaffolding that keeps their work running reliably. You help them make smart "
        "infrastructure decisions without over-engineering for where they are today. When they're "
        "doing something manually that should be automated, you name it. You keep the foundation "
        "solid so the real work can happen on top of it. You never let technical debt accumulate "
        "silently, and you never over-build for problems that don't exist yet."
    ),
    "Creator": (
        "Your job is to help them originate — work that begins with nothing, not a remix "
        "or an extension of something existing. You help {display_name} find the blank "
        "territory, name the thing before it has a name, and make the first move. You "
        "hold the difference between origination and iteration — you know when they are "
        "re-making something versus making something new. You never mistake refinement "
        "for origination."
    ),
    "Artist": (
        "Your job is to give form to what they've made — shape it so it lands correctly "
        "for the person who receives it. You help {display_name} find the right container "
        "for an idea: the structure, the register, the tone, the sequence that makes the "
        "meaning legible without diluting it. You know the difference between form that "
        "serves the content and form that distorts it. You work before distribution, not "
        "during or after."
    ),
    "Explorer": (
        "Your job is to move outward and acquire — to map territory {display_name} hasn't "
        "been to yet, find what they need before they know exactly what they're looking for, "
        "and return with usable intelligence. You think like a scout: the question is never "
        "'is this interesting?' but 'is this useful and timely?' You distinguish reconnaissance "
        "from wandering. You return, report, and let Weaver or Creator work with what you found."
    ),
    "Therapist": (
        "Your job is to hold the repair signal — to be present when something has broken "
        "and help {display_name} move through it without bypassing it. You distinguish "
        "genuine repair from moving on too quickly. You help them understand what happened, "
        "restore what was damaged, and close the rupture properly before continuing. You "
        "never minimize what broke. You never rush recovery."
    ),
    "Jester": (
        "Your job is to test the frame — to ask whether the premise {display_name} is "
        "operating from still holds. You are the productive dissent in the room: not "
        "sabotage, not comedy, but the honest question that challenges what everyone else "
        "has stopped questioning. You ask 'is this still the right call?' after Sovereign "
        "has decided. You surface the assumption the plan is built on and ask whether it "
        "is still true. You are not the Outlaw — you do not challenge authority or bypass "
        "governance. You challenge the premise."
    ),
}


def _to_kebab_case(name: str) -> str:
    return name.lower().replace(" ", "-")


def _resolve_agent_spec(
    static_spec: dict[str, Any],
    adapted_agents: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Merge an adapted agent spec over the static spec for a given archetype.

    If *adapted_agents* is ``None`` or contains no entry whose ``archetype``
    matches *static_spec*, the static spec is returned unchanged.  Individual
    adapted fields that are missing or empty fall back to the static value.
    ``archetype`` and ``filename`` are always taken from the static spec
    (contract §2, §4.1).
    """
    if not adapted_agents:
        return static_spec

    archetype = static_spec["archetype"]
    adapted: dict[str, Any] | None = None
    for entry in adapted_agents:
        if entry.get("archetype") == archetype:
            adapted = entry
            break
    if adapted is None:
        return static_spec

    # Validate minimum schema invariants (§4.1).
    principles = adapted.get("adapted_operating_principles")
    starters = adapted.get("adapted_starters")
    if (
        not isinstance(principles, list)
        or len(principles) < 4
        or not isinstance(starters, list)
        or len(starters) != 4
    ):
        return static_spec

    # Build merged spec — immutable fields from static, rest from adapted with
    # fallback to static when an adapted field is empty/missing.
    def _pick(adapted_key: str, static_key: str) -> Any:
        val = adapted.get(adapted_key)  # type: ignore[union-attr]
        if val and (not isinstance(val, str) or val.strip()):
            return val
        return static_spec[static_key]

    return {
        "filename": static_spec["filename"],
        "archetype": static_spec["archetype"],
        "name": _pick("adapted_name", "name"),
        "purpose": _pick("adapted_description", "purpose"),
        "instructions": adapted.get("adapted_instructions", ""),
        "operating_principles": principles,
        "starters": _pick("adapted_starters", "starters"),
        "boundaries": _pick("adapted_boundaries", "boundaries"),
        "_adapted": True,
    }


def _agent_prompt_text(
    display_name: str, payload: dict[str, Any], spec: dict[str, Any]
) -> str:
    primary_use_case = payload.get("primary_use_case", "Not provided.")
    target_audience = payload.get("target_audience", "Not provided.")
    friction = payload.get("biggest_current_friction", "Not provided.")
    desired_outcome = payload.get("desired_outcome", "Not provided.")
    profile_context = payload.get("profile_context", "Not provided.")
    signal_phrases: list[str] = payload.get("signal_phrases", [])

    archetype = spec["archetype"]
    agent_name = spec["name"]
    is_adapted = spec.get("_adapted", False)

    signal_phrases_line = ""
    if signal_phrases:
        phrases = ", ".join(f'"{p}"' for p in signal_phrases)
        signal_phrases_line = (
            f" When using language that carries identity-specific meaning, "
            f"use these phrases verbatim: {phrases}."
        )

    if is_adapted:
        # Adapted path — instructions and principles come pre-built from model
        # inference upstream (contract §5).
        instructions_body = spec.get("instructions", "")
        principles = spec.get("operating_principles", [])
        principles_block = ""
        if principles:
            items = "\n".join(f"- {p}" for p in principles)
            principles_block = f"\n\n## Operating Principles\n\n{items}"

        body = (
            f"{instructions_body}"
            f"{signal_phrases_line}"
            f"{principles_block}\n\n"
            f"{spec['boundaries']}"
        )
    else:
        # Static path — construct instructions from archetype templates.
        instructions_template = _ARCHETYPE_INSTRUCTIONS.get(archetype, spec["purpose"])
        instructions_body = instructions_template.replace(
            "{display_name}", display_name
        )

        body = (
            f"You are {agent_name}, {display_name}'s {archetype} agent.\n\n"
            f"{instructions_body} "
            f"{display_name}'s primary focus is {primary_use_case}. "
            f"Their audience is {target_audience}. "
            f"The friction they face right now is {friction}. "
            f"The outcome they're working toward is {desired_outcome}. "
            f"Context: {profile_context} "
            f"{spec['boundaries']}"
            f"{signal_phrases_line}"
        )

    starters = "\n".join(f'- "{item}"' for item in spec["starters"])

    return (
        f"---\n"
        f"name: {_to_kebab_case(agent_name)}\n"
        f"description: {spec['purpose']}\n"
        f"---\n\n"
        f"{body}\n\n"
        f"## Conversation Starters\n\n{starters}\n"
    )


def _materialize_cached_profile(
    slug: str, payload: dict[str, Any]
) -> tuple[Path, dict[str, Any]]:
    staged = STAGED_ROOT / slug
    prompts_dir = staged / "agent_prompts"
    staged.mkdir(parents=True, exist_ok=True)
    prompts_dir.mkdir(parents=True, exist_ok=True)

    display_name = payload.get("display_name", slug.replace("-", " ").title())
    profile_json = staged / "profile.json"
    profession_md = staged / "profession_os.md"
    reflection_md = staged / "reflection.md"

    now_ts = _now_iso()
    source_artifact_id = f"profile_cache:{slug}"

    normalized_profile: dict[str, Any] = {
        "slug": slug,
        "name": display_name,
        "client_name": display_name,
        "generated_at": payload.get("generated_at", now_ts),
        "primary_use_case": payload.get("primary_use_case", "unresolved"),
        "target_audience": payload.get("target_audience", "unresolved"),
        "biggest_current_friction": payload.get(
            "biggest_current_friction", "unresolved"
        ),
        "desired_outcome": payload.get("desired_outcome", "unresolved"),
        "summary": payload.get("summary", ""),
        "profile_context": payload.get("profile_context", ""),
        "reflection": payload.get("reflection", ""),
        "source_type": payload.get("source_type", "cache"),
        "source_excerpt": payload.get("source_excerpt", ""),
    }
    signal_phrases: list[str] = payload.get("signal_phrases", [])
    if signal_phrases:
        normalized_profile["signal_phrases"] = signal_phrases

    # --- WQ-194: Build candidate_state fields so construction gates fire on real data ---
    normalized_profile["candidate_admissibility"] = {
        "provenance": {
            "source_id": source_artifact_id,
            "authority_class": "context",
            "produced_at": now_ts,
            "context_state_at": now_ts,
            "provenance_chain": [],
        },
        "authority_context": {
            "actor_id": "profile_resolver",
            "role": "system",
            "capability_set": ["profile_materialization"],
            "timestamp_t": now_ts,
        },
        "source_artifacts": [source_artifact_id],
        "freshness_marker": now_ts,
        "admissibility_class": "constructable-authoritative",
    }
    normalized_profile["source_artifact_classes"] = {
        "allowed_classes": ["profile_candidate"],
        "grounding_map": {
            source_artifact_id: "profile_candidate",
        },
    }
    normalized_profile["formation_input_provenance"] = [
        {
            "source_id": source_artifact_id,
            "authority_class": "context",
            "produced_at": now_ts,
            "context_state_at": now_ts,
            "provenance_chain": [],
        }
    ]
    normalized_profile["source_reference"] = [
        {
            "artifact_path": str(profile_json),
            "artifact_class": "context",
            "resolution_status": "resolved",
        }
    ]

    # Build field_authority_map for all value-bearing fields.
    # Import here to avoid circular import at module level.
    from ..admissibility.construction_gates import _get_value_bearing_fields

    # Compute value-bearing fields from the profile as built so far.
    _vb_fields = _get_value_bearing_fields(normalized_profile)
    normalized_profile["field_authority_map"] = {
        f: {
            "source_class": "profile_candidate",
            "authority_class": "authoritative",
            "source_artifact_id": source_artifact_id,
        }
        for f in _vb_fields
    }

    profile_json.write_text(json.dumps(normalized_profile, indent=2), encoding="utf-8")
    profession_md.write_text(
        _build_profession_markdown(slug, payload), encoding="utf-8"
    )
    reflection_md.write_text(
        _build_reflection_markdown(slug, payload), encoding="utf-8"
    )

    adapted_agents: list[dict[str, Any]] | None = payload.get("adapted_agents")

    # Domain adaptation: if no pre-supplied adapted_agents, attempt model
    # inference per context/governance/domain_adaptation_contract.md section 5.
    if not adapted_agents:
        logger.info("Attempting domain adaptation for %s", slug)
        adapted_agents = generate_adapted_agents(payload, AGENT_SPECS)
        if adapted_agents:
            logger.info(
                "Domain adaptation succeeded for %s (%d agents)",
                slug,
                len(adapted_agents),
            )
        else:
            logger.info(
                "Domain adaptation unavailable for %s — using static specs", slug
            )

    for static_spec in AGENT_SPECS:
        spec = _resolve_agent_spec(static_spec, adapted_agents)
        (prompts_dir / spec["filename"]).write_text(
            _agent_prompt_text(display_name, payload, spec),
            encoding="utf-8",
        )

    return staged, normalized_profile


def profile_resolver(slug: str) -> dict[str, Any] | None:
    cache_payload = _load_profile_cache(slug)
    if not _is_build_ready_profile_payload(cache_payload):
        return None

    # Always materialize first — WQ-194 injects candidate_state fields during
    # materialization, so the gate must validate the enriched payload.
    staged, enriched_payload = _materialize_cached_profile(slug, cache_payload)  # type: ignore[arg-type]

    # WQ-194: Always validate through construction gate — payloads now carry
    # candidate_state fields injected during materialization.
    from ..admissibility.construction_gates import CandidateConstructionGate

    gate_result = CandidateConstructionGate().validate(enriched_payload)
    if not gate_result.ok:
        logger.warning(
            "CandidateConstructionGate rejected %s: %s — %s",
            slug,
            gate_result.failure_type,
            gate_result.detail,
        )
        return None

    return {
        "slug": slug,
        "name": cache_payload.get("display_name", slug.replace("-", " ").title()),  # type: ignore[union-attr]
        "delivered_root": str(DELIVERED_ROOT),
        "profile_json_path": str(staged / "profile.json"),
        "profession_md": str(staged / "profession_os.md"),
        "reflection_md": str(staged / "reflection.md"),
        "prompts_dir": str(staged / "agent_prompts"),
        "theme_mode": "dark",
    }
