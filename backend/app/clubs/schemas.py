import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

import re

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.auth.schemas import PasswordStr
from app.clubs.models import ClubRole, StaffRole




class CommitmentItem(BaseModel):
    """B5: one row backing ClubFinance's transfer_reserved/committed and
    wage_reserved_weekly/committed_weekly totals — what it's attached to and
    what releases it."""
    kind: Literal["offer", "deal"]
    id: uuid.UUID
    player_name: str | None = None
    transfer_amount: Decimal
    wage_weekly_amount: Decimal | None = None
    status: Literal["reserved", "committed"]
    releases_when: str
    link: str


class CommitmentsResponse(BaseModel):
    items: list[CommitmentItem]
    # Convenience totals matching ClubFinance's own fields 1:1, so a caller can
    # cross-check that the rows above actually account for the real numbers.
    total_transfer_reserved: Decimal
    total_wage_reserved_weekly: Decimal
    total_transfer_committed: Decimal
    total_wage_committed_weekly: Decimal


class ClubFinanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    transfer_budget_total: Decimal
    wage_budget_total_weekly: Decimal
    transfer_reserved: Decimal
    wage_reserved_weekly: Decimal
    transfer_committed: Decimal
    transfer_spent: Decimal
    wage_committed_weekly: Decimal
    transfer_remaining: Decimal
    wage_remaining_weekly: Decimal
    approval_threshold: Decimal | None = None
    updated_at: datetime


class ClubResponse(BaseModel):
    """Full club view — returned to the owning user or staff."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    country: str | None
    city: str | None
    league_name: str | None
    crest_url: str | None
    # The club's own colours: only on its own view, never on the public one.
    brand_primary: str | None = None
    brand_secondary: str | None = None
    role: ClubRole
    verified: bool
    # False: not taking part in transfers this season (Club.playable).
    playable: bool = True
    # premier_league … league_two, else "other" (app/world/divisions.py).
    division: str = "other"
    created_at: datetime
    finance: ClubFinanceResponse | None = None
    my_role: str | None = None  # OWNER | MANAGER | READONLY — set by router, not DB


class ClubPublicResponse(BaseModel):
    """Minimal club view — returned in public lists and on player cards."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    country: str | None
    city: str | None
    league_name: str | None
    crest_url: str | None
    role: ClubRole
    verified: bool
    created_at: datetime


class ClubMembershipResponse(BaseModel):
    """TRA-151 (D3): the caller's club, role, and server-derived capability list."""
    club: ClubPublicResponse
    role: str  # OWNER | SPORTING_DIRECTOR | MANAGER | SCOUT | READONLY
    capabilities: list[str]


_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class ClubUpdateRequest(BaseModel):
    name: str | None = None
    country: str | None = None
    city: str | None = None
    league_name: str | None = None
    crest_url: str | None = None
    # '#RRGGBB', stored in upper case. "" clears it (None means "unchanged",
    # as for every field here).
    brand_primary: str | None = None
    brand_secondary: str | None = None

    @field_validator("brand_primary", "brand_secondary")
    @classmethod
    def _hex_colour(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return v
        if not _HEX.match(v):
            raise ValueError("Use a colour like #DB0007")
        return v.upper()


# ── Team management (TRA-86) ─────────────────────────────────────────────────

class ClubStaffMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    email: str  # set by router from the joined user
    name: str | None = None
    is_lite_contact: bool = False
    role: StaffRole
    created_at: datetime


class ClubStaffInvitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: StaffRole
    created_at: datetime
    expires_at: datetime


class TeamResponse(BaseModel):
    """Active staff + live pending invitations, in one payload."""
    staff: list[ClubStaffMemberResponse]
    invitations: list[ClubStaffInvitationResponse]


class StaffInviteRequest(BaseModel):
    email: EmailStr
    role: StaffRole


class StaffInviteResponse(BaseModel):
    invitation: ClubStaffInvitationResponse
    # Returned exactly once, at creation — the raw token is never stored (D6).
    accept_url: str


class StaffRoleUpdateRequest(BaseModel):
    role: StaffRole


class InvitationPreviewResponse(BaseModel):
    """Public preview for the accept page — no ids, nothing sensitive."""
    club_name: str
    club_crest_url: str | None
    role: StaffRole
    email: str
    expires_at: datetime


class InvitationAcceptRequest(BaseModel):
    password: PasswordStr
    first_name: str = Field(default="", max_length=80)
    last_name: str = Field(default="", max_length=80)


class ClubInvitationCreateRequest(BaseModel):
    email: str
    club_name: str


class ClubInvitationResponse(BaseModel):
    """For TransferEx staff. `accept_url` carries the raw token and is set only
    on the response that creates the invitation."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    club_name: str
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    club_id: uuid.UUID | None = None
    accept_url: str | None = None


class PlayerInvitationCreateRequest(BaseModel):
    player_id: uuid.UUID
    email: str


class PlayerInvitationResponse(BaseModel):
    """For the inviting club. `accept_url` carries the raw token and is set
    only on the response that creates the invitation."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    player_id: uuid.UUID
    email: str
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    accept_url: str | None = None
    # Staff listing only: whose it is, and the player's name.
    player_name: str | None = None


class PlayerAccountStatusResponse(BaseModel):
    """Whether one of the club's players has a TransferEx account, and the
    latest invitation sent to him."""
    has_account: bool
    invitation: PlayerInvitationResponse | None = None


class PlayerInvitationPreviewResponse(BaseModel):
    player_name: str
    # Who invited him: his club's name, "your agent …", or "TransferEx".
    invited_by: str
    email: str
    expires_at: datetime


class ClubInvitationPreviewResponse(BaseModel):
    """Public preview for the join page — the club and email being invited."""
    club_name: str
    email: str
    expires_at: datetime


# ── Player search views ───────────────────────────────────────────────────────

class PlayerSearchViewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    club_id: uuid.UUID
    name: str
    filters: dict
    is_default: bool
    created_at: datetime
    updated_at: datetime


class PlayerSearchViewCreateRequest(BaseModel):
    name: str
    filters: dict = {}
    is_default: bool = False


class PlayerSearchViewUpdateRequest(BaseModel):
    name: str | None = None
    filters: dict | None = None
    is_default: bool | None = None
