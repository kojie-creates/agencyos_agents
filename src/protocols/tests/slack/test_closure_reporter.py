"""Tests for tools.slack.closure_reporter."""
from __future__ import annotations

import logging
import os
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from tools.slack.closure_reporter import (
    _on_ticket_blocked_terminal,
    _on_ticket_closed,
    _post_to_slack,
    format_blocked_message,
    format_closure_message,
    json_dumps,
    register,
)


# -- fake bus ---------------------------------------------------------------

class FakeBus:
    """Minimal event bus that records subscriptions and can emit."""

    def __init__(self):
        self.handlers: dict[str, list] = {}

    def subscribe(self, event_name: str, handler) -> None:
        self.handlers.setdefault(event_name, []).append(handler)

    def emit(self, event_name: str, *args, **kwargs) -> None:
        for handler in self.handlers.get(event_name, []):
            handler(*args, **kwargs)


# -- fixtures ---------------------------------------------------------------

WQ_ID = "WQ-PIPE-05"
VERDICT = "passed"
REASON = "preflight_check_failed"


@pytest.fixture(autouse=True)
def clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure env vars are clean before each test."""
    monkeypatch.delenv("OBEXGATE_SLACK_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("OBEXGATE_SLACK_CHANNEL_ID", raising=False)


# -- register() tests -------------------------------------------------------

def test_register_with_env_subscribes_to_both_events(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OBEXGATE_SLACK_WEBHOOK_URL", "https://hooks.slack.com/foo")
    bus = FakeBus()
    register(bus)
    assert "ticket_closed" in bus.handlers
    assert "ticket_blocked_terminal" in bus.handlers
    assert len(bus.handlers["ticket_closed"]) == 1
    assert len(bus.handlers["ticket_blocked_terminal"]) == 1


def test_register_without_env_does_not_subscribe(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)
    bus = FakeBus()
    register(bus)
    assert bus.handlers == {}
    assert "OBEXGATE_SLACK_WEBHOOK_URL not set" in caplog.text


# -- format_closure_message() tests ------------------------------------------

def test_format_closure_message_no_channel() -> None:
    result = format_closure_message(WQ_ID, VERDICT)
    assert result == {"text": f"Ticket *{WQ_ID}* closed. Verdict: {VERDICT}"}


def test_format_closure_message_with_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OBEXGATE_SLACK_CHANNEL_ID", "C12345")
    result = format_closure_message(WQ_ID, VERDICT)
    assert result == {
        "text": f"Ticket *{WQ_ID}* closed. Verdict: {VERDICT}",
        "channel": "C12345",
    }


# -- format_blocked_message() tests ------------------------------------------

def test_format_blocked_message_no_channel() -> None:
    result = format_blocked_message(WQ_ID, REASON)
    assert result == {"text": f"Ticket *{WQ_ID}* blocked. Reason: {REASON}"}


def test_format_blocked_message_with_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OBEXGATE_SLACK_CHANNEL_ID", "C12345")
    result = format_blocked_message(WQ_ID, REASON)
    assert result == {
        "text": f"Ticket *{WQ_ID}* blocked. Reason: {REASON}",
        "channel": "C12345",
    }


# -- handler integration tests (mock the seam) --------------------------------

def test_ticket_closed_triggers_post_to_slack(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OBEXGATE_SLACK_WEBHOOK_URL", "https://hooks.slack.com/foo")
    bus = FakeBus()
    register(bus)

    with patch("tools.slack.closure_reporter._post_to_slack") as mock_post:
        bus.emit("ticket_closed", WQ_ID, VERDICT)

    mock_post.assert_called_once_with(
        {"text": f"Ticket *{WQ_ID}* closed. Verdict: {VERDICT}"}
    )


def test_ticket_blocked_terminal_triggers_post_to_slack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OBEXGATE_SLACK_WEBHOOK_URL", "https://hooks.slack.com/foo")
    bus = FakeBus()
    register(bus)

    with patch("tools.slack.closure_reporter._post_to_slack") as mock_post:
        bus.emit("ticket_blocked_terminal", WQ_ID, REASON)

    mock_post.assert_called_once_with(
        {"text": f"Ticket *{WQ_ID}* blocked. Reason: {REASON}"}
    )


def test_no_post_when_env_missing() -> None:
    bus = FakeBus()
    register(bus)

    with patch("tools.slack.closure_reporter._post_to_slack") as mock_post:
        bus.emit("ticket_closed", WQ_ID, VERDICT)
        bus.emit("ticket_blocked_terminal", WQ_ID, REASON)

    mock_post.assert_not_called()


# -- handler unit tests (direct call) -----------------------------------------

def test_on_ticket_closed_calls_post_with_formatted_body() -> None:
    with patch("tools.slack.closure_reporter._post_to_slack") as mock_post:
        _on_ticket_closed(WQ_ID, VERDICT)

    mock_post.assert_called_once_with(
        {"text": f"Ticket *{WQ_ID}* closed. Verdict: {VERDICT}"}
    )


def test_on_ticket_blocked_terminal_calls_post_with_formatted_body() -> None:
    with patch("tools.slack.closure_reporter._post_to_slack") as mock_post:
        _on_ticket_blocked_terminal(WQ_ID, REASON)

    mock_post.assert_called_once_with(
        {"text": f"Ticket *{WQ_ID}* blocked. Reason: {REASON}"}
    )


# -- _post_to_slack real HTTP path (mocked at network layer) -------------------

def test_post_to_slack_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """_post_to_slack with mocked urlopen covers the happy path."""
    monkeypatch.setenv("OBEXGATE_SLACK_WEBHOOK_URL", "https://hooks.slack.com/foo")

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_urlopen.return_value = MagicMock(status=200)
        _post_to_slack({"text": "hello"})


def test_post_to_slack_urlopen_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """_post_to_slack with urlopen raising URLError covers except path."""
    monkeypatch.setenv("OBEXGATE_SLACK_WEBHOOK_URL", "https://hooks.slack.com/foo")

    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("boom")):
        _post_to_slack({"text": "hello"})


# -- json_dumps ---------------------------------------------------------------

def test_json_dumps_returns_valid_json() -> None:
    result = json_dumps({"a": 1, "b": "two"})
    assert result == '{"a": 1, "b": "two"}'
