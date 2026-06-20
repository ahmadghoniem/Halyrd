"""In-process WebSocket pub/sub hub."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class EventHub:
    """Async pub/sub used internally; ws.py bridges this to WebSocket clients."""

    def __init__(self) -> None:
        self._subs: dict[str, list[Callable[[dict[str, Any]], None]]] = {}

    def subscribe(self, event_type: str, callback: Callable[[dict[str, Any]], None]) -> None:
        self._subs.setdefault(event_type, []).append(callback)

    def unsubscribe(self, event_type: str, callback: Callable[[dict[str, Any]], None]) -> None:
        subs = self._subs.get(event_type)
        if subs and callback in subs:
            subs.remove(callback)

    def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        for callback in self._subs.get(event_type, []):
            try:
                callback(payload)
            except Exception:
                # Hub never crashes a caller because of a bad subscriber.
                pass
