from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..deps import _user_from_token

logger = logging.getLogger("blackbox.ws")
router = APIRouter(tags=["realtime"])


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str | None = None, lecture_id: str | None = None):
    rt = websocket.app.state.rt
    if not _user_from_token(rt, token):
        await websocket.accept()
        await websocket.close(code=4401)
        return
    await rt.events.connect(websocket, lecture_id)
    try:
        await websocket.send_json({"type": "hello", "message": "connected"})
        while True:
            text = await websocket.receive_text()
            if text == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WebSocket closed: %s", exc)
    finally:
        await rt.events.disconnect(websocket)
