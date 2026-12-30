"""Clear ratings stored as 0

API-Football sends 0 for a player who didn't get on. We stored it as a real
rating, which lowered form scores and took up places among the recent games
the value model reads. A 0 is now stored as no rating.

The downgrade does nothing: a 0 was never a rating.

Revision ID: 0140
Revises: 0139
Create Date: 2026-12-30
"""

from alembic import op

revision = "0140"
down_revision = "0139"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE player_fixture_ratings SET rating = NULL WHERE rating <= 0")
    op.execute("UPDATE player_stats SET avg_rating = NULL WHERE avg_rating <= 0")


def downgrade() -> None:
    pass
