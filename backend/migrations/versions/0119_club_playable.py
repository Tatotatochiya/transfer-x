"""Whether a club takes part in transfers this season

`clubs.playable`, true by default. A club relegated out of the leagues
TransferX runs keeps its account and history but can't trade
(clubs.service.check_playable). Additive.

Revision ID: 0119
Revises: 0118
Create Date: 2026-11-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0119"
down_revision: Union[str, None] = "0118"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("clubs", sa.Column("playable", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("clubs", "playable")
