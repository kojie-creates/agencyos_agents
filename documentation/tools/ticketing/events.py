"""In-process event bus for the Continuous Lifecycle Runner.

Exposes three public functions:
    subscribe(event_name, handler) — register a handler for a named event
    emit(event_name, *args, **kwargs) — fire an event to all registered handlers
    clear() — remove all handlers (testing / teardown)

Seam contract (architect review, locked):
    events.subscribe(event_name: str, handler: Callable) -> None

Consumed by:
    WQ-PIPE-05 — attaches as subscriber for Slack output.
    runner.py  — calls emit() for ticket_closed, ticket_blocked_terminal.
"""
from __future__ import annotations

import logging
from typing import Any, Callable

_handler_table: dict[str, list[Callable[..., Any]]] = {}


def subscribe(event_name: str, handler: Callable[..., Any]) -> None:
    """Register *handler* to be called when *event_name* is emitted.

    Multiple handlers may be registered for the same event. Handlers are
    called in registration order. If the same handler is registered twice
    it will fire twice.
    """
    if event_name not in _handler_table:
        _handler_table[event_name] = []
    _handler_table[event_name].append(handler)


def emit(event_name: str, *args: Any, **kwargs: Any) -> None:
    """Fire *event_name*, calling every registered handler with *args*/*kwargs*.

    Exceptions raised by a handler are logged but do not prevent other
    handlers from running.
    """
    for handler in _handler_table.get(event_name, []):
        try:
            handler(*args, **kwargs)
        except Exception:
            logging.exception(
                "Event handler %s raised for event %s", handler, event_name
            )


def clear() -> None:
    """Remove all registered event handlers (idempotent)."""
    _handler_table.clear()
