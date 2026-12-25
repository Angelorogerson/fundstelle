"""Add the counters of the rate limit and the role of the running service.

The counters hold a pseudonym, never an address. The role `fundstelle_app` starts without
login and rights: `fundstelle db upgrade` sets its rights after the migrations,
`fundstelle db app-role` its login and password.
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rate_counters",
        sa.Column("window_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("client_hash", sa.Text(), primary_key=True),
        sa.Column("requests", sa.Integer(), nullable=False),
    )
    # Not everybody may create roles, and the role is only needed for the public service.
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fundstelle_app') AND EXISTS (
            SELECT 1 FROM pg_roles
            WHERE rolname = current_user AND (rolsuper OR rolcreaterole)
          ) THEN
            CREATE ROLE fundstelle_app NOLOGIN;
          END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    """The role stays: it belongs to the whole server, where another database may use it."""
    op.drop_table("rate_counters")
