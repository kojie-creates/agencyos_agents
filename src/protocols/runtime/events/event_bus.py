from __future__ import annotations

import json
from datetime import datetime, timezone
from queue import Empty, Full, Queue
from typing import Any, Callable


class EventBus:
    """In-memory pub/sub. Bounded queue per subscriber. Drop oldest on overflow."""

    def __init__(self, max_queue_size: int = 1000) -> None:
        self._subscribers: list[Queue] = []
        self._max_queue_size = max_queue_size

    def subscribe(self) -> Queue:
        q: Queue = Queue(maxsize=self._max_queue_size)
        self._subscribers.append(q)
        return q

    def unsubscribe(self, queue: Queue) -> None:
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    def publish(self, event: str, data: dict[str, Any]) -> None:
        msg = json.dumps({
            "event": event,
            "data": data,
            "ts": datetime.now(timezone.utc).isoformat(),
        })
        dead: list[Queue] = []
        for q in self._subscribers:
            try:
                q.put_nowait(msg)
            except Full:
                # Slow consumer — drain oldest, then put
                try:
                    q.get_nowait()
                    q.put_nowait(msg)
                except (Full, Empty):
                    pass
            except ValueError:
                dead.append(q)
        for q in dead:
            self.unsubscribe(q)
