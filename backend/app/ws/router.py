"""WebSocket endpoint — authenticated via first-message JSON auth (never URL query params)."""

import asyncio
import logging
import time
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.auth import service as auth_service
from app.auth.models import User
from app.ws.manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ws"])

_AUTH_TIMEOUT_SECONDS = 5.0
_RECHECK_INTERVAL_SECONDS = 300.0
# Overridable in tests so WS checks hit the test session factory instead of Postgres.
session_factory = None


async def _session_and_user_valid(user_id: uuid.UUID, sid: str | None, exp: float | int | None) -> bool:
    if exp is not None and time.time() >= float(exp):
        return False
    factory = session_factory
    if factory is None:
        from app.database import AsyncSessionLocal
        factory = AsyncSessionLocal

    async with factory() as db:
        user = await db.get(User, user_id)
        if user is None or not user.is_active:
            return False
        if sid and not await auth_service.session_alive(db, sid):
            return False
    return True


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, token: str | None = None) -> None:
    """Client connects to `/ws` without query credentials and immediately sends:
        {"type": "auth", "token": "<access_token>"}

    Access tokens in the URL query string are rejected so credentials never
    land in proxy/access logs. On auth failure, inactive account, or ended
    session, the socket is closed with code 4001.
    """
    if token is not None:
        await ws.close(code=4001, reason="Do not pass token in URL")
        return

    await ws.accept()
    try:
        msg = await asyncio.wait_for(ws.receive_json(), timeout=_AUTH_TIMEOUT_SECONDS)
    except Exception:
        await ws.close(code=4001, reason="Auth timeout")
        return

    if not isinstance(msg, dict) or msg.get("type") != "auth" or not isinstance(msg.get("token"), str):
        await ws.close(code=4001, reason="Invalid auth message")
        return

    try:
        payload = auth_service.decode_access_token(msg["token"])
        user_id = uuid.UUID(payload["sub"])
    except Exception:
        await ws.close(code=4001, reason="Invalid token")
        return

    sid = payload.get("sid")
    exp = payload.get("exp")
    if not await _session_and_user_valid(user_id, sid, exp):
        await ws.close(code=4001, reason="Signed out or inactive")
        return

    manager.connect(user_id, ws, sid=sid)
    logger.debug("WS connected user=%s", user_id)

    try:
        # Keep alive and periodically re-verify session + user status + token expiry.
        while True:
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=_RECHECK_INTERVAL_SECONDS)
            except asyncio.TimeoutError:
                if not await _session_and_user_valid(user_id, sid, exp):
                    await ws.close(code=4001, reason="Session expired")
                    return
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(user_id, ws)
        logger.debug("WS disconnected user=%s", user_id)
