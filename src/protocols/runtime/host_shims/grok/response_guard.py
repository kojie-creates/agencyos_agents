from __future__ import annotations

import re


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _is_startup_ack(text: str) -> bool:
    n = _normalize(text)
    if not n:
        return False

    exact = {
        "understood.",
        "understood",
        "understood. waiting for input.",
        "understood. waiting for your input.",
        "understood. remaining silent until next input.",
        "understood. silent until next input.",
        "waiting for input.",
        "waiting for your input.",
        "awaiting next input.",
        "awaiting next message.",
        "remaining silent until next input.",
        "silent until next input.",
        "ready.",
        "ready",
    }

    if n in exact:
        return True

    patterns = (
        r"^understood[.\s]*$",
        r"^understood[.\s]*waiting for (your )?input[.\s]*$",
        r"^understood[.\s]*remaining silent until next input[.\s]*$",
        r"^understood[.\s]*silent until next input[.\s]*$",
        r"^waiting for (your )?input[.\s]*$",
        r"^awaiting next (input|message)[.\s]*$",
        r"^remaining silent until next input[.\s]*$",
        r"^silent until next input[.\s]*$",
        r"^ready[.\s]*$",
    )

    return any(re.fullmatch(pattern, n) for pattern in patterns)


def _looks_like_command_payload(text: str) -> bool:
    stripped = (text or "").lstrip()
    if not stripped:
        return False

    command_markers = (
        "command:",
        "status:",
        "INNERLIGHT RUNTIME:",
        "INNERLIGHT RUNTIME —",
        "Available public commands:",
        "Available developer commands:",
    )
    return any(marker in stripped for marker in command_markers)


def _trim_after_terminal_status(text: str) -> str:
    """
    Preserve strict command output and cut any extra conversational bleed
    after terminal statuses like blocked/incomplete.

    Shell contract places status and value on a single line:
        status: blocked
        status: incomplete
    Parse the value from that line directly rather than reading the next line.
    """
    lines = (text or "").splitlines()
    kept: list[str] = []

    for line in lines:
        kept.append(line)
        stripped = line.strip().lower()
        if stripped.startswith("status:"):
            parts = stripped.split(":", 1)
            if len(parts) == 2 and parts[1].strip() in {"blocked", "incomplete"}:
                return "\n".join(kept).rstrip()

    return text.rstrip()


def finalize_assistant_output(
    output_text: str,
    *,
    suppress_startup_ack: bool = False,
) -> str:
    """
    Host-side egress guard.

    Responsibilities:
    - optionally swallow Grok startup acknowledgments
    - preserve valid command payloads
    - trim post-payload conversational bleed
    """

    if suppress_startup_ack and _is_startup_ack(output_text):
        return ""

    if _looks_like_command_payload(output_text):
        return _trim_after_terminal_status(output_text)

    return output_text.rstrip()
