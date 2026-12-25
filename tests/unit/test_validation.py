"""T-U-36 to T-U-42, T-U-61: parsing the model output and checking citations (FR-AN-04, FR-BE)."""

import json
from datetime import date
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from fundstelle.domain.answer import Citation, StatementKind
from fundstelle.domain.validation import (
    CheckedStatements,
    ModelOutput,
    ModelStatement,
    check_citations,
    parse_output,
)


def citation(number: int) -> Citation:
    return Citation(
        f"rpo-2026:§{number}", f"§ {number}", "RPO", "RPO", "Fassung", date(2026, 10, 1)
    )


CONTEXT = {number: citation(number) for number in range(1, 5)}


def check(*citations: list[int]) -> CheckedStatements:
    statements = [
        ModelStatement(f"A{index}", StatementKind.ANSWER, tuple(numbers))
        for index, numbers in enumerate(citations, 1)
    ]
    return check_citations(statements, CONTEXT)


def raw(**changes: Any) -> str:
    statement = {"text": "Zweimal.", "kind": "answer", "citations": [1]} | changes
    return json.dumps({"status": "answered", "statements": [statement]})


def test_example_of_the_specification() -> None:  # T-U-61
    checked = check([1, 1, 3], [7], [])
    assert [(s.text, s.citation_indexes) for s in checked.statements] == [("A1", (0, 1))]
    assert checked.citations == (citation(1), citation(3))
    assert (checked.removed, checked.truncated) == (2, 0)


def test_valid_answer_is_unchanged() -> None:  # T-U-36
    checked = check([3], [1, 3], [2])
    assert [s.citation_indexes for s in checked.statements] == [(0,), (1, 0), (2,)]
    assert checked.citations == (citation(3), citation(1), citation(2))
    assert checked.removed == 0


def test_invented_numbers_are_removed() -> None:  # T-U-37
    checked = check([5, 2, 0, -1], [99])
    assert [(s.text, s.citation_indexes) for s in checked.statements] == [("A1", (0,))]
    assert checked.citations == (citation(2),)
    assert checked.removed == 1


def test_statements_without_evidence_are_removed() -> None:  # T-U-38, T-U-39
    assert check([]) == CheckedStatements((), (), removed=1, truncated=0)
    assert check([], [8], [0]).removed == 3


def test_repeated_numbers_keep_their_first_place() -> None:  # T-U-40
    checked = check([4, 2, 4, 4, 2])
    assert checked.statements[0].citation_indexes == (0, 1)
    assert checked.citations == (citation(4), citation(2))


def test_more_than_five_statements_are_cut() -> None:  # T-U-42
    checked = check([1], [9], [1], [1], [1], [2], [3])
    assert [s.text for s in checked.statements] == ["A1", "A3", "A4", "A5"]
    assert checked.citations == (citation(1),)
    assert (checked.removed, checked.truncated) == (1, 2)


def test_valid_output_is_read() -> None:
    assert parse_output(raw(kind="deadline", citations=[2, 9])) == ModelOutput(
        declined=False,
        statements=(ModelStatement("Zweimal.", StatementKind.DEADLINE, (2, 9)),),
    )
    declined = parse_output('{"status": "not_in_sources", "statements": []}')
    assert declined == ModelOutput(declined=True, statements=())  # T-U-41


def test_kind_is_optional() -> None:  # T-U-62
    for kind in (None, "", "ANSWER", "warning", 3, ["deadline"], {}):
        output = parse_output(raw(kind=kind))
        assert output is not None
        assert output.statements[0].kind is StatementKind.ANSWER


def test_more_than_five_statements_are_no_error() -> None:  # T-U-42
    statement = {"text": "x", "citations": [1]}
    output = parse_output(json.dumps({"status": "answered", "statements": [statement] * 7}))
    assert output is not None
    assert len(output.statements) == 7


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Das ist kein JSON.",
        '```json\n{"status": "answered", "statements": []}\n```',
        raw()[:-3],
        "[]",
        "null",
        "{}",
        '{"status": "answered"}',
        '{"statements": []}',
        '{"status": "maybe", "statements": []}',
        '{"status": ["answered"], "statements": []}',
        '{"status": "answered", "statements": {}}',
        '{"status": "answered", "statements": ["Zweimal."]}',
        '{"status": "answered", "statements": [{"citations": [1]}]}',
        '{"status": "answered", "statements": [{"text": "Zweimal."}]}',
        raw(text=""),
        raw(text=" \n"),
        raw(text="x" * 401),
        raw(text=5),
        raw(text="\ud83d"),
        raw(citations=1),
        raw(citations=["1"]),
        raw(citations=[1.0]),
        raw(citations=[True]),
        raw(citations=[None]),
        "[" * 100_000,
        '{"status": "answered", "statements": [{"text": "x", "citations": [' + "1" * 5000 + "]}]}",
    ],
)
def test_invalid_output(text: str) -> None:  # T-U-44
    assert parse_output(text) is None


def test_longest_text_is_valid() -> None:
    assert parse_output(raw(text="ü" * 400)) is not None


JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | st.text(),
    lambda inner: st.lists(inner) | st.dictionaries(st.text(), inner),
    max_leaves=10,
)
MODEL_JSON = st.fixed_dictionaries(
    {
        "status": st.sampled_from(["answered", "answered", "not_in_sources"]) | JSON,
        "statements": st.lists(
            st.fixed_dictionaries(
                {"text": st.text(max_size=20), "citations": st.lists(st.integers(-2, 9))},
                optional={"kind": st.sampled_from([*StatementKind]) | JSON, "more": JSON},
            ),
            max_size=8,
        )
        | JSON,
    }
)


@settings(deadline=None)
@given(st.text() | JSON.map(json.dumps) | MODEL_JSON.map(json.dumps))
def test_parsing_never_fails(text: str) -> None:
    output = parse_output(text)
    assert output is None or all(s.text.strip() for s in output.statements)


@settings(deadline=None)
@given(
    st.lists(
        st.builds(
            ModelStatement,
            st.text(),
            st.sampled_from(StatementKind),
            st.lists(st.integers(-3, 12) | st.integers()).map(tuple),
        ),
        max_size=9,
    ),
    st.integers(0, 6),
)
def test_nothing_leaves_without_evidence(statements: list[ModelStatement], size: int) -> None:
    """The promise of the whole project, for any output and any context."""
    context = {number: citation(number) for number in range(1, size + 1)}
    checked = check_citations(statements, context)

    considered = iter(statements[:5])
    for kept in checked.statements:
        # Kept statements are a subsequence of the given ones, with the same evidence.
        origin = next(s for s in considered if set(s.numbers) & context.keys())
        assert (kept.text, kept.kind) == (origin.text, origin.kind)
        evidence = [checked.citations[index] for index in kept.citation_indexes]
        assert evidence
        assert all(index >= 0 for index in kept.citation_indexes)
        assert evidence == [context[n] for n in dict.fromkeys(origin.numbers) if n in context]
    assert len(set(checked.citations)) == len(checked.citations)
    assert set(checked.citations) <= set(context.values())
    used = [index for kept in checked.statements for index in kept.citation_indexes]
    assert list(dict.fromkeys(used)) == list(range(len(checked.citations)))
    assert len(checked.statements) + checked.removed + checked.truncated == len(statements)
