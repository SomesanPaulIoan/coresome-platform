from __future__ import annotations

import queue
import threading
import uuid
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LifecycleSubscription:
    id: str
    user_id: str
    events: "queue.Queue[dict[str, Any]]"


class LifecycleHub:
    """Small in-process fan-out for committed commercial lifecycle changes.

    Events contain identifiers and state metadata only. Clients fetch the
    authoritative owner-scoped deployment payload after receiving one. Queues
    are bounded so a slow browser cannot grow memory or delay publishers.
    """

    def __init__(self, *, max_total: int = 24, max_per_user: int = 2) -> None:
        self.max_total = max(1, min(128, int(max_total)))
        self.max_per_user = max(1, min(8, int(max_per_user)))
        self._lock = threading.Lock()
        self._subscriptions: dict[str, LifecycleSubscription] = {}

    def subscribe(self, user_id: str) -> LifecycleSubscription | None:
        with self._lock:
            if len(self._subscriptions) >= self.max_total:
                return None
            user_count = sum(
                item.user_id == user_id
                for item in self._subscriptions.values()
            )
            if user_count >= self.max_per_user:
                return None
            subscription = LifecycleSubscription(
                id=uuid.uuid4().hex,
                user_id=str(user_id),
                events=queue.Queue(maxsize=128),
            )
            self._subscriptions[subscription.id] = subscription
            return subscription

    def unsubscribe(self, subscription: LifecycleSubscription) -> None:
        with self._lock:
            self._subscriptions.pop(subscription.id, None)

    def publish(self, user_id: str, payload: dict[str, Any]) -> None:
        item = {**payload, "event_id": int(payload.get("event_id") or 0)}
        with self._lock:
            targets = [
                subscription.events
                for subscription in self._subscriptions.values()
                if subscription.user_id == str(user_id)
            ]
        for events in targets:
            try:
                events.put_nowait(item)
            except queue.Full:
                try:
                    events.get_nowait()
                except queue.Empty:
                    pass
                try:
                    events.put_nowait(item)
                except queue.Full:
                    pass

    def connection_count(self) -> int:
        with self._lock:
            return len(self._subscriptions)
