from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger("blackbox.events")


class EventHub:
    """Fan-out of live lecture events to connected desktop clients."""

    def __init__(self) -> None:
        self._clients: dict[WebSocket, str | None] = {}
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket, lecture_id: str | None = None) -> None:
        await ws.accept()
        async with self._lock:
            self._clients[ws] = lecture_id

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.pop(ws, None)

    async def broadcast(self, event: dict[str, Any]) -> None:
        lecture_id = event.get("lecture_id")
        async with self._lock:
            targets = list(self._clients.items())
        dead: list[WebSocket] = []
        for ws, wanted in targets:
            if wanted and lecture_id and wanted != lecture_id:
                continue
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._clients.pop(ws, None)
