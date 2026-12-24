"""Add embeddings of sections.

The vector column has no fixed dimension, so that several models can be compared.
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "section_embeddings",
        sa.Column(
            "section_id",
            sa.Text(collation="C"),
            sa.ForeignKey("sections.section_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("model_name", sa.Text(), primary_key=True),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


def downgrade() -> None:
    op.drop_table("section_embeddings")
