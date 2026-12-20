import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class WorldTeamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vendor: str
    vendor_id: str
    name: str
    country: str | None
    league_name: str | None
    crest_url: str | None
    season: str | None
    created_at: datetime
    # Playable TransferEx club ID when this world team is already on TransferEx.
    club_id: uuid.UUID | None = None


class LeagueCreateRequest(BaseModel):
    vendor: str
    league_id: str
    name: str
    country: str | None = None
    season: str | None = None


class LeagueResponse(BaseModel):
    id: uuid.UUID
    vendor: str
    league_id: str
    name: str
    country: str | None
    season: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class BringInStatus(BaseModel):
    """The viewer's club has asked TransferEx to bring this outside club in."""

    team_name: str
    requested_at: datetime


class BringInDemand(BaseModel):
    """One outside club clubs have asked for (staff only)."""

    world_team_id: uuid.UUID
    name: str
    crest_url: str | None = None
    league: str | None = None
    country: str | None = None
    # A club of the same name is on TransferEx now.
    on_transferx: bool
    clubs: list[str]
    players: list[str]
    requests: int
    first_requested_at: datetime
    last_requested_at: datetime
