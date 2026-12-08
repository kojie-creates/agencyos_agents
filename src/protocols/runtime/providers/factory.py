"""
Shared provider factory for InnerLight.

Consolidates duplicated import/handler wiring from server/main.py and
tools/mcp/server/main.py into a single factory.

Additive only — no existing code paths are removed.
"""

from __future__ import annotations

import threading
from typing import Callable


# ---------------------------------------------------------------------------
# Type alias
# ---------------------------------------------------------------------------

ConversationHandlerFn = Callable[[dict[str, str]], str]


# ---------------------------------------------------------------------------
# ProviderFactory
# ---------------------------------------------------------------------------


class ProviderFactory:
    """Creates conversation handler functions for supported AI providers.

    Each provider branch is wrapped in try/except ImportError and
    try/except Exception so callers can safely attempt wiring for
    any provider without crashing the process.
    """

    def create_handler(
        self,
        provider: str,
        api_key: str,
        model: str,
        *,
        append_to_history: Callable[[str, str, str], None],
        user_history: Callable[[str], list[dict]],
        tls: threading.local,
    ) -> tuple[ConversationHandlerFn | None, str | None]:
        """Create a conversation handler for the given provider.

        Parameters
        ----------
        provider : str
            Provider name (``"claude"`` or ``"gpt"``).
        api_key : str
            API key for the provider.
        model : str
            Model identifier string.
        append_to_history : Callable[[str, str, str], None]
            Callback to append a turn to the user's history.
        user_history : Callable[[str], list[dict]]
            Callback to retrieve bounded per-user history.
        tls : threading.local
            Thread-local storage providing ``current_user_id``.

        Returns
        -------
        tuple[ConversationHandlerFn | None, str | None]
            (handler, None) on success, (None, error_message) on failure.
        """
        if provider == "claude":
            return self._build_claude_handler(
                api_key,
                model,
                append_to_history=append_to_history,
                user_history=user_history,
                tls=tls,
            )
        elif provider == "gpt":
            return self._build_gpt_handler(
                api_key,
                model,
                append_to_history=append_to_history,
                user_history=user_history,
                tls=tls,
            )
        else:
            return None, f"unsupported_provider: {provider}"

    # ------------------------------------------------------------------
    # Claude branch
    # ------------------------------------------------------------------

    def _build_claude_handler(
        self,
        api_key: str,
        model: str,
        *,
        append_to_history: Callable[[str, str, str], None],
        user_history: Callable[[str], list[dict]],
        tls: threading.local,
    ) -> tuple[ConversationHandlerFn | None, str | None]:
        try:
            import anthropic  # type: ignore[import-untyped]
        except ImportError as _e:
            return None, f"claude: ImportError — {_e}"

        try:
            client = anthropic.Anthropic(api_key=api_key)

            def _handler(payload: dict[str, str]) -> str:
                system_ctx = payload.get("system_context") or ""
                user_input = payload.get("user_input") or ""
                user_id: str = getattr(tls, "current_user_id", None) or "default"

                # Append the incoming user turn to history before the API call.
                append_to_history(user_id, "user", user_input)

                # Build the messages list from bounded per-user history.
                messages = list(user_history(user_id))

                kwargs: dict = {
                    "model": model,
                    "max_tokens": 1024,
                    "messages": messages,
                }
                if system_ctx:
                    kwargs["system"] = system_ctx
                message = client.messages.create(**kwargs)
                response = message.content[0].text

                # Append assistant response to history.
                append_to_history(user_id, "assistant", response)
                return response

            return _handler, None
        except Exception as _e:
            return None, f"claude: {_e}"

    # ------------------------------------------------------------------
    # GPT branch
    # ------------------------------------------------------------------

    def _build_gpt_handler(
        self,
        api_key: str,
        model: str,
        *,
        append_to_history: Callable[[str, str, str], None],
        user_history: Callable[[str], list[dict]],
        tls: threading.local,
    ) -> tuple[ConversationHandlerFn | None, str | None]:
        try:
            import openai  # type: ignore[import-untyped]
        except ImportError as _e:
            return None, f"gpt: ImportError — {_e}"

        try:
            client = openai.OpenAI(api_key=api_key)

            def _handler(payload: dict[str, str]) -> str:
                system_ctx = payload.get("system_context") or ""
                user_input = payload.get("user_input") or ""
                user_id: str = getattr(tls, "current_user_id", None) or "default"

                # Append the incoming user turn to history before the API call.
                append_to_history(user_id, "user", user_input)

                # Build messages: optional system message, then bounded history.
                messages: list[dict[str, str]] = []
                if system_ctx:
                    messages.append({"role": "system", "content": system_ctx})
                messages.extend(user_history(user_id))

                completion = client.chat.completions.create(
                    model=model,
                    max_tokens=1024,
                    messages=messages,
                )
                response = completion.choices[0].message.content or ""

                # Append assistant response to history.
                append_to_history(user_id, "assistant", response)
                return response

            return _handler, None
        except Exception as _e:
            return None, f"gpt: {_e}"


# ---------------------------------------------------------------------------
# build_host_registry
# ---------------------------------------------------------------------------


def build_host_registry(
    factory: ProviderFactory,
    provider_configs: dict[str, tuple[str, str]],
    *,
    append_to_history: Callable[[str, str, str], None],
    user_history: Callable[[str], list[dict]],
    tls: threading.local,
) -> tuple[dict[str, ConversationHandlerFn], dict[str, str]]:
    """Build a host registry and wiring_errors dict from provider configs.

    Iterates ``provider_configs`` items where key = provider name and
    value = (api_key, model).  Skips configs with empty/None api_key
    (sets a wiring error with ``"{PROVIDER}_API_KEY not set"``).

    Parameters
    ----------
    factory : ProviderFactory
        Factory used to create per-provider handlers.
    provider_configs : dict[str, tuple[str, str]]
        Mapping of provider name to (api_key, model).
    append_to_history : Callable[[str, str, str], None]
        Forwarded to ``factory.create_handler``.
    user_history : Callable[[str], list[dict]]
        Forwarded to ``factory.create_handler``.
    tls : threading.local
        Forwarded to ``factory.create_handler``.

    Returns
    -------
    tuple[dict[str, ConversationHandlerFn], dict[str, str]]
        (host_registry, wiring_errors).
    """
    host_registry: dict[str, ConversationHandlerFn] = {}
    wiring_errors: dict[str, str] = {}

    for provider_name, (api_key, model) in provider_configs.items():
        if not api_key:
            wiring_errors[provider_name] = (
                f"{provider_name.upper()}_API_KEY not set"
            )
            continue

        handler, error = factory.create_handler(
            provider_name,
            api_key,
            model,
            append_to_history=append_to_history,
            user_history=user_history,
            tls=tls,
        )
        if handler is not None:
            host_registry[provider_name] = handler
        elif error is not None:
            wiring_errors[provider_name] = error

    return host_registry, wiring_errors
