import uuid
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class WorldTeam(Base):
    """Vendor-synced club/team — not a registered marketplace user."""

    __tablename__ = "world_teams"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    vendor_id: Mapped[str] = mapped_column(String(200), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    league_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    crest_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    season: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("vendor", "vendor_id", name="uq_world_teams_vendor_id"),
    )


class WorldLeague(Base):
    __tablename__ = "world_leagues"
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vendor: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    league_id: Mapped[str] = mapped_column(String(200), nullable=False)  # vendor's own ID
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    season: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    __table_args__ = (
        UniqueConstraint("vendor", "league_id", name="uq_world_leagues_vendor_league"),
    )


class BringInRequest(Base):
    """A club asking TransferEx to bring an outside club onto the platform, from
    one of its players' pages (leagues-and-club-teams spec §5.3; product
    review 2026-11-15 §5.1, option 1). Staff see the demand for each outside
    club. Confidential: only the asking club and TransferEx staff ever see it,
    never the outside club or another club. One per club, outside club and
    player: asking again changes nothing (migration 0120)."""

    __tablename__ = "bring_in_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    club_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clubs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    world_team_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("world_teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # The player whose page it was asked from.
    player_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("players.id", ondelete="SET NULL"), nullable=True
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("club_id", "world_team_id", "player_id", name="uq_bring_in_requests_club_team_player"),
    )
