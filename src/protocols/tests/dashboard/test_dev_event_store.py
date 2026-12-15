"""Focused unit tests for dashboard.dev_event_store -- WQ-UNI-3504."""
from __future__ import annotations

import threading

import pytest

from dashboard import dev_event_store


@pytest.fixture(autouse=True)
def _reset_store():
    dev_event_store.reset()
    yield
    dev_event_store.reset()


def test_store_creates_empty_list_for_new_category():
    out = dev_event_store.store("decisions")
    assert out == []


def test_store_returns_same_list_object_on_repeat_call():
    a = dev_event_store.store("appeals")
    b = dev_event_store.store("appeals")
    assert a is b


# WQ-UNI-3558 REQ-3558-002: append stamps data_provenance="demo_trigger".
def _stamped(event: dict) -> dict:
    return {**event, "data_provenance": "demo_trigger"}


def test_append_adds_event_under_lock():
    dev_event_store.append("waves", {"id": 1})
    dev_event_store.append("waves", {"id": 2})
    assert dev_event_store.store("waves") == [_stamped({"id": 1}), _stamped({"id": 2})]


def test_append_creates_category_if_absent():
    dev_event_store.append("new_cat", {"x": True})
    snap = dev_event_store.snapshot()
    assert snap == {"new_cat": [_stamped({"x": True})]}


def test_snapshot_returns_independent_lists():
    dev_event_store.append("a", {"i": 1})
    snap = dev_event_store.snapshot()
    snap["a"].append({"injected": True})
    assert dev_event_store.store("a") == [_stamped({"i": 1})]


def test_snapshot_includes_all_categories():
    dev_event_store.append("c1", {"v": 1})
    dev_event_store.append("c2", {"v": 2})
    snap = dev_event_store.snapshot()
    assert set(snap.keys()) == {"c1", "c2"}


def test_reset_clears_all_categories():
    dev_event_store.append("x", {"v": 1})
    dev_event_store.reset()
    assert dev_event_store.snapshot() == {}


def test_concurrent_appends_do_not_lose_events():
    n_threads = 8
    per_thread = 250

    def worker(tid: int) -> None:
        for i in range(per_thread):
            dev_event_store.append("concurrent", {"tid": tid, "i": i})

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    events = dev_event_store.store("concurrent")
    assert len(events) == n_threads * per_thread


def test_categories_are_isolated():
    dev_event_store.append("a", {"v": 1})
    dev_event_store.append("b", {"v": 2})
    assert dev_event_store.store("a") == [_stamped({"v": 1})]
    assert dev_event_store.store("b") == [_stamped({"v": 2})]


def test_append_does_not_mutate_caller_event():
    original = {"v": 1}
    dev_event_store.append("a", original)
    assert original == {"v": 1}
