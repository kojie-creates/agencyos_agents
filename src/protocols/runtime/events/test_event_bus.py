from __future__ import annotations

import json
import time
from queue import Empty
from src.protocols.runtime.events.event_bus import EventBus


def test_publish_delivers_to_all_subscribers():
    bus = EventBus()
    q1 = bus.subscribe()
    q2 = bus.subscribe()

    bus.publish("test_event", {"key": "val"})

    msg1 = json.loads(q1.get(timeout=1))
    msg2 = json.loads(q2.get(timeout=1))
    assert msg1["event"] == "test_event"
    assert msg1["data"]["key"] == "val"
    assert msg2["event"] == "test_event"


def test_unsubscribe_removes_queue():
    bus = EventBus()
    q = bus.subscribe()
    bus.unsubscribe(q)
    bus.publish("evt", {})
    assert q.qsize() == 0


def test_slow_consumer_drops_oldest():
    bus = EventBus(max_queue_size=2)
    q = bus.subscribe()
    bus.publish("a", {"n": 1})
    bus.publish("b", {"n": 2})
    bus.publish("c", {"n": 3})  # should drop "a"
    # Drain
    msgs = []
    while True:
        try:
            msgs.append(json.loads(q.get_nowait())["data"]["n"])
        except Empty:
            break
    assert msgs == [2, 3]


def test_disconnected_queue_removed_on_publish():
    bus = EventBus()
    q = bus.subscribe()
    bus.unsubscribe(q)
    # Should not raise
    bus.publish("evt", {})
