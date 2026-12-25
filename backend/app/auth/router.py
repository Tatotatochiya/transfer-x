import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service as auth_service
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.auth.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    PasswordStr,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    TwoFactorCodeRequest,
    TwoFactorDisableRequest,
    TwoFactorEnabledResponse,
    TwoFactorLoginRequest,
    TwoFactorSetupResponse,
    UpdateMeRequest,
    UserResponse,
)
from app.common.client_ip import client_ip
from app.ws.manager import manager
from app.clubs import service as clubs_service
from app.clubs.schemas import (
    ClubInvitationPreviewResponse,
    InvitationAcceptRequest,
    InvitationPreviewResponse,
    PlayerInvitationPreviewResponse,
)
from app.config import settings
from app.database import get_db

router = APIRouter(tags=["auth"])


def _set_names(user: User, first: str, last: str) -> None:
    """Names given while joining; blank ones are asked for later."""
    if first.strip():
        user.first_name = first.strip()
    if last.strip():
        user.last_name = last.strip()


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    from app.auth.models import UserType

    # Clubs join by invitation only: public club sign-up let anyone claim to
    # be any club. Agents and players still register here.
    if body.user_type == UserType.CLUB and not settings.allow_club_self_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Clubs join TransferEx by invitation. Contact TransferEx to be invited.",
        )

    # Players join by invitation from their club, for the same reason: a
    # player account can accept personal terms, so it must not be claimable
    # by anyone who knows a player's id.
    if body.user_type == UserType.PLAYER and not settings.allow_player_self_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Players join TransferEx by invitation from their club.",
        )

    # Agents join by invitation/vetting too: an agent can claim mandates and
    # act in deals on a player's behalf, so public self-signup is off in real
    # environments.
    if body.user_type == UserType.AGENT and not settings.allow_agent_self_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agents join TransferEx by invitation. Contact TransferEx to be invited.",
        )

    try:
        user = await auth_service.create_user(
            db, email=body.email, password=body.password, user_type=body.user_type
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    _set_names(user, body.first_name, body.last_name)

    if body.user_type == UserType.CLUB:
        club_name = body.club_name.strip() or body.email.split("@")[0]
        club = await clubs_service.create_club(db, user_id=user.id, name=club_name)
        await clubs_service.create_club_finance(db, club_id=club.id)

    elif body.user_type == UserType.AGENT:
        if not body.display_name or not body.agency_name or not body.country:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="display_name, agency_name, and country are required for agent registration",
            )
        try:
            await auth_service.create_agent_profile(
                db,
                user_id=user.id,
                display_name=body.display_name,
                agency_name=body.agency_name,
                country=body.country,
                licence_no=body.licence_no,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    elif body.user_type == UserType.PLAYER:
        if body.player_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="player_id is required for player registration",
            )
        try:
            await auth_service.create_player_profile(
                db, user_id=user.id, player_id=body.player_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    access_token, refresh_token = await auth_service.start_session(db, user, request.headers.get("user-agent"))
    await db.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


# TX-05: failed sign-ins per account and per address, kept in Postgres.
_LOGIN_WINDOW = timedelta(minutes=15)
_LOGIN_MAX_PER_ACCOUNT = 5
_LOGIN_MAX_PER_IP = 30
_TOO_MANY = "Too many sign-in attempts. Wait 15 minutes, or reset your password."
_BAD_LOGIN = "Incorrect email, username or password"


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail,
                         headers={"WWW-Authenticate": "Bearer"})


async def _issue_tokens(db: AsyncSession, user: User, request: Request) -> LoginResponse:
    from app.auth import two_factor

    access_token, refresh_token = await auth_service.start_session(db, user, request.headers.get("user-agent"))
    user.last_active_at = datetime.now(timezone.utc)
    await two_factor.status(db, user, start_clock=True)  # asks for set-up; starts the grace period
    await db.commit()
    return LoginResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/login", response_model=LoginResponse, response_model_exclude_none=True)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    """Sign in with an email address or a username (the part of the email
    before the "@"). With two-factor on, the answer is a challenge for
    /auth/login/2fa instead of tokens.

    Five wrong passwords for one account, or thirty from one address, in 15
    minutes and further attempts are refused for the rest of the window.
    An ambiguous username gets the same answer as a wrong password, so the
    answer doesn't say which usernames exist."""
    from app.auth import two_factor
    from app.common import rate_limit

    acct_key = f"login:acct:{body.email.strip().lower()}"
    ip_key = f"login:ip:{client_ip(request) or 'unknown'}"
    if (await rate_limit.count(db, acct_key, _LOGIN_WINDOW) >= _LOGIN_MAX_PER_ACCOUNT
            or await rate_limit.count(db, ip_key, _LOGIN_WINDOW) >= _LOGIN_MAX_PER_IP):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=_TOO_MANY)
    try:
        user = await auth_service.authenticate_user(db, email=body.email, password=body.password)
    except auth_service.AmbiguousUsername:
        user = None
    if user is None:
        await rate_limit.hit(db, acct_key)
        await rate_limit.hit(db, ip_key)
        await db.commit()
        raise _unauthorized(_BAD_LOGIN)
    await rate_limit.clear(db, acct_key)
    if two_factor.is_enabled(user):
        await db.commit()
        return LoginResponse(two_factor_challenge=auth_service.create_two_factor_challenge(user.id))
    return await _issue_tokens(db, user, request)


@router.post("/login/2fa", response_model=LoginResponse, response_model_exclude_none=True)
async def login_two_factor(body: TwoFactorLoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    """The second step: the code from the authenticator app, or a recovery code."""
    from app.auth import two_factor
    from app.common import rate_limit

    try:
        user_id = auth_service.decode_two_factor_challenge(body.challenge)
    except Exception:
        raise _unauthorized("That sign-in has expired. Start again.")
    key = f"login:2fa:{user_id}"
    if await rate_limit.count(db, key, _LOGIN_WINDOW) >= _LOGIN_MAX_PER_ACCOUNT:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=_TOO_MANY)
    user = await auth_service.get_user_by_id(db, user_id)
    if user is None or not user.is_active or not two_factor.is_enabled(user):
        raise _unauthorized("That sign-in has expired. Start again.")
    if not await two_factor.verify(user, body.code):
        await rate_limit.hit(db, key)
        await db.commit()
        raise _unauthorized("That code isn't right. Check your authenticator app and try again.")
    await rate_limit.clear(db, key)
    return await _issue_tokens(db, user, request)


# ── Two-factor set-up (TX-05) ────────────────────────────────────────────────


_TOO_MANY_CODES = "Too many wrong codes. Wait 15 minutes and try again."


async def _check_code_limit(db: AsyncSession, user: User) -> str:
    """Refuse after five wrong codes in 15 minutes, as signing in does: a
    borrowed session mustn't be able to guess its way to turning two-factor
    off (review S-01). Returns the key to count a wrong one against."""
    from app.common import rate_limit

    key = f"2fa:manage:{user.id}"
    if await rate_limit.count(db, key, _LOGIN_WINDOW) >= _LOGIN_MAX_PER_ACCOUNT:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=_TOO_MANY_CODES)
    return key


async def _wrong_code(db: AsyncSession, key: str, detail: str) -> HTTPException:
    from app.common import rate_limit

    await rate_limit.hit(db, key)
    await db.commit()
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


@router.post("/2fa/setup", response_model=TwoFactorSetupResponse)
async def two_factor_setup(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """A new secret to add to an authenticator app. Nothing changes until a
    code from it is confirmed at /auth/2fa/enable."""
    from app.auth import two_factor

    if two_factor.is_enabled(current_user):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Two-factor sign-in is already on")
    secret = two_factor.new_secret()
    current_user.totp_pending_enc = two_factor.encrypt(secret)
    await db.commit()
    return TwoFactorSetupResponse(secret=secret, otpauth_uri=two_factor.otpauth_uri(secret, current_user.email))


@router.post("/2fa/enable", response_model=TwoFactorEnabledResponse)
async def two_factor_enable(
    body: TwoFactorCodeRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    """Confirm the app works with one of its codes; turns two-factor on and
    returns ten one-time recovery codes, shown once."""
    from app.audit import service as audit_service
    from app.auth import two_factor

    secret = two_factor.decrypt(current_user.totp_pending_enc)
    if secret is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Start set-up first")
    key = await _check_code_limit(db, current_user)
    step = two_factor.matching_step(secret, body.code)
    if step is None:
        raise await _wrong_code(db, key, "That code isn't right. Check the time on your phone and try again.")
    codes, hashes = await two_factor.new_recovery_codes()
    current_user.totp_secret_enc = current_user.totp_pending_enc
    current_user.totp_pending_enc = None
    current_user.totp_enabled_at = datetime.now(timezone.utc)
    current_user.totp_last_step = step
    current_user.totp_recovery_hashes = hashes
    await audit_service.emit(db, entity_type="user", entity_id=current_user.id, action="two_factor_enabled",
                             actor_user_id=current_user.id, description="Turned on two-factor sign-in")
    await db.commit()
    return TwoFactorEnabledResponse(recovery_codes=codes)


@router.post("/2fa/recovery-codes", response_model=TwoFactorEnabledResponse)
async def two_factor_new_recovery_codes(
    body: TwoFactorCodeRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    """Replace the recovery codes (the old ones stop working)."""
    from app.auth import two_factor

    if not two_factor.is_enabled(current_user):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That code isn't right")
    key = await _check_code_limit(db, current_user)
    if not await two_factor.verify(current_user, body.code):
        raise await _wrong_code(db, key, "That code isn't right")
    codes, hashes = await two_factor.new_recovery_codes()
    current_user.totp_recovery_hashes = hashes
    await db.commit()
    return TwoFactorEnabledResponse(recovery_codes=codes)


@router.post("/2fa/disable", status_code=status.HTTP_204_NO_CONTENT)
async def two_factor_disable(
    body: TwoFactorDisableRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> None:
    """Turn two-factor off, with the password and a code. Not for roles that
    need it (owners, approvers, TransferEx staff)."""
    from app.audit import service as audit_service
    from app.auth import two_factor

    if not two_factor.is_enabled(current_user):
        return None
    if await two_factor.role_needs_two_factor(db, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Your role needs two-factor sign-in, so it can't be turned off")
    key = await _check_code_limit(db, current_user)
    if (not auth_service.verify_password(body.password, current_user.hashed_password)
            or not await two_factor.verify(current_user, body.code)):
        raise await _wrong_code(db, key, "The password or code isn't right")
    current_user.totp_secret_enc = None
    current_user.totp_enabled_at = None
    current_user.totp_recovery_hashes = None
    current_user.totp_last_step = None
    await audit_service.emit(db, entity_type="user", entity_id=current_user.id, action="two_factor_disabled",
                             actor_user_id=current_user.id, description="Turned off two-factor sign-in")
    await db.commit()


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, request: Request, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    try:
        new_refresh_token, user, sid = await auth_service.rotate_refresh_token(
            db, body.refresh_token, request.headers.get("user-agent"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))

    access_token = auth_service.create_access_token(user.id, user.email, sid=sid)
    user.last_active_at = datetime.now(timezone.utc)
    await db.commit()
    return TokenResponse(access_token=access_token, refresh_token=new_refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshRequest, db: AsyncSession = Depends(get_db)) -> None:
    revoked = await auth_service.revoke_refresh_token(db, body.refresh_token)
    await db.commit()
    if revoked is not None:
        user_id, sid = revoked
        await manager.close_user_sessions(user_id, only_sid=sid)


# ── Staff invitation acceptance (TRA-86, D6) ─────────────────────────────────
# Public, but provisioning-via-emailed-link only — the login page stays
# login-only; this is not open signup.


@router.get("/invitations/{token}", response_model=InvitationPreviewResponse)
async def preview_invitation(token: str, db: AsyncSession = Depends(get_db)) -> InvitationPreviewResponse:
    """Preview a staff invitation. 404 for unknown/expired/revoked/accepted
    tokens alike — no oracle on which failure it was."""
    invitation = await clubs_service.get_live_invitation_by_token(db, token)
    if invitation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    club = await clubs_service.get_club_by_id(db, invitation.club_id)
    if club is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    return InvitationPreviewResponse(
        club_name=club.name,
        club_crest_url=club.crest_url,
        role=invitation.role,
        email=invitation.email,
        expires_at=invitation.expires_at,
    )


# ── Club invitations: how a club joins TransferEx ─────────────────────────────


class PasswordResetPreview(BaseModel):
    email: str
    expires_at: datetime


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: PasswordStr


_RESET_WINDOW = timedelta(minutes=15)
_RESET_MAX_PER_KEY = 5


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
async def request_password_reset(
    body: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Self-service password reset request. Always returns 202 with a neutral
    message so callers cannot enumerate registered accounts."""
    from app.audit import service as audit_service
    from app.notifications.email import send_password_reset_email

    email_norm = body.email.strip().lower()
    ip = client_ip(request) or "unknown"
    neutral = {"detail": "If that email matches an active account, a reset link has been sent."}
    from app.common import rate_limit

    # Kept in Postgres (TX-24): the in-memory limit reset on every deploy.
    ok_ip = await rate_limit.allow(db, f"reset:ip:{ip}", limit=_RESET_MAX_PER_KEY, window=_RESET_WINDOW)
    ok_email = await rate_limit.allow(db, f"reset:email:{email_norm}", limit=_RESET_MAX_PER_KEY, window=_RESET_WINDOW)
    await db.commit()
    if not ok_ip or not ok_email:
        return neutral

    user = await auth_service.get_user_by_login(db, email_norm)
    if user is not None and user.is_active:
        raw, _expires_at = await auth_service.create_password_reset(db, user, created_by_user_id=None)
        await audit_service.emit(
            db,
            entity_type="user",
            entity_id=user.id,
            action="password_reset_requested",
            actor_user_id=user.id,
            description="Self-service password reset requested",
        )
        await db.commit()
        if settings.smtp_host:
            url = f"{settings.frontend_base_url}/reset-password?token={raw}"
            asyncio.create_task(send_password_reset_email(user.email, url))
    return neutral


@router.get("/password-reset/{token}", response_model=PasswordResetPreview)
async def preview_password_reset(token: str, db: AsyncSession = Depends(get_db)):
    """What the reset page shows: whose password this sets. 404 for any link
    that is not live, with no hint as to why."""
    row = await auth_service.live_password_reset(db, token)
    user = await db.get(User, row.user_id) if row else None
    if row is None or user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This link has expired or has already been used")
    return PasswordResetPreview(email=user.email, expires_at=row.expires_at)


@router.post("/password-reset", status_code=status.HTTP_204_NO_CONTENT)
async def complete_password_reset(body: PasswordResetRequest, db: AsyncSession = Depends(get_db)) -> None:
    """Choose a new password with a one-time link. Signs the person out on
    every device; they then sign in with the new password."""
    from app.audit import service as audit_service

    try:
        user = await auth_service.complete_password_reset(db, body.token, body.new_password)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    await audit_service.emit(
        db, entity_type="user", entity_id=user.id, action="password_reset_completed", actor_user_id=user.id,
        description="Password changed with a reset link; signed out everywhere",
    )
    await db.commit()
    await manager.close_user_sessions(user.id)


@router.get("/club-invitations/{token}", response_model=ClubInvitationPreviewResponse)
async def preview_club_invitation(token: str, db: AsyncSession = Depends(get_db)):
    """What the join page shows: which club, and which email. 404 for any
    token that is not live, with no hint as to why."""
    inv = await clubs_service.get_live_club_invitation(db, token)
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    return ClubInvitationPreviewResponse(club_name=inv.club_name, email=inv.email, expires_at=inv.expires_at)


@router.post("/club-invitations/{token}/accept", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def accept_club_invitation(
    token: str, body: InvitationAcceptRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    """Accept a club invitation: creates the owner's account, the club and its
    finance, and signs the owner straight in."""
    from app.audit import service as audit_service

    try:
        user = await clubs_service.accept_club_invitation(db, token, password=body.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    _set_names(user, body.first_name, body.last_name)
    club = await clubs_service.get_club_for_user(db, user.id)
    await audit_service.emit(
        db,
        entity_type="CLUB",
        entity_id=club.id,
        action="CLUB_JOINED",
        actor_user_id=user.id,
        payload={"email": user.email},
        description=f"{club.name} joined TransferEx by invitation",
    )
    access_token, refresh_token = await auth_service.start_session(db, user, request.headers.get("user-agent"))
    await db.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.get("/player-invitations/{token}", response_model=PlayerInvitationPreviewResponse)
async def preview_player_invitation(token: str, db: AsyncSession = Depends(get_db)) -> PlayerInvitationPreviewResponse:
    """What the player's join page shows. 404 for any token that is not live."""
    from app.players.models import Player

    inv = await clubs_service.get_live_player_invitation(db, token)
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    player = (await db.execute(select(Player).where(Player.id == inv.player_id))).scalar_one()
    return PlayerInvitationPreviewResponse(
        player_name=player.name, invited_by=await clubs_service.player_invitation_inviter(db, inv),
        email=inv.email, expires_at=inv.expires_at,
    )


@router.post("/player-invitations/{token}/accept", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def accept_player_invitation(
    token: str, body: InvitationAcceptRequest, request: Request, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    """Accept a player invitation: creates the player's account, linked to his
    player record, and signs him straight in."""
    from app.audit import service as audit_service
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    inv = await clubs_service.get_live_player_invitation(db, token)
    try:
        user = await clubs_service.accept_player_invitation(db, token, password=body.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    _set_names(user, body.first_name, body.last_name)
    await audit_service.emit(
        db, entity_type="PLAYER", entity_id=inv.player_id, action="PLAYER_JOINED",
        actor_user_id=user.id,
        payload={
            "email": user.email,
            "club_id": str(inv.club_id) if inv.club_id else None,
            "agent_id": str(inv.agent_id) if inv.agent_id else None,
        },
        description=f"Player joined TransferEx by invitation from {await clubs_service.player_invitation_inviter(db, inv)}",
    )
    # Tell whoever invited him: the club's owner, or the agent.
    recipient = None
    if inv.club_id is not None:
        club = await clubs_service.get_club_by_id(db, inv.club_id)
        recipient = club.user_id if club else None
    elif inv.agent_id is not None:
        from app.auth.models import AgentProfile

        agent = (await db.execute(select(AgentProfile).where(AgentProfile.id == inv.agent_id))).scalar_one_or_none()
        recipient = agent.user_id if agent else None
    if recipient is not None:
        await notif_service.create_notification(
            db, recipient_user_id=recipient, type=NotificationType.STAFF_INVITATION,
            message=f"{user.display_label} accepted your invitation and now has a player account",
            link=f"/players/market/{inv.player_id}", related_player_id=inv.player_id,
        )
    access_token, refresh_token = await auth_service.start_session(db, user, request.headers.get("user-agent"))
    await db.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/invitations/{token}/accept", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def accept_invitation(
    token: str,
    body: InvitationAcceptRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Accept a staff invitation: creates the User (explicit user_type=CLUB, D9)
    + ClubStaff row, stamps the invitation, and logs the new member straight in."""
    from app.audit import service as audit_service
    from app.notifications import service as notif_service
    from app.notifications.models import NotificationType

    invitation = await clubs_service.get_live_invitation_by_token(db, token)
    if invitation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")

    try:
        user, staff = await clubs_service.accept_staff_invitation(db, invitation, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    _set_names(user, body.first_name, body.last_name)

    club = await clubs_service.get_club_by_id(db, invitation.club_id)
    await audit_service.emit(
        db,
        entity_type="CLUB",
        entity_id=invitation.club_id,
        action="STAFF_JOINED",
        actor_user_id=user.id,
        payload={"email": user.email, "role": staff.role.value},
        description=f"{user.display_label} joined as {staff.role.value}",
    )
    # Account/administrative event → owner only (D5).
    if club is not None:
        await notif_service.create_notification(
            db,
            recipient_user_id=club.user_id,
            type=NotificationType.STAFF_INVITATION,
            message=f"{user.display_label} accepted your invitation and joined as {staff.role.value.replace('_', ' ').title()}",
            link="/club/team",
        )

    access_token, refresh_token = await auth_service.start_session(db, user, request.headers.get("user-agent"))
    await db.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.get("/me", response_model=UserResponse)
async def me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    club, _role = await clubs_service.get_club_and_role_for_user(db, current_user.id)
    resp = UserResponse.model_validate(current_user)
    resp.has_club = club is not None
    staff_id = getattr(request.state, "view_as_by", None)
    if staff_id:
        import uuid as _uuid

        staff = await db.get(User, _uuid.UUID(staff_id))
        resp.viewed_by = staff.display_label if staff else "TransferEx staff"
    from app.demo import service as demo_service

    resp.can_demo = demo_service.can_demo(current_user)
    from app.auth import two_factor

    # Start the grace period on first sight, not only at password sign-in:
    # someone who joined through an invitation link may never have signed in.
    tf = await two_factor.status(db, current_user, start_clock=not staff_id)
    if db.is_modified(current_user):
        await db.commit()
    resp.two_factor_enabled, resp.two_factor_needed = tf["enabled"], tf["needed"]
    resp.two_factor_required_from, resp.two_factor_required = tf["required_from"], tf["required"]
    tester_id = getattr(request.state, "demo_play_as_by", None)
    if tester_id:
        import uuid as _uuid

        tester = await db.get(User, _uuid.UUID(tester_id))
        resp.demo_played_by = tester.display_label if tester else "a tester"
    return resp


@router.patch("/me", response_model=UserResponse)
async def update_me(
    body: UpdateMeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Set your first and last name."""
    first, last = body.first_name.strip(), body.last_name.strip()
    if not first or not last:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Enter your first and last name")
    current_user.first_name, current_user.last_name = first, last
    await db.commit()
    return await me(request, current_user, db)


@router.patch("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    try:
        await auth_service.change_password(db, current_user, body.current_password, body.new_password)
        keep_sid = _current_sid(request)
        await _end_sessions(db, current_user, keep=keep_sid)
        await db.commit()
        await manager.close_user_sessions(current_user.id, keep_sid=keep_sid)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# ── Signed-in devices (Phase 1) ───────────────────────────────────────────────


def _device_label(ua: str | None) -> str:
    """'Chrome on Mac', 'Safari on iPhone', or 'Unknown device'."""
    if not ua:
        return "Unknown device"
    os_name = next((name for key, name in (
        ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
        ("Macintosh", "Mac"), ("CrOS", "ChromeOS"), ("Linux", "Linux"),
    ) if key in ua), None)
    browser = next((name for key, name in (
        ("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("CriOS/", "Chrome"),
        ("Chrome/", "Chrome"), ("Safari/", "Safari"),
    ) if key in ua), None)
    if browser and os_name:
        return f"{browser} on {os_name}"
    return browser or os_name or "Unknown device"


def _current_sid(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    try:
        return auth_service.decode_access_token(auth[7:]).get("sid")
    except Exception:
        return None


@router.get("/sessions")
async def list_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Where you're signed in, most recently used first."""
    from app.auth.models import RefreshToken

    rows = (await db.execute(
        select(RefreshToken).where(RefreshToken.user_id == current_user.id)
    )).scalars().all()
    current = _current_sid(request)
    sessions: dict = {}
    for rt in rows:  # one row per session normally; keep the latest if not
        s = sessions.get(rt.session_id)
        if s is None or (rt.last_used_at or rt.created_at) > (s.last_used_at or s.created_at):
            sessions[rt.session_id] = rt
    out = [{
        "id": str(rt.session_id),
        "device": _device_label(rt.user_agent),
        "signed_in_at": rt.signed_in_at or rt.created_at,
        "last_used_at": rt.last_used_at or rt.created_at,
        "current": current is not None and str(rt.session_id) == current,
    } for rt in sessions.values()]
    out.sort(key=lambda s: (not s["current"], -s["last_used_at"].timestamp()))
    return out


async def _end_sessions(db: AsyncSession, user: User, keep: str | None = None, only: uuid.UUID | None = None) -> int:
    from sqlalchemy import delete

    from app.auth.models import RefreshToken

    q = delete(RefreshToken).where(RefreshToken.user_id == user.id)
    if only is not None:
        q = q.where(RefreshToken.session_id == only)
    if keep:
        q = q.where(RefreshToken.session_id != uuid.UUID(keep))
    result = await db.execute(q)
    return result.rowcount or 0


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Sign out one device. It stops working at its next request."""
    if not await _end_sessions(db, current_user, only=session_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="That device is already signed out")
    await db.commit()
    await manager.close_user_sessions(current_user.id, only_sid=str(session_id))


@router.post("/sessions/sign-out-others")
async def sign_out_other_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Sign out everywhere except this device."""
    keep_sid = _current_sid(request)
    ended = await _end_sessions(db, current_user, keep=keep_sid)
    await db.commit()
    await manager.close_user_sessions(current_user.id, keep_sid=keep_sid)
    return {"signed_out": ended}


# ── Your data (GDPR, Phase 1) ─────────────────────────────────────────────────


class _CloseAccountBody(BaseModel):
    password: str
    confirm: str


@router.get("/me/export")
async def export_my_data(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Your personal data as a JSON file."""
    import json

    from fastapi.responses import Response

    from app.audit import service as audit_service
    from app.auth import privacy

    data = await privacy.export_user_data(db, current_user)
    await audit_service.emit(
        db, entity_type="USER", entity_id=current_user.id, action="DATA_EXPORTED",
        actor_user_id=current_user.id, description="Downloaded their personal data",
    )
    await db.commit()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return Response(
        content=json.dumps(data, indent=2, ensure_ascii=False, default=str),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="transferex-my-data-{day}.json"'},
    )


@router.get("/me/close-check")
async def can_close_account(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Whether this account can be closed here, and if not, why."""
    from app.auth import privacy

    try:
        await privacy.check_can_close(db, current_user)
        return {"can_close": True, "reason": None}
    except privacy.CannotClose as exc:
        return {"can_close": False, "reason": str(exc)}


@router.post("/me/close", status_code=status.HTTP_204_NO_CONTENT)
async def close_my_account(
    body: _CloseAccountBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Close your account: your details are erased; the records others rely
    on (audit trail, deal comments, messages) stay, without your name."""
    from app.audit import service as audit_service
    from app.auth import privacy

    if body.confirm.strip().upper() != "DELETE":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail='Type DELETE to confirm')
    if not auth_service.verify_password(body.password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="That password isn't right")
    try:
        await privacy.close_account(db, current_user)
    except privacy.CannotClose as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    await audit_service.emit(
        db, entity_type="USER", entity_id=current_user.id, action="ACCOUNT_CLOSED",
        actor_user_id=current_user.id, description="Closed their account and erased their personal details",
    )
    await db.commit()
    await manager.close_user_sessions(current_user.id)
