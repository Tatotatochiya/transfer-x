"""One player_stats row per player, source, season, competition and club

Two overlapping imports on 1 October 2026 each looked for a row, found none
and inserted one, leaving 117 identical pairs in production. A season's
minutes were summed twice, so the fair-value model gave it too much weight.

Deletes the extra row of each pair, then adds a unique index so it can't
happen again. The deleted rows were compared with the ones kept on
30 December 2026 and matched in every field, so the downgrade only drops
the index.

Revision ID: 0139
Revises: 0138
Create Date: 2026-12-30
"""

from alembic import op

revision = "0139"
down_revision = "0138"
branch_labels = None
depends_on = None

INDEX = "uq_player_stats_row"
KEY = ", ".join([
    "player_id",
    "vendor",
    "COALESCE(season, '')",
    "COALESCE(league_id, '')",
    "COALESCE(team_vendor_id, '')",
    "COALESCE(team_name, '')",
])

DELETE_EXTRAS = f"""
DELETE FROM player_stats WHERE id IN (
    SELECT id FROM (
        SELECT id, ROW_NUMBER() OVER (
            PARTITION BY {KEY}
            ORDER BY updated_at DESC, COALESCE(minutes, -1) DESC, id DESC
        ) AS n
        FROM player_stats
    ) AS ranked
    WHERE n > 1
)
"""
ADD_INDEX = f"CREATE UNIQUE INDEX {INDEX} ON player_stats ({KEY})"


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # One block, so no writer can add a pair between the delete and the
        # index. A DO block is a transaction of its own when there isn't one:
        # building from scratch, 0063 commits and the rest run without.
        op.execute(
            "DO $$ BEGIN LOCK TABLE player_stats IN SHARE ROW EXCLUSIVE MODE; "
            f"{DELETE_EXTRAS}; {ADD_INDEX}; END $$"
        )
    else:
        op.execute(DELETE_EXTRAS)
        op.execute(ADD_INDEX)


def downgrade() -> None:
    op.drop_index(INDEX, table_name="player_stats")
