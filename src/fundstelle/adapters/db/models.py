"""Tables as SQLAlchemy models. Migrations are written by hand and compared in a test."""

import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

BINARY_TEXT = Text(collation="C")


class Base(DeclarativeBase):
    pass


class DocumentRow(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index(
            "uq_documents_active_type", "doc_type", unique=True, postgresql_where=text("is_active")
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    doc_key: Mapped[str] = mapped_column(Text, unique=True)
    doc_type: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    short_title: Mapped[str] = mapped_column(Text)
    version_label: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[date]
    source_url: Mapped[str | None] = mapped_column(Text)
    source_sha256: Mapped[str] = mapped_column(Text)
    applies_to: Mapped[str | None] = mapped_column(Text)
    transition_section_id: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool]
    section_count: Mapped[int]
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class SectionRow(Base):
    __tablename__ = "sections"
    __table_args__ = (
        UniqueConstraint("document_id", "position"),
        Index("ix_sections_tsv", "tsv", postgresql_using="gin"),
    )

    section_id: Mapped[str] = mapped_column(BINARY_TEXT, primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(BINARY_TEXT)
    label: Mapped[str] = mapped_column(Text)
    heading_path: Mapped[str] = mapped_column(Text)
    position: Mapped[int]
    page_from: Mapped[int]
    page_to: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    search_text: Mapped[str] = mapped_column(Text)
    refs: Mapped[list[str]] = mapped_column(ARRAY(Text))
    char_count: Mapped[int]
    tsv: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('german', search_text)", persisted=True), deferred=True
    )


class EmbeddingRow(Base):
    __tablename__ = "section_embeddings"

    section_id: Mapped[str] = mapped_column(
        BINARY_TEXT, ForeignKey("sections.section_id", ondelete="CASCADE"), primary_key=True
    )
    model_name: Mapped[str] = mapped_column(Text, primary_key=True)
    dimension: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(Vector())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class QueryLogRow(Base):
    """One answered question without its text and without an address (NFA-10)."""

    __tablename__ = "query_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    request_id: Mapped[str] = mapped_column(Text)
    question_sha256: Mapped[str] = mapped_column(Text)
    question_chars: Mapped[int]
    llm_mode: Mapped[str] = mapped_column(Text)
    answer_status: Mapped[str] = mapped_column(Text)
    abstain_reason: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(Text)
    top_section_ids: Mapped[list[str]] = mapped_column(ARRAY(Text))
    removed_statements: Mapped[int]
    timings_ms: Mapped[dict[str, int]] = mapped_column(JSONB)
    model: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)


class LlmUsageRow(Base):
    __tablename__ = "llm_usage"

    day: Mapped[date] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    requests: Mapped[int]


class AnswerReportRow(Base):
    """A report on an answer. It holds neither a question nor any other typed text (NFA-10)."""

    __tablename__ = "answer_reports"
    __table_args__ = (UniqueConstraint("request_id", "reason"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    request_id: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    answer_status: Mapped[str] = mapped_column(Text)
    section_ids: Mapped[list[str]] = mapped_column(ARRAY(Text))
    model: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RateCounterRow(Base):
    """Requests of one client in one minute, without its address (NFA-10)."""

    __tablename__ = "rate_counters"

    # The time comes first, so that the primary key also serves the deletion of old rows.
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    client_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    requests: Mapped[int]
