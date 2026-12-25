"""Two-factor sign-in with an authenticator app (TOTP, RFC 6238), TX-05.

- Anyone can turn it on from their account page.
- People who can approve club spending, or are TransferEx staff, are asked
  to at sign-in. After TWO_FACTOR_GRACE_DAYS from the first ask it's
  required: until it's on, they can only reach sign-in and set-up endpoints
  (auth/dependencies.py).
- With it on, signing in takes a password, then a six-digit code (or one of
  ten one-time recovery codes).

Secrets are encrypted with a key derived from the JWT secret. Rotating that
secret locks out everyone with two-factor on, recovery codes included, until
staff reset theirs (review S-02).
"""
import asyncio
import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

TWO_FACTOR_GRACE_DAYS = 14
STEP_SECONDS = 30
DIGITS = 6
ISSUER = "TransferEx"
RECOVERY_CODES = 10
_RECOVERY_CODE = re.compile(r"[0-9a-f]{4}-[0-9a-f]{4}")


def _fernet() -> Fernet:
    key = hashlib.sha256(("totp:" + settings.jwt_secret_key).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_at(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def matching_step(secret: str, code: str, *, now: float | None = None, last_step: int | None = None) -> int | None:
    """The step `code` is valid for (this one or either neighbour, for clock
    drift), or None. A step at or before `last_step` was already used."""
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(code) != DIGITS:
        return None
    current = int((time.time() if now is None else now) // STEP_SECONDS)
    for step in (current - 1, current, current + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def otpauth_uri(secret: str, account: str) -> str:
    label = quote(f"{ISSUER}:{account}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}&digits={DIGITS}&period={STEP_SECONDS}"


# bcrypt is slow on purpose: ten checks take seconds. It runs in a thread, so
# one person's code doesn't hold up everyone else's requests (review S-01).


async def new_recovery_codes() -> tuple[list[str], list[str]]:
    """(codes to show once, their hashes to keep)."""
    codes = [f"{secrets.token_hex(2)}-{secrets.token_hex(2)}" for _ in range(RECOVERY_CODES)]

    def hash_all() -> list[str]:
        return [bcrypt.hashpw(c.encode(), bcrypt.gensalt()).decode() for c in codes]

    return codes, await asyncio.to_thread(hash_all)


async def use_recovery_code(user, code: str) -> bool:
    """Spend a recovery code. True if it matched an unused one."""
    code = (code or "").strip().lower()
    if not _RECOVERY_CODE.fullmatch(code):
        return False  # a mistyped app code: nothing to compare
    hashes = list(user.totp_recovery_hashes or [])

    def find() -> str | None:
        return next((h for h in hashes if bcrypt.checkpw(code.encode(), h.encode())), None)

    used = await asyncio.to_thread(find)
    if used is None:
        return False
    user.totp_recovery_hashes = [h for h in hashes if h != used]
    return True


def is_enabled(user) -> bool:
    return bool(user.totp_enabled_at and user.totp_secret_enc)


async def verify(user, code: str) -> bool:
    """Check a code (or a recovery code) for a user with two-factor on, and
    mark it used. The caller commits."""
    secret = decrypt(user.totp_secret_enc)
    if secret is None:
        return False
    step = matching_step(secret, code, last_step=user.totp_last_step)
    if step is not None:
        user.totp_last_step = step
        return True
    return await use_recovery_code(user, code)


async def role_needs_two_factor(db: AsyncSession, user) -> bool:
    """TransferEx staff, club owners, and staff roles that can approve spending,
    when `TWO_FACTOR_REQUIRED_FOR_APPROVERS` is on. Off, no one needs it."""
    from app.config import settings

    if not settings.two_factor_required_for_approvers:
        return False
    if user.is_superuser:
        return True
    from app.clubs.capabilities import ROLE_CAPABILITIES, Capability
    from app.clubs.models import Club, ClubStaff

    if (await db.execute(select(Club.id).where(Club.user_id == user.id).limit(1))).first():
        return True
    roles = (await db.execute(select(ClubStaff.role).where(ClubStaff.user_id == uuid.UUID(str(user.id))))).scalars()
    return any(Capability.APPROVE_ACTIONS in ROLE_CAPABILITIES.get(r.value, frozenset()) for r in roles)


async def status(db: AsyncSession, user, *, start_clock: bool = False) -> dict:
    """What the app should do about two-factor for this person:
    `enabled`, `needed` (their role asks for it), `required_from` (when it
    stops being skippable) and `required` (it already has).

    `start_clock` (at sign-in) starts the grace period the first time."""
    enabled = is_enabled(user)
    needed = await role_needs_two_factor(db, user)
    required_from = None
    if needed and not enabled:
        if user.two_factor_prompted_at is None and start_clock:
            user.two_factor_prompted_at = datetime.now(timezone.utc)
        if user.two_factor_prompted_at is not None:
            at = user.two_factor_prompted_at
            at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
            required_from = at + timedelta(days=TWO_FACTOR_GRACE_DAYS)
    required = bool(required_from and datetime.now(timezone.utc) >= required_from)
    return {"enabled": enabled, "needed": needed, "required_from": required_from, "required": required}


def reset(user) -> None:
    """Turn two-factor off for someone who lost their phone and recovery codes
    (staff only, admin/router.py). If their role needs it, the 14 days start
    again from now, so they aren't locked out the moment they sign in."""
    user.totp_secret_enc = None
    user.totp_pending_enc = None
    user.totp_enabled_at = None
    user.totp_last_step = None
    user.totp_recovery_hashes = None
    user.two_factor_prompted_at = None
