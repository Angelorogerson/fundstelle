"""Add the query log. It holds neither the text of a question nor an address."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "query_log",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("request_id", sa.Text(), nullable=False),
        sa.Column("question_sha256", sa.Text(), nullable=False),
        sa.Column("question_chars", sa.Integer(), nullable=False),
        sa.Column("llm_mode", sa.Text(), nullable=False),
        sa.Column("answer_status", sa.Text(), nullable=False),
        sa.Column("abstain_reason", sa.Text()),
        sa.Column("error_code", sa.Text()),
        sa.Column("top_section_ids", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("removed_statements", sa.Integer(), nullable=False),
        sa.Column("timings_ms", postgresql.JSONB(), nullable=False),
        sa.Column("model", sa.Text()),
        sa.Column("prompt_version", sa.Text()),
    )


def downgrade() -> None:
    op.drop_table("query_log")
