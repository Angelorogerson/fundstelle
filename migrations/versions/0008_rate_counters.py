"""Add the counters of the rate limit. They hold a pseudonym, never an address."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rate_counters",
        sa.Column("window_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("client_hash", sa.Text(), primary_key=True),
        sa.Column("requests", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("rate_counters")
