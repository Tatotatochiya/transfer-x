import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service as auth_service
from app.auth.models import User
from app.database import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


async def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = auth_service.decode_access_token(token)
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            raise credentials_exc
    except JWTError:
        raise credentials_exc
    # "View as this club" (admin panel): staff see the club's own screens,
    # but nothing can be changed. Every request that could change something
    # is refused here, before any endpoint runs.
    if payload.get("ro"):
        if request.method not in auth_service.SAFE_METHODS:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=auth_service.READ_ONLY_DETAIL)
        request.state.view_as_by = payload.get("act")

    # Signed out on another device (Account settings → Signed-in devices).
    if payload.get("sid") and not await auth_service.session_alive(db, payload["sid"]):
        raise credentials_exc
    user = await auth_service.get_user_by_id(db, uuid.UUID(user_id_str))
    if user is None or not user.is_active:
        raise credentials_exc
    from app.monitoring.context import set_user

    set_user(user.id)  # error tracking: which user a request's errors were for
    if not payload.get("ro"):
        await _require_two_factor_if_due(db, user, request)
    await _join_demo_run(db, user, payload, request)
    return user


# What someone can still reach while two-factor is required and not set up:
# who they are, setting it up, and signing out.
_TWO_FACTOR_SETUP_PATHS = ("/auth/me", "/auth/2fa/", "/auth/logout")
TWO_FACTOR_REQUIRED_DETAIL = "Set up two-factor sign-in to continue"


async def _require_two_factor_if_due(db: AsyncSession, user: User, request: Request) -> None:
    """TX-05: after the grace period, an owner, approver or staff member
    without two-factor is held at set-up. No queries unless the clock ran out."""
    from datetime import datetime, timedelta, timezone

    from app.auth import two_factor

    from app.config import settings

    at = user.two_factor_prompted_at
    if not settings.two_factor_required_for_approvers or at is None or two_factor.is_enabled(user):
        return
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) < at + timedelta(days=two_factor.TWO_FACTOR_GRACE_DAYS):
        return
    if any(request.url.path.startswith(p) for p in _TWO_FACTOR_SETUP_PATHS):
        return
    if not await two_factor.role_needs_two_factor(db, user):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail=TWO_FACTOR_REQUIRED_DETAIL,
        headers={"X-Two-Factor": "required"},
    )


async def _join_demo_run(db: AsyncSession, user: User, payload: dict, request: Request) -> None:
    """Demo mode (app/demo): what this request changes is journaled under the
    tester's active run, or under the run a "play as this house club" tab
    was opened for (its token carries `demo`)."""
    from app.config import settings

    if not settings.demo_enabled:
        return
    from app.demo import service as demo_service
    from app.demo.models import DemoRun

    run_id = None
    if payload.get("demo"):
        run = await db.get(DemoRun, uuid.UUID(payload["demo"]))
        if run is None or run.status != "ACTIVE":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                                detail="That demo has ended. Close this tab.")
        run_id = run.id
        request.state.demo_play_as_by = payload.get("act")
    else:
        run = await demo_service.active_run(db, user.id)
        run_id = run.id if run is not None else None
    info = db.sync_session.info
    info.pop("demo_run_adopted", None)
    if run_id is not None:
        info["demo_run_id"] = run_id
        request.state.demo_run_id = run_id
    else:
        info.pop("demo_run_id", None)


async def get_current_superuser(
    current_user: User = Depends(get_current_user),
) -> User:
    if not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff access required")
    return current_user
