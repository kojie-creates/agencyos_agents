"""
Domain adaptation for client agent prompts.

Calls model inference at build time to produce domain-specific agent surfaces
from the static AGENT_SPECS, per context/governance/domain_adaptation_contract.md.

Fallback: if the API key is missing, the SDK is unavailable, or inference fails,
returns None so the caller falls back to static specs (contract section 7).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Load .env if ANTHROPIC_API_KEY not already in environment.
if not os.environ.get("ANTHROPIC_API_KEY"):
    _runtime_root = Path(__file__).resolve().parents[2]
    for _env_path in [_runtime_root / ".env", _runtime_root / "server" / ".env"]:
        if _env_path.is_file():
            for _line in _env_path.read_text(encoding="utf-8").splitlines():
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    _key, _, _val = _line.partition("=")
                    _key, _val = _key.strip(), _val.strip()
                    if _key and _key not in os.environ:
                        os.environ[_key] = _val
            break

# ---------------------------------------------------------------------------
# Adaptation prompt
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a domain adaptation engine for InnerLight client agent prompts.

You will receive:
1. A client profile payload (who they are, what they do, their friction, audience, etc.)
2. A list of 12 static agent specs (archetype templates)

Your job: produce 12 domain-adapted agent specs where names, descriptions,
instructions, operating principles, and conversation starters are grounded in
the client's actual profession, domain, and working context.

Rules:
- archetype and filename fields are IMMUTABLE — copy them exactly from the input
- adapted_name must reference the client's domain (not the generic archetype label)
- adapted_description must be one line, mention the client by name and their specific work
- adapted_instructions must open with "You are {adapted_name}, {display_name}'s {Archetype} agent for {domain}."
  and contain a "Think like a..." framing specific to the client's profession
- adapted_instructions must weave in profile context naturally, NOT dump it as a list
- adapted_operating_principles must be 4-5 items grounded in the client's actual challenges
- adapted_starters must be exactly 4 items referencing real scenarios from the profile
- adapted_boundaries must name what this agent does NOT do and which peer agent handles it
- Do NOT invent facts not present in the profile payload
- Do NOT produce generic archetype advice — every field must be domain-specific

Return ONLY a JSON array of 12 objects. No markdown fencing, no commentary."""

_USER_TEMPLATE = """\
## Client Profile

display_name: {display_name}
primary_use_case: {primary_use_case}
target_audience: {target_audience}
biggest_current_friction: {biggest_current_friction}
desired_outcome: {desired_outcome}
profile_context: {profile_context}
reflection: {reflection}

## Static Agent Specs (seed)

{agent_specs_json}

## Required Output Schema (per agent)

{{
  "archetype": "<unchanged from input>",
  "filename": "<unchanged from input>",
  "adapted_name": "<domain-specific name>",
  "adapted_description": "<one-line, mentions client and their work>",
  "adapted_instructions": "<multi-paragraph narrative body>",
  "adapted_operating_principles": ["<4-5 grounded principles>"],
  "adapted_starters": ["<exactly 4 scenario-based starters>"],
  "adapted_boundaries": "<contextual boundary naming peer agent>"
}}

Return a JSON array of 12 such objects. No other text."""


def _build_adaptation_messages(
    payload: dict[str, Any],
    agent_specs: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Build the messages list for the adaptation inference call."""
    specs_for_prompt = [
        {
            "archetype": s["archetype"],
            "filename": s["filename"],
            "name": s["name"],
            "purpose": s["purpose"],
            "boundaries": s["boundaries"],
            "starters": s["starters"],
        }
        for s in agent_specs
    ]

    user_content = _USER_TEMPLATE.format(
        display_name=payload.get("display_name", "Unknown"),
        primary_use_case=payload.get("primary_use_case", "Not provided."),
        target_audience=payload.get("target_audience", "Not provided."),
        biggest_current_friction=payload.get(
            "biggest_current_friction", "Not provided."
        ),
        desired_outcome=payload.get("desired_outcome", "Not provided."),
        profile_context=payload.get("profile_context", "Not provided."),
        reflection=payload.get("reflection", "Not provided."),
        agent_specs_json=json.dumps(specs_for_prompt, indent=2),
    )

    return [
        {"role": "user", "content": user_content},
    ]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

_REQUIRED_ADAPTED_KEYS = {
    "archetype",
    "filename",
    "adapted_name",
    "adapted_description",
    "adapted_instructions",
    "adapted_operating_principles",
    "adapted_starters",
    "adapted_boundaries",
}


_KEY_ALIASES: dict[str, str] = {
    "name": "adapted_name",
    "description": "adapted_description",
    "instructions": "adapted_instructions",
    "operating_principles": "adapted_operating_principles",
    "starters": "adapted_starters",
    "boundaries": "adapted_boundaries",
}


def _normalize_keys(spec: dict[str, Any]) -> dict[str, Any]:
    """Map common model shorthand keys to the adapted_* context form."""
    out = {}
    for k, v in spec.items():
        out[_KEY_ALIASES.get(k, k)] = v
    return out


def _validate_adapted_specs(
    specs: list[dict[str, Any]],
    agent_specs: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    """Validate adapted specs against contract section 4.1. Returns None on failure."""
    if not isinstance(specs, list) or len(specs) != 12:
        logger.warning(
            "Adaptation returned %s items, expected 12",
            len(specs) if isinstance(specs, list) else type(specs),
        )
        return None

    expected_archetypes = {s["archetype"] for s in agent_specs}
    seen_archetypes: set[str] = set()

    specs = [_normalize_keys(s) if isinstance(s, dict) else s for s in specs]

    for spec in specs:
        if not isinstance(spec, dict):
            logger.warning("Adapted spec is not a dict: %s", type(spec))
            return None

        missing = _REQUIRED_ADAPTED_KEYS - set(spec.keys())
        if missing:
            logger.warning("Adapted spec missing keys: %s", missing)
            return None

        archetype = spec.get("archetype")
        if archetype not in expected_archetypes:
            logger.warning("Unknown archetype in adapted spec: %s", archetype)
            return None
        seen_archetypes.add(archetype)

        principles = spec.get("adapted_operating_principles")
        if not isinstance(principles, list) or len(principles) < 4:
            logger.warning(
                "Archetype %s has %s principles (need >= 4)",
                archetype,
                len(principles) if isinstance(principles, list) else 0,
            )
            return None

        starters = spec.get("adapted_starters")
        if not isinstance(starters, list) or len(starters) != 4:
            logger.warning(
                "Archetype %s has %s starters (need 4)",
                archetype,
                len(starters) if isinstance(starters, list) else 0,
            )
            return None

    if seen_archetypes != expected_archetypes:
        logger.warning(
            "Archetype mismatch: expected %s, got %s",
            expected_archetypes,
            seen_archetypes,
        )
        return None

    return specs


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_adapted_agents(
    payload: dict[str, Any],
    agent_specs: list[dict[str, Any]],
    model: str = "claude-haiku-4-5-20251001",
    api_key: str | None = None,
) -> list[dict[str, Any]] | None:
    """Generate domain-adapted agent specs via Anthropic API.

    Parameters
    ----------
    payload : dict
        The adaptation payload.
    agent_specs : list[dict]
        Static agent spec list to adapt.
    model : str
        Model identifier. Defaults to ``"claude-haiku-4-5-20251001"``.
    api_key : str or None
        Anthropic API key. When None, falls back to the
        ``ANTHROPIC_API_KEY`` environment variable.

    Returns
    -------
    list[dict] or None
        Adapted agent specs, or None if adaptation cannot proceed.
        Caller should fall back to static specs when None is returned.
    """
    if api_key is None:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        logger.info("ANTHROPIC_API_KEY not set — skipping domain adaptation")
        return None

    try:
        import anthropic  # type: ignore[import-untyped]
    except ImportError:
        logger.warning("anthropic SDK not installed — skipping domain adaptation")
        return None

    messages = _build_adaptation_messages(payload, agent_specs)

    try:
        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model=model,
            max_tokens=8192,
            system=_SYSTEM_PROMPT,
            messages=messages,
        )

        raw_text = response.content[0].text.strip()

        # Strip markdown fencing if the model wrapped it
        if raw_text.startswith("```"):
            lines = raw_text.split("\n")
            # Remove first and last fence lines
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            raw_text = "\n".join(lines)

        adapted_specs = json.loads(raw_text)

    except json.JSONDecodeError as exc:
        logger.warning("Failed to parse adaptation response as JSON: %s", exc)
        return None
    except Exception as exc:
        logger.warning("Domain adaptation inference failed: %s", exc)
        return None

    return _validate_adapted_specs(adapted_specs, agent_specs)
