"""Requests to bring an outside club onto TransferX

`bring_in_requests`: a club asking TransferX to bring in the club one of its
target players plays for, so staff can see the demand for each outside club
(leagues-and-club-teams spec §5.3). Additive.

Revision ID: 0120
Revises: 0119
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0120"
down_revision: Union[str, None] = "0119"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bring_in_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("club_id", sa.Uuid(), sa.ForeignKey("clubs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("world_team_id", sa.Uuid(), sa.ForeignKey("world_teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("player_id", sa.Uuid(), sa.ForeignKey("players.id", ondelete="SET NULL"), nullable=True),
        sa.Column("requested_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("club_id", "world_team_id", "player_id", name="uq_bring_in_requests_club_team_player"),
    )
    op.create_index("ix_bring_in_requests_club_id", "bring_in_requests", ["club_id"])
    op.create_index("ix_bring_in_requests_world_team_id", "bring_in_requests", ["world_team_id"])


def downgrade() -> None:
    op.drop_index("ix_bring_in_requests_world_team_id", table_name="bring_in_requests")
    op.drop_index("ix_bring_in_requests_club_id", table_name="bring_in_requests")
    op.drop_table("bring_in_requests")
