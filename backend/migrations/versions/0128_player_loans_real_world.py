"""Allow real-world loans on player_loans (nullable deal/club FKs + world team FKs).

Revision ID: 0128
Revises: 0127
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0128"
down_revision = "0127"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("player_loans", "deal_id", existing_type=sa.Uuid(), nullable=True)
    op.alter_column("player_loans", "parent_club_id", existing_type=sa.Uuid(), nullable=True)
    op.alter_column("player_loans", "loanee_club_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column(
        "player_loans",
        sa.Column(
            "parent_world_team_id",
            sa.Uuid(),
            sa.ForeignKey("world_teams.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "player_loans",
        sa.Column(
            "loanee_world_team_id",
            sa.Uuid(),
            sa.ForeignKey("world_teams.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("player_loans", "loanee_world_team_id")
    op.drop_column("player_loans", "parent_world_team_id")
    op.alter_column("player_loans", "loanee_club_id", existing_type=sa.Uuid(), nullable=False)
    op.alter_column("player_loans", "parent_club_id", existing_type=sa.Uuid(), nullable=False)
    op.alter_column("player_loans", "deal_id", existing_type=sa.Uuid(), nullable=False)
