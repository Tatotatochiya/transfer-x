"""In-memory sliding windows for the public contact form (marketing-page
§9.2): 5 an hour per client IP, 20 a day per email. Per process: Railway runs
one replica, so that's the whole limit there. The pattern of
app/ai/rate_limit.py, keyed by visitor instead of user."""
from __future__ import annotations

import time
from collections import defaultdict, deque

PER_IP_HOUR = 5
PER_EMAIL_DAY = 20
_HOUR, _DAY = 3600, 86_400

_windows: dict[str, deque[float]] = defaultdict(deque)


def _hit(key: str, limit: int, span: int, now: float) -> bool:
    window = _windows[key]
    while window and now - window[0] > span:
        window.popleft()
    if len(window) >= limit:
        return False
    window.append(now)
    return True


def allow(ip_hash: str, email: str) -> bool:
    """True and counted when both windows have room; False otherwise."""
    now = time.monotonic()
    for key in [k for k, w in _windows.items() if not w or now - w[-1] > _DAY]:
        del _windows[key]
    if not _hit(f"ip:{ip_hash}", PER_IP_HOUR, _HOUR, now):
        return False
    if not _hit(f"email:{email}", PER_EMAIL_DAY, _DAY, now):
        _windows[f"ip:{ip_hash}"].pop()  # not sent: give the IP its turn back
        return False
    return True


def reset() -> None:
    """For tests."""
    _windows.clear()
