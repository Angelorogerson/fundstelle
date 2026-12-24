"""Add the German full-text index to sections."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sections",
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('german', search_text)", persisted=True),
            nullable=False,
        ),
    )
    op.create_index("ix_sections_tsv", "sections", ["tsv"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_sections_tsv", table_name="sections")
    op.drop_column("sections", "tsv")
