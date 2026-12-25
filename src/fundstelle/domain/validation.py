"""Check what the language model returns (FR-AN-04, FR-BE).

The model is not trusted, whatever the prompt says (ADR-0007). Only statements that cite
a section of the context leave this module. Whether the section supports the statement is
not checked here; the evaluation measures that (FR-BE-06).
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from fundstelle.domain.answer import Citation, Statement, StatementKind
from fundstelle.domain.hints import statement_kind
from fundstelle.domain.prompting import MAX_STATEMENT_CHARS, MAX_STATEMENTS


@dataclass(frozen=True)
class ModelStatement:
    """A statement as the model gave it, with unchecked context numbers."""

    text: str
    kind: StatementKind
    numbers: tuple[int, ...]


@dataclass(frozen=True)
class ModelOutput:
    declined: bool
    """The model found no answer in the sources."""
    statements: tuple[ModelStatement, ...]


@dataclass(frozen=True)
class CheckedStatements:
    statements: tuple[Statement, ...]
    citations: tuple[Citation, ...]
    removed: int
    """Statements without valid evidence."""
    truncated: int
    """Statements beyond the limit; they are not checked and not counted as removed."""


def parse_output(text: str) -> ModelOutput | None:
    """Read the raw output by the schema of FR-AN-03; None if it is invalid.

    Two deviations are allowed, because a rule covers them: too many statements
    (FR-AN-04) and an unknown kind (FR-HI-01).
    """
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    status, items = data.get("status"), data.get("statements")
    if status not in ("answered", "not_in_sources") or not isinstance(items, list):
        return None
    statements = []
    for item in items:
        statement = _parse_statement(item)
        if statement is None:
            return None
        statements.append(statement)
    return ModelOutput(status == "not_in_sources", tuple(statements))


def check_citations(
    statements: Sequence[ModelStatement], context: Mapping[int, Citation]
) -> CheckedStatements:
    """Keep the statements that cite the context, and collect their evidence.

    `context` holds the sections the model was given by their number. All other numbers
    are invented and dropped. Texts, kinds and order stay as they are.
    """
    considered = statements[:MAX_STATEMENTS]
    index_of: dict[int, int] = {}
    kept = []
    for statement in considered:
        valid = dict.fromkeys(number for number in statement.numbers if number in context)
        if valid:
            indexes = tuple(index_of.setdefault(number, len(index_of)) for number in valid)
            kept.append(Statement(statement.text, statement.kind, indexes))
    return CheckedStatements(
        statements=tuple(kept),
        citations=tuple(context[number] for number in index_of),
        removed=len(considered) - len(kept),
        truncated=len(statements) - len(considered),
    )


def _parse_statement(item: object) -> ModelStatement | None:
    if not isinstance(item, dict):
        return None
    text, numbers = item.get("text"), item.get("citations")
    if not isinstance(text, str) or not _is_showable(text):
        return None
    # `type`, because True would pass as the number 1.
    if not isinstance(numbers, list) or any(type(number) is not int for number in numbers):
        return None
    return ModelStatement(text, statement_kind(item.get("kind")), tuple(numbers))


def _is_showable(text: str) -> bool:
    try:
        text.encode()
    except UnicodeEncodeError:  # JSON may hold half of a surrogate pair
        return False
    return bool(text.strip()) and len(text) <= MAX_STATEMENT_CHARS
