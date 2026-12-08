"""Tests for tools.ticketing.events — subscribe, emit, clear."""
from __future__ import annotations

import logging

import pytest

from tools.ticketing.events import clear, emit, subscribe


@pytest.fixture(autouse=True)
def _clear_before_each():
    clear()


class TestSubscribeAndEmit:
    def test_subscribe_and_emit_calls_handler(self):
        calls = []
        subscribe("test_event", lambda x: calls.append(x))
        emit("test_event", "hello")
        assert calls == ["hello"]

    def test_multiple_handlers_called_in_order(self):
        calls = []
        subscribe("test_event", lambda: calls.append(1))
        subscribe("test_event", lambda: calls.append(2))
        emit("test_event")
        assert calls == [1, 2]

    def test_emit_no_handlers_does_nothing(self):
        emit("nonexistent", "data")  # should not raise

    def test_different_events_independent(self):
        calls = []
        subscribe("a", lambda: calls.append("a"))
        subscribe("b", lambda: calls.append("b"))
        emit("a")
        assert calls == ["a"]

    def test_handler_exception_does_not_block_others(self):
        calls = []

        def failing():
            raise ValueError("boom")

        def succeeding():
            calls.append("ok")

        subscribe("test", failing)
        subscribe("test", succeeding)
        emit("test")
        assert calls == ["ok"]

    def test_handler_exception_logged(self, caplog):
        def failing():
            raise RuntimeError("handler failed")

        subscribe("test", failing)
        with caplog.at_level(logging.ERROR):
            emit("test")
        assert "handler failed" in caplog.text
        assert "Event handler" in caplog.text


class TestClear:
    def test_clear_removes_all_handlers(self):
        calls = []
        subscribe("test", lambda: calls.append(1))
        clear()
        emit("test")
        assert calls == []

    def test_clear_then_subscribe_works(self):
        clear()
        calls = []
        subscribe("test", lambda: calls.append(1))
        emit("test")
        assert calls == [1]

    def test_clear_idempotent(self):
        clear()
        clear()  # should not raise
