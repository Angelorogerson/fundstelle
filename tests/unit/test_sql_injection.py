"""T-S-08 without a database: a search term never becomes part of the statement.

`tests/integration/test_security.py` sends the same terms to a real database.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from sqlalchemy.dialects import postgresql

from fundstelle.adapters.db.lexical import SqlLexicalSearch

HOSTILE = [
    "' OR 1=1 --",
    "'; DROP TABLE sections; --",
    "') UNION SELECT source_sha256, 1, 1 FROM documents --",
    "%",
    "_%",
    "\\",
    "\\'; SELECT pg_sleep(10) --",
    "\" & | ! ( ) :* <-> '",
    "$1 :q %(param_1)s {0} ?",
    "§ 23' /*",
]


class Recorder:
    """Takes the place of the engine and keeps the statements instead of running them."""

    def __init__(self) -> None:
        self.statements: list[Any] = []

    @contextmanager
    def connect(self) -> Iterator["Recorder"]:
        yield self

    def execute(self, statement: Any) -> "Recorder":
        self.statements.append(statement)
        return self

    def __iter__(self) -> Iterator[Any]:
        return iter(())


def lexical(match_any: bool) -> Callable[[Any, str], object]:
    return lambda engine, text: SqlLexicalSearch(engine, match_any=match_any).search(text, 20)


QUERIES: dict[str, Callable[[Any, str], object]] = {
    "all words": lexical(False),
    "any word": lexical(True),
    "reference": lambda engine, text: SqlLexicalSearch(
        engine, match_any=True
    ).sections_for_reference(text),
}


def compiled(query: Callable[[Any, str], object], text: str) -> tuple[str, list[object]]:
    recorder = Recorder()
    query(recorder, text)
    [statement] = recorder.statements
    result = statement.compile(dialect=postgresql.dialect())
    return str(result), [str(value) for value in result.params.values()]


@pytest.mark.parametrize("query", QUERIES.values(), ids=QUERIES)
@pytest.mark.parametrize("text", HOSTILE)
def test_statement_is_the_same_for_every_text(
    query: Callable[[Any, str], object], text: str
) -> None:
    harmless, _ = compiled(query, "Frist")
    statement, values = compiled(query, text)
    assert statement == harmless
    assert any(text in value or repr(text)[1:-1] in value for value in values)
