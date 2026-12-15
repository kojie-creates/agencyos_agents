from __future__ import annotations

"""
Llama-side egress guard for InnerLight.

Responsibilities:
- preserve valid command payloads intact
- trim trailing whitespace from all output
- no startup-ack suppression (not required for Llama command surface)

Sovereign provider note:
  Llama is a local/self-hosted provider. This guard operates identically
  to other partial-tier providers — command output is preserved, conversational
  output is trimmed. No model-connection logic belongs here.
"""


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


def finalize_assistant_output(output_text: str) -> str:
    """
    Llama-side egress finalization.

    Preserves command payloads and trims trailing whitespace.
    """
    if _looks_like_command_payload(output_text):
        return _trim_after_terminal_status(output_text)
    return (output_text or "").rstrip()
