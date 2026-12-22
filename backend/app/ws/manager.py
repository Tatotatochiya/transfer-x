"""In-process WebSocket connection manager.

Each authenticated user may hold multiple connections (multiple tabs), each
associated with the session ID (`sid`) that opened it so revoking a session or
deactivating the user closes live sockets immediately.
Events are JSON-serialisable dicts, e.g.:
  {"type": "SALE_UPDATED",  "id": "<sale_id>"}
  {"type": "OFFER_UPDATED", "id": "<offer_id>"}
  {"type": "DEAL_UPDATED",  "id": "<deal_id>"}
"""

import asyncio
import logging
import uuid
from collections import defaultdict

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        # user_id → {ws: sid}
        self._connections: dict[uuid.UUID, dict[WebSocket, str | None]] = defaultdict(dict)

    def connect(self, user_id: uuid.UUID, ws: WebSocket, *, sid: str | None = None) -> None:
        self._connections[user_id][ws] = sid

    def disconnect(self, user_id: uuid.UUID, ws: WebSocket) -> None:
        conns = self._connections.get(user_id)
        if not conns:
            return
        conns.pop(ws, None)
        if not conns:
            del self._connections[user_id]

    async def close_user_sessions(
        self,
        user_id: uuid.UUID,
        *,
        keep_sid: str | None = None,
        only_sid: str | None = None,
    ) -> None:
        """Close active sockets for `user_id` whose session ended."""
        conns = list(self._connections.get(user_id, {}).items())
        for ws, sid in conns:
            if only_sid is not None and sid != only_sid:
                continue
            if keep_sid is not None and sid == keep_sid:
                continue
            self.disconnect(user_id, ws)
            try:
                await ws.close(code=4003, reason="Signed out")  # router.CLOSE_SIGNED_OUT: don't reconnect
            except Exception:
                pass

    async def send_to_user(self, user_id: uuid.UUID, payload: dict) -> None:
        sockets = list(self._connections.get(user_id, {}).keys())
        if not sockets:
            return
        dead: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(user_id, ws)

    async def broadcast_to_users(self, user_ids: list[uuid.UUID], payload: dict) -> None:
        await asyncio.gather(*(self.send_to_user(uid, payload) for uid in user_ids))


# Singleton — imported by routers and the WS endpoint
manager = ConnectionManager()
