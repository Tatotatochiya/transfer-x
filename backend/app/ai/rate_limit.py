"""Per-user sliding-window and global daily rate limiter for AI endpoints (in-memory)."""
from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone

from fastapi import HTTPException, status

from app.config import settings

_WINDOW_SECONDS = 3600  # 1 hour
_MAX_REQUESTS = 20
# Ask has its own allowance, so a director asking questions doesn't lock out
# the offer advisor (Lite plan, BACKEND.md §3).
_LIMITS = {"default": _MAX_REQUESTS, "ask": 40}

_windows: dict[str, deque[float]] = defaultdict(deque)
_swept = 0.0
_global_day: str = ""
_global_count: int = 0


def _sweep(now: float) -> None:
    """Drop windows with nothing in the last hour, at most once every ten
    minutes, so the dict doesn't grow for the life of the process."""
    global _swept
    if now - _swept < 600:
        return
    _swept = now
    for key in [k for k, w in _windows.items() if not w or now - w[-1] > _WINDOW_SECONDS]:
        del _windows[key]


def _check_global_daily_limit() -> None:
    global _global_day, _global_count
    ceiling = settings.ai_global_daily_limit
    if ceiling <= 0:
        return
    today = datetime.now(timezone.utc).date().isoformat()
    if _global_day != today:
        _global_day = today
        _global_count = 0
    if _global_count >= ceiling:
        from app.common import slack

        try:
            loop = asyncio.get_running_loop()
            loop.create_task(
                slack.post(
                    f":warning: TransferEx AI global daily limit reached ({ceiling} calls on {today}).",
                    key=f"ai-daily-cap-{today}",
                    every_seconds=86400,
                )
            )
        except RuntimeError:
            pass
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily AI usage limit reached. Please try again tomorrow.",
        )
    _global_count += 1


def check_rate_limit(user_id: uuid.UUID, bucket: str = "default") -> None:
    key = str(user_id) if bucket == "default" else f"{user_id}:{bucket}"
    limit = _LIMITS.get(bucket, _MAX_REQUESTS)
    now = time.monotonic()
    _sweep(now)
    window = _windows[key]
    while window and now - window[0] > _WINDOW_SECONDS:
        window.popleft()
    if len(window) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"AI rate limit reached: {limit} requests per hour.",
        )
    _check_global_daily_limit()
    window.append(now)


def get_rate_limit_status(user_id: uuid.UUID) -> dict:
    key = str(user_id)
    now = time.monotonic()
    window = _windows.get(key, deque())  # a read never adds a key
    while window and now - window[0] > _WINDOW_SECONDS:
        window.popleft()
    used = len(window)
    return {"used": used, "limit": _MAX_REQUESTS, "remaining": max(0, _MAX_REQUESTS - used)}


def reset_rate_limits() -> None:
    """For tests."""
    global _global_day, _global_count
    _windows.clear()
    _global_day = ""
    _global_count = 0
