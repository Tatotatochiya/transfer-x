"""Hold the agent's commission on transfers already under way.

A commission the buying club agreed to pay was never taken from its budget.
It's now held when the deal leaves AGENT_NEGOTIATION and spent or released with
the deal, so transfers past that point need theirs held too: otherwise
completing or collapsing one would release money that was never held. A club's
free budget can go below zero, which is what it has really agreed to.
Completed transfers are left as they are.

Revision ID: 0133
Revises: 0132
Create Date: 2026-12-23
"""

from alembic import op

revision = "0133"
down_revision = "0132"
branch_labels = None
depends_on = None

_HELD = """
    SELECT buyer_club_id, SUM(agent_commission_amount) AS total
    FROM deals
    WHERE status IN ('IN_PROGRESS', 'PENDING_COMPLETION')
      AND agent_commission_amount > 0
      AND (commission_payer IS NULL OR commission_payer = 'BUYER')
    GROUP BY buyer_club_id
"""


def upgrade() -> None:
    op.execute(f"""
        UPDATE club_finances AS f SET transfer_committed = f.transfer_committed + h.total
        FROM ({_HELD}) AS h WHERE f.club_id = h.buyer_club_id
    """)


def downgrade() -> None:
    op.execute(f"""
        UPDATE club_finances AS f SET transfer_committed = GREATEST(0, f.transfer_committed - h.total)
        FROM ({_HELD}) AS h WHERE f.club_id = h.buyer_club_id
    """)
