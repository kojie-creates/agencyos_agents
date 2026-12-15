"""Agent classification (WQ-DISCO-P1).

Turns a raw SDK-token match into a category + confidence, computed at scan time
from process_name + cmdline (BEFORE argv is hashed). Fixes the overcount where a
bare substring match flags shells/editors that merely *reference* an SDK name.

Categories:
  ai_client_app   — recognized AI desktop/client app (ChatGPT, Claude, Codex…)
  model_server    — local model server (ollama, LM Studio, vLLM…)
  agent_framework — process running a known agent framework (langchain, autogen…)
  sdk_service     — process that uses an LLM SDK but isn't one of the above
  incidental      — shell/editor that only references the token (low signal)
"""
from __future__ import annotations

# process_name (lowercased) -> (category, confidence)
_KNOWN_NAMES: dict[str, tuple[str, str]] = {
    "chatgpt.exe": ("ai_client_app", "high"),
    "claude.exe": ("ai_client_app", "high"),
    "codex.exe": ("ai_client_app", "high"),
    "cursor.exe": ("ai_client_app", "high"),
    "ollama.exe": ("model_server", "high"),
    "ollama": ("model_server", "high"),
    "lmstudio.exe": ("model_server", "high"),
    "vllm": ("model_server", "high"),
}

# Generic hosts that match SDK tokens only incidentally (path/arg references).
_INCIDENTAL_NAMES: frozenset[str] = frozenset({
    "cmd.exe", "powershell.exe", "pwsh.exe", "bash.exe", "sh.exe",
    "code.exe", "extension-host.exe",
})

# Agent-framework tokens looked for in the joined cmdline (lowercased).
_FRAMEWORK_TOKENS: tuple[str, ...] = ("langchain", "autogen", "crewai", "llama_index", "llamaindex")


def classify(process_name: str, cmdline: list[str], detected_sdks: tuple[str, ...]) -> tuple[str, str]:
    """Return (category, confidence). Order: known name → incidental host →
    framework-in-cmdline → generic sdk use."""
    name = (process_name or "").lower()

    if name in _KNOWN_NAMES:
        return _KNOWN_NAMES[name]

    if name in _INCIDENTAL_NAMES:
        return ("incidental", "low")

    joined = " ".join(cmdline).lower()
    if any(tok in joined for tok in _FRAMEWORK_TOKENS):
        return ("agent_framework", "medium")

    # Real SDK invocation (module run) vs incidental mention.
    if any(f"-m {sdk}" in joined or f"import {sdk}" in joined for sdk in detected_sdks):
        return ("sdk_service", "medium")

    return ("sdk_service", "low")
