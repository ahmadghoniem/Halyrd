"""WebSocket endpoint bridging the in-process event hub to clients."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(prefix="/ws")


def _json_safe(payload: dict[str, Any]) -> dict[str, Any]:
    """Convert datetime objects to ISO strings for JSON serialization."""
    out: dict[str, Any] = {}
    for k, v in payload.items():
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


@router.websocket("/agents/current")
async def agent_websocket(websocket: WebSocket) -> None:
    await websocket.accept()

    hub = websocket.app.state.events
    queue: list[dict[str, Any]] = []

    def on_event(payload: dict[str, Any]) -> None:
        queue.append(payload)

    subscriptions = ["snapshot", "trade", "journal_entry", "risk_veto", "status_change"]
    for event_type in subscriptions:
        hub.subscribe(event_type, on_event)

    try:
        while True:
            # Drain queue.
            while queue:
                payload = queue.pop(0)
                await websocket.send_json(_json_safe(payload))
            # Tiny sleep to keep the loop async-friendly.
            await asyncio.sleep(0.05)
    except WebSocketDisconnect:
        pass
    finally:
        for event_type in subscriptions:
            hub.unsubscribe(event_type, on_event)
