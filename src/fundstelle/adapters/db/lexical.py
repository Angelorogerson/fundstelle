"""Full-text search on PostgreSQL (FR-SU-01)."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from sqlalchemy import (
    Column,
    ColumnElement,
    Computed,
    Connection,
    Engine,
    Integer,
    MetaData,
    Select,
    Table,
    Text,
    cast,
    func,
    insert,
    literal,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import REGCONFIG, TSQUERY, TSVECTOR

from fundstelle.adapters.db.models import DocumentRow, SectionRow
from fundstelle.domain.models import RankedHit, Section

_GERMAN = cast(literal("german"), REGCONFIG)
_DIVIDE_BY_ITSELF_PLUS_ONE = 32


class SqlLexicalSearch:
    """`match_any` finds sections with at least one word of the question instead of all."""

    def __init__(self, engine: Engine, *, match_any: bool) -> None:
        self._engine = engine
        self._match_any = match_any

    def search(self, query: str, k: int) -> list[RankedHit]:
        words = _to_tsquery(query, self._match_any)
        score = func.ts_rank_cd(SectionRow.tsv, words, _DIVIDE_BY_ITSELF_PLUS_ONE)
        statement = (
            select(SectionRow.section_id, SectionRow.position, score)
            .join(DocumentRow, DocumentRow.id == SectionRow.document_id)
            .where(DocumentRow.is_active, SectionRow.tsv.bool_op("@@")(words))
            .order_by(score.desc(), DocumentRow.doc_key, SectionRow.position)
            .limit(k)
        )
        with self._engine.connect() as connection:
            return ranked_hits(connection, statement)

    def sections_for_reference(self, path: str) -> list[RankedHit]:
        statement = (
            select(SectionRow.section_id, SectionRow.position, literal(0.0))
            .join(DocumentRow, DocumentRow.id == SectionRow.document_id)
            .where(
                DocumentRow.is_active,
                or_(
                    SectionRow.path == path,
                    SectionRow.path.startswith(f"{path}.", autoescape=True),
                    SectionRow.path.startswith(f"{path}~", autoescape=True),
                ),
            )
            .order_by(DocumentRow.doc_key, SectionRow.position)
        )
        with self._engine.connect() as connection:
            return ranked_hits(connection, statement)


class _TemporarySearch:
    def __init__(self, connection: Connection, table: Table, match_any: bool) -> None:
        self._connection = connection
        self._table = table
        self._match_any = match_any

    def search(self, query: str, k: int) -> list[RankedHit]:
        words = _to_tsquery(query, self._match_any)
        columns = self._table.c
        score = func.ts_rank_cd(columns.tsv, words, _DIVIDE_BY_ITSELF_PLUS_ONE)
        statement = (
            select(columns.section_id, columns.position, score)
            .where(columns.tsv.bool_op("@@")(words))
            .order_by(score.desc(), columns.position)
            .limit(k)
        )
        return ranked_hits(self._connection, statement)

    def sections_for_reference(self, path: str) -> list[RankedHit]:
        return []


@contextmanager
def temporary_search(
    engine: Engine, sections: Sequence[Section], *, match_any: bool
) -> Iterator[_TemporarySearch]:
    """Search other chunks than the stored ones, for comparisons in the evaluation."""
    table = Table(
        "comparison_sections",
        MetaData(),
        Column("section_id", Text, primary_key=True),
        Column("position", Integer),
        Column("search_text", Text),
        Column("tsv", TSVECTOR, Computed("to_tsvector('german', search_text)", persisted=True)),
        prefixes=["TEMPORARY"],
    )
    with engine.connect() as connection:
        table.create(connection)
        connection.execute(
            insert(table),
            [
                {"section_id": s.section_id, "position": s.position, "search_text": s.search_text}
                for s in sections
            ],
        )
        yield _TemporarySearch(connection, table, match_any)
        connection.rollback()


def _to_tsquery(question: str, match_any: bool) -> ColumnElement[Any]:
    if not match_any:
        return func.websearch_to_tsquery(_GERMAN, question)
    every_word = cast(func.plainto_tsquery(_GERMAN, question), Text)
    return cast(func.replace(every_word, " & ", " | "), TSQUERY)


def ranked_hits(connection: Connection, statement: Select[str, int, Any]) -> list[RankedHit]:
    """Number the rows (section id, position, score) in the order of the statement."""
    return [
        RankedHit(section_id, position, rank, float(score))
        for rank, (section_id, position, score) in enumerate(connection.execute(statement), 1)
    ]
