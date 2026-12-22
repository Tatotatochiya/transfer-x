import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.auth.models import UserType

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72


def validate_password(v: str) -> str:
    if len(v) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Use at least {MIN_PASSWORD_LENGTH} characters")
    if len(v.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Use at most {MAX_PASSWORD_BYTES} bytes")
    return v


PasswordStr = Annotated[str, AfterValidator(validate_password)]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: PasswordStr
    user_type: UserType = UserType.CLUB
    club_name: str = ""  # Defaults to email prefix if empty (CLUB only)
    # Agent fields
    display_name: str = ""
    agency_name: str = ""
    licence_no: str | None = None
    country: str = ""
    # Player fields
    player_id: uuid.UUID | None = None
    first_name: str = Field(default="", max_length=80)
    last_name: str = Field(default="", max_length=80)


class LoginRequest(BaseModel):
    # An email address or a username. A username is the part of the email
    # before the "@" (product decision, 2026-09-29), so there is no separate
    # username to register; the field keeps its name for existing clients.
    email: str = Field(min_length=1, max_length=254)
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class LoginResponse(BaseModel):
    """Tokens, or (two-factor on) a challenge to answer at /auth/login/2fa."""
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    two_factor_challenge: str | None = None


class TwoFactorLoginRequest(BaseModel):
    challenge: str = Field(min_length=10, max_length=2000)
    code: str = Field(min_length=6, max_length=20)


class TwoFactorSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str


class TwoFactorCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class TwoFactorDisableRequest(BaseModel):
    password: str
    code: str = Field(min_length=6, max_length=20)


class TwoFactorEnabledResponse(BaseModel):
    recovery_codes: list[str]


class RefreshRequest(BaseModel):
    refresh_token: str


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    is_active: bool
    is_superuser: bool
    user_type: UserType
    created_at: datetime
    first_name: str | None = None
    last_name: str | None = None
    full_name: str | None = None
    # Owner or staff of a club. TransferEx staff accounts have none, so the app
    # shows them the admin sidebar and skips club-only requests.
    has_club: bool = False
    # Set when this is a read-only "view as this club" session: the email of
    # the TransferEx staff member looking.
    viewed_by: str | None = None
    # Demo mode (app/demo): whether this person may start a demo, and in a
    # "play as this house club" tab, the tester playing it.
    can_demo: bool = False
    demo_played_by: str | None = None
    # Two-factor sign-in (TX-05): on or not; whether this person's role asks
    # for it; from when it's required; and whether that time has come.
    two_factor_enabled: bool = False
    two_factor_needed: bool = False
    two_factor_required_from: datetime | None = None
    two_factor_required: bool = False


class UpdateMeRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: PasswordStr


class ForgotPasswordRequest(BaseModel):
    email: EmailStr
